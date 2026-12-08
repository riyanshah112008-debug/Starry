"""Cloudflare Turnstile verification and replay protection."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

import httpx

from starry_py.security.oauth import AsyncDocumentCollection, _ensure_expiry_indexes, _utc_now


SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
MAX_TOKEN_LENGTH = 2048
TOKEN_LIFETIME = timedelta(minutes=5)
SITEVERIFY_TIMEOUT_SECONDS = 5.0


def is_turnstile_configured(env: Mapping[str, str] | None = None) -> bool:
    """Require both public and private Turnstile credentials."""
    values = os.environ if env is None else env
    return bool(
        isinstance(values.get("TURNSTILE_SITE_KEY"), str)
        and values["TURNSTILE_SITE_KEY"].strip()
        and isinstance(values.get("TURNSTILE_SECRET_KEY"), str)
        and values["TURNSTILE_SECRET_KEY"].strip()
    )


async def claim_turnstile_token(
    token: object,
    *,
    collection: AsyncDocumentCollection | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Store only a hash of the token; unique index makes replay claims atomic."""
    if not isinstance(token, str) or not token.strip() or len(token) > MAX_TOKEN_LENGTH:
        return {"success": False, "reason": "invalid_token"}
    if collection is None:
        return {"success": False, "reason": "replay_store_unavailable"}

    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    try:
        current = _utc_now(now)
        await _ensure_expiry_indexes(collection, "tokenHash")
        await collection.insert_one(
            {
                "tokenHash": token_hash,
                "expiresAt": current + TOKEN_LIFETIME,
                "createdAt": current,
                "updatedAt": current,
            }
        )
        return {"success": True}
    except Exception as error:
        if getattr(error, "code", None) == 11000:
            return {"success": False, "reason": "duplicate_token"}
        return {"success": False, "reason": "replay_store_unavailable"}


async def verify_turnstile(
    *,
    token: object,
    secret: object,
    hostname: object,
    remote_ip: object = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Verify a Turnstile response with Cloudflare and enforce hostname/action."""
    if not isinstance(secret, str) or not secret.strip():
        return {"success": False, "reason": "not_configured"}
    if not isinstance(token, str) or not token.strip() or len(token) > MAX_TOKEN_LENGTH:
        return {"success": False, "reason": "invalid_token"}
    if not isinstance(hostname, str) or not hostname.strip():
        return {"success": False, "reason": "invalid_hostname"}

    form_data = {
        "secret": secret.strip(),
        "response": token.strip(),
    }
    if isinstance(remote_ip, str) and remote_ip.strip():
        form_data["remoteip"] = remote_ip.strip()

    try:
        if client is None:
            async with httpx.AsyncClient(timeout=SITEVERIFY_TIMEOUT_SECONDS) as session:
                response = await session.post(SITEVERIFY_URL, data=form_data)
        else:
            response = await client.post(
                SITEVERIFY_URL,
                data=form_data,
                timeout=SITEVERIFY_TIMEOUT_SECONDS,
            )
        if not response.is_success:
            return {"success": False, "reason": "verification_unavailable"}

        result = response.json()
        if not isinstance(result, Mapping):
            return {"success": False, "reason": "verification_unavailable"}
        if result.get("success") is not True:
            return {"success": False, "reason": "challenge_rejected"}

        verified_hostname = result.get("hostname")
        if not isinstance(verified_hostname, str) or (
            verified_hostname.strip().lower() != hostname.strip().lower()
        ):
            return {"success": False, "reason": "hostname_mismatch"}
        if result.get("action") != "login":
            return {"success": False, "reason": "action_mismatch"}
        return {"success": True}
    except (httpx.HTTPError, ValueError, TypeError):
        return {"success": False, "reason": "verification_unavailable"}
    except Exception:
        return {"success": False, "reason": "verification_unavailable"}

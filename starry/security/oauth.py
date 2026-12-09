"""OAuth state grants and one-time handoff primitives.

The collection contract deliberately matches MongoDB's atomic operations:
unique indexed inserts and find_one_and_delete. This module does not open a
database connection; the application wires it to an authenticated persistence
adapter after that adapter has passed its own integration tests.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol


OAUTH_STATE_PATTERN = re.compile(r"[a-f0-9]{48}")
HANDOFF_CODE_PATTERN = re.compile(r"[a-f0-9]{64}")
SESSION_TOKEN_PATTERN = re.compile(r"[a-f0-9]{64}")
OAUTH_GRANT_TTL = timedelta(minutes=10)


class AsyncDocumentCollection(Protocol):
    """Minimal async collection operations required by one-time credentials."""

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> Any: ...

    async def insert_one(self, document: Mapping[str, Any]) -> Any: ...

    async def find_one_and_delete(self, query: Mapping[str, Any]) -> Any: ...


def _utc_now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(UTC)
    if current.tzinfo is None:
        return current.replace(tzinfo=UTC)
    return current.astimezone(UTC)


def _valid_hex(value: object, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _is_duplicate_key(error: Exception) -> bool:
    return getattr(error, "code", None) == 11000


def hash_oauth_state(state: str) -> str:
    """Return the SHA-256 digest of an OAuth state value."""
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def hash_handoff_code(code: str) -> str:
    """Return the SHA-256 digest of a single-use handoff code."""
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


async def _ensure_expiry_indexes(
    collection: AsyncDocumentCollection,
    unique_field: str,
) -> None:
    await collection.create_index([(unique_field, 1)], unique=True)
    await collection.create_index([("expiresAt", 1)], expireAfterSeconds=0)


async def issue_oauth_login_grant(
    state: object,
    *,
    collection: AsyncDocumentCollection | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Store only a hashed state, with a short TTL and unique index."""
    if not _valid_hex(state, OAUTH_STATE_PATTERN):
        return {"success": False, "reason": "invalid_state"}
    if collection is None:
        return {"success": False, "reason": "grant_store_unavailable"}

    try:
        current = _utc_now(now)
        await _ensure_expiry_indexes(collection, "stateHash")
        await collection.insert_one(
            {
                "stateHash": hash_oauth_state(state),
                "expiresAt": current + OAUTH_GRANT_TTL,
                "createdAt": current,
                "updatedAt": current,
            }
        )
        return {"success": True}
    except Exception as error:
        if _is_duplicate_key(error):
            return {"success": False, "reason": "duplicate_state"}
        return {"success": False, "reason": "grant_store_unavailable"}


async def consume_oauth_login_grant(
    state: object,
    *,
    collection: AsyncDocumentCollection | None,
    now: datetime | None = None,
) -> bool:
    """Atomically consume an unexpired OAuth state grant exactly once."""
    if not _valid_hex(state, OAUTH_STATE_PATTERN):
        return False
    if collection is None:
        raise TypeError("OAuth login grant storage is required.")

    record = await collection.find_one_and_delete(
        {
            "stateHash": hash_oauth_state(state),
            "expiresAt": {"$gt": _utc_now(now)},
        }
    )
    return bool(record)


async def issue_oauth_handoff(
    code: object,
    encrypted_session_token: object,
    *,
    collection: AsyncDocumentCollection | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Store only a hashed 256-bit handoff code for one minute."""
    if not _valid_hex(code, HANDOFF_CODE_PATTERN):
        return {"success": False, "reason": "invalid_handoff_code"}
    if not isinstance(encrypted_session_token, str) or not encrypted_session_token:
        return {"success": False, "reason": "invalid_session_token"}
    if collection is None:
        return {"success": False, "reason": "handoff_store_unavailable"}

    try:
        current = _utc_now(now)
        await _ensure_expiry_indexes(collection, "tokenHash")
        await collection.insert_one(
            {
                "tokenHash": hash_handoff_code(code),
                "sessionTokenEncrypted": encrypted_session_token,
                "expiresAt": current + timedelta(minutes=1),
                "createdAt": current,
                "updatedAt": current,
            }
        )
        return {"success": True}
    except Exception as error:
        if _is_duplicate_key(error):
            return {"success": False, "reason": "duplicate_handoff_code"}
        return {"success": False, "reason": "handoff_store_unavailable"}


async def consume_oauth_handoff(
    code: object,
    *,
    collection: AsyncDocumentCollection | None,
    decrypt: Any,
    now: datetime | None = None,
) -> str | None:
    """Atomically redeem a one-time handoff and validate its decrypted token."""
    if not _valid_hex(code, HANDOFF_CODE_PATTERN):
        return None
    if collection is None or not callable(decrypt):
        raise TypeError("OAuth handoff storage and decryptor are required.")

    record = await collection.find_one_and_delete(
        {
            "tokenHash": hash_handoff_code(code),
            "expiresAt": {"$gt": _utc_now(now)},
        }
    )
    if not isinstance(record, Mapping):
        return None

    encrypted_token = record.get("sessionTokenEncrypted")
    if not isinstance(encrypted_token, str):
        return None

    try:
        session_token = decrypt(encrypted_token)
    except Exception:
        return None

    return session_token if _valid_hex(session_token, SESSION_TOKEN_PATTERN) else None

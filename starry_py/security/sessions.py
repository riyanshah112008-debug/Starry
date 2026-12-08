"""Mongo-compatible dashboard sessions with revocation visible across instances."""

from __future__ import annotations

import hashlib
import re
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol


SESSION_TTL = timedelta(days=30)
SESSION_RENEW_WINDOW = timedelta(days=7)
MAX_SESSION_TOKEN_LENGTH = 64
_SESSION_TOKEN_PATTERN = re.compile(r"[a-f0-9]{64}")


class AsyncSessionCollection(Protocol):
    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> Any: ...

    async def insert_one(self, document: Mapping[str, Any]) -> Any: ...

    async def find_one(self, query: Mapping[str, Any]) -> Any: ...

    async def update_one(
        self,
        query: Mapping[str, Any],
        update: Mapping[str, Any],
    ) -> Any: ...

    async def delete_one(self, query: Mapping[str, Any]) -> Any: ...


@dataclass(slots=True)
class DashboardSession:
    token: str
    user: dict[str, Any]
    guilds: list[dict[str, Any]]
    discord_refresh_token_encrypted: str | None
    expires_at: datetime


def hash_session_token(token: str) -> str:
    """Hash a raw bearer token before persistence or query construction."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utc_now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(UTC)
    if current.tzinfo is None:
        return current.replace(tzinfo=UTC)
    return current.astimezone(UTC)


def _coerce_expiry(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return _utc_now(value)


def _valid_session_token(token: object) -> bool:
    return (
        isinstance(token, str)
        and len(token) == MAX_SESSION_TOKEN_LENGTH
        and _SESSION_TOKEN_PATTERN.fullmatch(token) is not None
    )


class SessionService:
    """Session service that checks MongoDB on every authentication request.

    Positive session caching is intentionally avoided: process-local caches can
    keep a logged-out session valid on another worker until cache expiry.
    """

    def __init__(self, collection: AsyncSessionCollection) -> None:
        self._collection = collection

    async def _ensure_indexes(self) -> None:
        await self._collection.create_index([("tokenHash", 1)], unique=True)
        await self._collection.create_index([("expiresAt", 1)], expireAfterSeconds=0)

    async def create_session(
        self,
        *,
        user: Mapping[str, Any],
        guilds: Sequence[Mapping[str, Any]],
        discord_refresh_token_encrypted: str | None,
        now: datetime | None = None,
    ) -> str:
        """Create a random 256-bit session token and persist only its SHA-256 hash."""
        if not isinstance(user, Mapping) or not user.get("id"):
            raise ValueError("A valid Discord user identity is required.")
        if not isinstance(guilds, Sequence) or isinstance(guilds, (str, bytes)):
            raise ValueError("Guild data must be a sequence.")

        token = secrets.token_hex(32)
        current = _utc_now(now)
        await self._ensure_indexes()
        await self._collection.insert_one(
            {
                "tokenHash": hash_session_token(token),
                "user": dict(user),
                "guilds": [dict(guild) for guild in guilds if isinstance(guild, Mapping)],
                "discordRefreshTokenEncrypted": discord_refresh_token_encrypted,
                "expiresAt": current + SESSION_TTL,
                "createdAt": current,
                "updatedAt": current,
            }
        )
        return token

    async def _renew_if_needed(self, token: str, expires_at: datetime, now: datetime) -> bool:
        if expires_at - now > SESSION_TTL - SESSION_RENEW_WINDOW:
            return True

        next_expiry = now + SESSION_TTL
        result = await self._collection.update_one(
            {
                "tokenHash": hash_session_token(token),
                "expiresAt": {"$gt": now},
            },
            {"$set": {"expiresAt": next_expiry, "updatedAt": now}},
        )
        if getattr(result, "matched_count", 0) < 1:
            return False
        return True

    async def get_session(
        self,
        token: object,
        *,
        now: datetime | None = None,
    ) -> DashboardSession | None:
        """Read the authoritative session record; never trust client-shaped query values."""
        if not _valid_session_token(token):
            return None

        current = _utc_now(now)
        stored = await self._collection.find_one(
            {
                "tokenHash": hash_session_token(token),
                "expiresAt": {"$gt": current},
            }
        )
        if not isinstance(stored, Mapping):
            return None

        expires_at = _coerce_expiry(stored.get("expiresAt"))
        user = stored.get("user")
        if expires_at is None or expires_at <= current:
            return None
        if not isinstance(user, Mapping) or not user.get("id"):
            return None

        raw_guilds = stored.get("guilds")
        guilds = (
            [dict(guild) for guild in raw_guilds if isinstance(guild, Mapping)]
            if isinstance(raw_guilds, list)
            else []
        )
        refresh_token = stored.get("discordRefreshTokenEncrypted")
        try:
            renewed = await self._renew_if_needed(token, expires_at, current)
        except Exception:
            # A transient renewal outage must not invalidate an otherwise active session.
            renewed = True
        if not renewed:
            return None

        return DashboardSession(
            token=token,
            user=dict(user),
            guilds=guilds,
            discord_refresh_token_encrypted=(
                refresh_token if isinstance(refresh_token, str) and refresh_token else None
            ),
            expires_at=(
                current + SESSION_TTL
                if expires_at - current <= SESSION_TTL - SESSION_RENEW_WINDOW and renewed
                else expires_at
            ),
        )

    async def update_discord_guilds(
        self,
        token: str,
        guilds: Sequence[Mapping[str, Any]],
        encrypted_refresh_token: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Persist a refreshed guild snapshot and rotated encrypted refresh token."""
        if not _valid_session_token(token):
            return False
        if not isinstance(encrypted_refresh_token, str) or not encrypted_refresh_token:
            return False
        normalized_guilds = [
            dict(guild) for guild in guilds if isinstance(guild, Mapping)
        ]
        current = _utc_now(now)
        result = await self._collection.update_one(
            {
                "tokenHash": hash_session_token(token),
                "expiresAt": {"$gt": current},
            },
            {
                "$set": {
                    "guilds": normalized_guilds,
                    "discordRefreshTokenEncrypted": encrypted_refresh_token,
                    "updatedAt": current,
                }
            },
        )
        return getattr(result, "matched_count", 0) > 0

    async def delete_session(self, token: object) -> bool:
        """Delete the persistent hashed session so all app instances see logout."""
        if not _valid_session_token(token):
            return False
        result = await self._collection.delete_one(
            {"tokenHash": hash_session_token(token)}
        )
        return bool(getattr(result, "deleted_count", 0))

"""Single-use, user-bound Spotify OAuth state grants."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol


STATE_PATTERN = re.compile(r"[A-Za-z0-9_-]{40,64}")
STATE_TTL = timedelta(minutes=10)


class AsyncSpotifyStateCollection(Protocol):
    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> Any: ...

    async def insert_one(self, document: Mapping[str, Any]) -> Any: ...

    async def find_one_and_delete(self, query: Mapping[str, Any]) -> Any: ...


def hash_spotify_state(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def _now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(UTC)
    if current.tzinfo is None:
        return current.replace(tzinfo=UTC)
    return current.astimezone(UTC)


async def issue_spotify_oauth_state(
    state: object,
    *,
    user_id: object,
    redirect_uri: object,
    collection: AsyncSpotifyStateCollection | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Store only the state hash and bind it to one authenticated Discord user."""
    if not isinstance(state, str) or not STATE_PATTERN.fullmatch(state):
        return {"success": False, "reason": "invalid_state"}
    if not isinstance(user_id, str) or not re.fullmatch(r"[0-9]{17,20}", user_id):
        return {"success": False, "reason": "invalid_user"}
    if not isinstance(redirect_uri, str) or not redirect_uri.startswith("https://"):
        return {"success": False, "reason": "invalid_redirect"}
    if collection is None:
        return {"success": False, "reason": "state_store_unavailable"}

    try:
        await collection.create_index([("stateHash", 1)], unique=True)
        await collection.create_index([("expiresAt", 1)], expireAfterSeconds=0)
        await collection.insert_one(
            {
                "stateHash": hash_spotify_state(state),
                "userId": user_id,
                "redirectUri": redirect_uri,
                "expiresAt": _now(now) + STATE_TTL,
            }
        )
        return {"success": True}
    except Exception as error:
        if getattr(error, "code", None) == 11000:
            return {"success": False, "reason": "duplicate_state"}
        return {"success": False, "reason": "state_store_unavailable"}


async def consume_spotify_oauth_state(
    state: object,
    *,
    collection: AsyncSpotifyStateCollection | None,
    now: datetime | None = None,
) -> dict[str, str] | None:
    """Atomically redeem one unexpired state once and return its bound identity."""
    if not isinstance(state, str) or not STATE_PATTERN.fullmatch(state):
        return None
    if collection is None:
        raise TypeError("Spotify OAuth state collection is required.")

    record = await collection.find_one_and_delete(
        {
            "stateHash": hash_spotify_state(state),
            "expiresAt": {"$gt": _now(now)},
        }
    )
    if not isinstance(record, Mapping):
        return None

    user_id = record.get("userId")
    redirect_uri = record.get("redirectUri")
    if (
        not isinstance(user_id, str)
        or not re.fullmatch(r"[0-9]{17,20}", user_id)
        or not isinstance(redirect_uri, str)
        or not redirect_uri.startswith("https://")
    ):
        return None
    return {"userId": user_id, "redirectUri": redirect_uri}

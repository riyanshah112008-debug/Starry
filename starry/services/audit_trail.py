"""Structured dashboard audit-trail persistence and redaction."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

logger = logging.getLogger(__name__)

SENSITIVE_KEY_PATTERN = re.compile(
    r"(token|secret|password|passwd|authorization|cookie|session|credential|key)",
    re.IGNORECASE,
)
MAX_SUMMARY_LENGTH = 500
MAX_METADATA_KEYS = 24
MAX_TEXT_LENGTH = 200
MAX_NESTED_DEPTH = 3
MAX_ARRAY_ENTRIES = 12
MAX_ACTION_LENGTH = 120
MAX_TARGET_TYPE_LENGTH = 60
MAX_TARGET_ID_LENGTH = 120


def _clip(value: Any, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text[:limit] if text else None


def normalize_actor(actor: Any) -> dict[str, str | None]:
    """Persist only the small actor identity allowlist."""
    if not isinstance(actor, Mapping):
        actor = {}
    actor_id = _clip(actor.get("id"), MAX_TEXT_LENGTH)
    avatar = actor.get("avatar")
    avatar_url = None
    if isinstance(avatar, str) and avatar:
        if avatar.startswith(("https://", "http://")):
            avatar_url = avatar[:500]
        elif re.fullmatch(r"[A-Za-z0-9_-]+", avatar) and actor_id:
            extension = "gif" if avatar.startswith("a_") else "png"
            avatar_url = (
                f"https://cdn.discordapp.com/avatars/{actor_id}/{avatar}.{extension}?size=64"
            )
    return {
        "actorId": actor_id,
        "actorUsername": _clip(actor.get("username"), MAX_TEXT_LENGTH),
        "actorGlobalName": _clip(
            actor.get("globalName") or actor.get("global_name") or actor.get("displayName"),
            MAX_TEXT_LENGTH,
        ),
        "actorAvatar": avatar_url,
    }


def redact_value(value: Any, depth: int = 0, seen: set[int] | None = None) -> Any:
    """Redact sensitive nested keys and bound audit metadata size."""
    if isinstance(value, str):
        return value if len(value) <= MAX_TEXT_LENGTH else value[:MAX_TEXT_LENGTH] + "…"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (datetime, date)):
        try:
            return value.isoformat()
        except (ValueError, OverflowError):
            return None
    if depth >= MAX_NESTED_DEPTH:
        return "[max depth]"

    visited = seen if seen is not None else set()
    identity = id(value)
    if identity in visited:
        return "[circular]"

    visited.add(identity)
    try:
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            items = [redact_value(item, depth + 1, visited) for item in value[:MAX_ARRAY_ENTRIES]]
            if len(value) > MAX_ARRAY_ENTRIES:
                items.append("[truncated]")
            return items
        if isinstance(value, Mapping):
            clean: dict[str, Any] = {}
            for index, (key, nested) in enumerate(value.items()):
                if index >= MAX_METADATA_KEYS:
                    clean["__truncated"] = True
                    break
                key_text = str(key)[:MAX_TEXT_LENGTH]
                clean[key_text] = (
                    "[redacted]"
                    if SENSITIVE_KEY_PATTERN.search(key_text)
                    else redact_value(nested, depth + 1, visited)
                )
            return clean
        return str(value)[:MAX_TEXT_LENGTH]
    finally:
        visited.discard(identity)


def sanitize_changes(changes: Any) -> dict[str, Any] | None:
    if not isinstance(changes, Mapping):
        return None
    clean: dict[str, Any] = {}
    for index, (key, value) in enumerate(changes.items()):
        if index >= MAX_METADATA_KEYS:
            clean["__truncated"] = True
            break
        key_text = str(key)[:MAX_TEXT_LENGTH]
        clean[key_text] = (
            "[redacted]"
            if SENSITIVE_KEY_PATTERN.search(key_text)
            else redact_value(value)
        )
    return clean or None


def _timestamp(value: Any) -> str | None:
    if isinstance(value, (datetime, date)):
        try:
            return value.isoformat()
        except (ValueError, OverflowError):
            return None
    return value if isinstance(value, str) else None


def serialize_audit_event(document: Mapping[str, Any]) -> dict[str, Any]:
    """Return only the public audit-event fields; never expose Mongo internals."""
    return {
        "id": str(document.get("_id") or ""),
        "guildId": _clip(document.get("guildId"), MAX_TEXT_LENGTH),
        "actorId": _clip(document.get("actorId"), MAX_TEXT_LENGTH),
        "actorUsername": _clip(document.get("actorUsername"), MAX_TEXT_LENGTH),
        "actorGlobalName": _clip(document.get("actorGlobalName"), MAX_TEXT_LENGTH),
        "actorAvatar": _clip(document.get("actorAvatar"), 500),
        "action": _clip(document.get("action"), MAX_ACTION_LENGTH),
        "targetType": _clip(document.get("targetType"), MAX_TARGET_TYPE_LENGTH),
        "targetId": _clip(document.get("targetId"), MAX_TARGET_ID_LENGTH),
        "summary": _clip(document.get("summary"), MAX_SUMMARY_LENGTH),
        "changes": sanitize_changes(document.get("changes")),
        "success": document.get("success") is not False,
        "source": _clip(document.get("source"), 40) or "dashboard",
        "ip": _clip(document.get("ip"), 64),
        "createdAt": _timestamp(document.get("createdAt")),
    }


class AuditTrailService:
    """Read and write bounded, redacted guild audit events."""

    def __init__(self, collection: Any) -> None:
        self._collection = collection

    async def record_audit_event(self, event: Any) -> bool:
        try:
            options = event if isinstance(event, Mapping) else {}
            guild_id = options.get("guildId")
            action = options.get("action")
            if (
                not isinstance(guild_id, str)
                or not guild_id
                or not isinstance(action, str)
                or not action
            ):
                return False

            actor = normalize_actor(options.get("actor"))
            record = {
                "guildId": guild_id[:20],
                **actor,
                "action": action[:MAX_ACTION_LENGTH],
                "targetType": _clip(options.get("targetType"), MAX_TARGET_TYPE_LENGTH),
                "targetId": _clip(options.get("targetId"), MAX_TARGET_ID_LENGTH),
                "summary": _clip(options.get("summary"), MAX_SUMMARY_LENGTH),
                "changes": sanitize_changes(options.get("changes")),
                "success": options.get("success") is not False,
                "source": _clip(options.get("source"), 40) or "dashboard",
                "ip": _clip(options.get("ip"), 64),
            }
            await self._collection.insert_one(record)
            return True
        except Exception as exc:
            logger.warning("Audit event write deferred (%s)", type(exc).__name__)
            return False

    async def get_audit_trail(
        self,
        guild_id: str,
        *,
        limit: int = 50,
        action: str | None = None,
        actor_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not isinstance(guild_id, str) or not guild_id:
            return []
        selected_limit = min(max(int(limit), 1), 200)
        query: dict[str, Any] = {"guildId": guild_id}
        if isinstance(action, str) and action:
            query["action"] = action[:MAX_ACTION_LENGTH]
        if isinstance(actor_id, str) and actor_id:
            query["actorId"] = actor_id[:MAX_TEXT_LENGTH]

        cursor = self._collection.find(query).sort("createdAt", -1).limit(selected_limit)
        records = await cursor.to_list(length=selected_limit)
        return [
            serialize_audit_event(record)
            for record in records
            if isinstance(record, Mapping)
        ]

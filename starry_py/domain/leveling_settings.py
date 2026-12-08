"""Schema-compatible LevelSettings defaults and safe serialization."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import date, datetime
from typing import Any


DEFAULT_LEVEL_SETTINGS: dict[str, Any] = {
    "enabled": True,
    "embedEnabled": False,
    "announcementChannelId": None,
    "logChannelId": None,
    "title": "Congratulations {user}!",
    "description": (
        "Your active participation in **{server}** has paid off! "
        "You reached **Level {level}**!"
    ),
    "color": "#5865F2",
    "image": "",
    "thumbnail": "avatar",
    "footer": "{server} • Leveling System",
    "pingContent": "✨ Level Up! ✨ <@{user}> just hit **Level {level}**!",
    "roleRewards": [],
    "messageXpMin": 15,
    "messageXpMax": 25,
    "messageCooldownSeconds": 60,
    "voiceXpPerMinute": 5,
    "ignoredChannelIds": [],
    "ignoredRoleIds": [],
    "authorName": "LEVEL UP UNLOCKED",
}


def _merge_known(default: Any, supplied: Any) -> Any:
    if isinstance(default, Mapping):
        merged = deepcopy(dict(default))
        if isinstance(supplied, Mapping):
            for key, value in supplied.items():
                if key in merged:
                    merged[key] = _merge_known(merged[key], value)
        return merged
    if isinstance(default, list):
        return list(supplied) if isinstance(supplied, list) else deepcopy(default)
    if default is None:
        return deepcopy(supplied) if isinstance(supplied, str) else None
    if supplied is None:
        return deepcopy(default)
    if isinstance(default, bool):
        return supplied if isinstance(supplied, bool) else deepcopy(default)
    if isinstance(default, int) and not isinstance(default, bool):
        return (
            supplied
            if isinstance(supplied, int) and not isinstance(supplied, bool)
            else deepcopy(default)
        )
    if isinstance(default, str):
        return supplied if isinstance(supplied, str) else deepcopy(default)
    return deepcopy(default)


def _json_safe(value: Any, depth: int = 0) -> Any:
    if depth > 8:
        return None
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {
            str(key): _json_safe(nested, depth + 1)
            for key, nested in value.items()
            if key not in {"__v"}
        }
    if isinstance(value, list):
        return [_json_safe(item, depth + 1) for item in value[:100]]
    return None


def serialize_level_settings(
    guild_id: str,
    document: Mapping[str, Any] | None,
) -> dict[str, Any]:
    merged = _merge_known(DEFAULT_LEVEL_SETTINGS, document or {})
    merged["guildId"] = guild_id
    return _json_safe(merged)

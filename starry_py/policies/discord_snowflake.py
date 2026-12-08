"""Validation helpers for Discord snowflake identifiers."""

from __future__ import annotations

import re
from collections.abc import Mapping
from types import MappingProxyType


_SNOWFLAKE_PATTERN = re.compile(r"[0-9]{17,20}")


def require_discord_snowflake(value: object, field_name: str = "Discord ID") -> str:
    """Accept only a 17- to 20-digit Discord ID string."""
    if not isinstance(value, str) or _SNOWFLAKE_PATTERN.fullmatch(value) is None:
        raise TypeError(f"Invalid {field_name}; expected a Discord snowflake.")
    return value


def build_birthday_filter(guild_id: object, user_id: object) -> Mapping[str, str]:
    """Build an immutable, validated Mongo-compatible birthday filter."""
    return MappingProxyType(
        {
            "guildId": require_discord_snowflake(guild_id, "guild ID"),
            "userId": require_discord_snowflake(user_id, "user ID"),
        }
    )

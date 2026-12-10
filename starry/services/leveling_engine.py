"""Leveling math and message rendering, ported from src/modules/leveling.js.

Node behaviour mirrored exactly:

- ``calculateLevel(xp)``  = ``floor(0.1 * sqrt(xp))`` — negative or missing XP
  is treated as 0 (the Node schema forbids negative XP, so this only converts
  a NaN corner case into a safe value).
- ``xpForNextLevel(level)`` = ``((level + 1) / 0.1) ** 2``.
- Placeholder replacement is case-sensitive for leveling messages, and
  ``{xp}`` uses en-US thousands grouping (Node ``toLocaleString()``).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

DEFAULT_LEVEL_UP_MESSAGE = "✨ Level Up! ✨ <@{user}> just hit **Level {level}**!"
LEGACY_DEFAULT_LEVEL_UP_MESSAGE = "**Level Up:** <@{user}>"

DEFAULT_CARD_AUTHOR = "LEVEL UP UNLOCKED"
DEFAULT_CARD_TITLE = "Congratulations {user}!"
DEFAULT_CARD_DESCRIPTION = (
    "Your active participation in **{server}** has paid off! "
    "You reached **Level {level}**!"
)
DEFAULT_CARD_COLOR = "#5865F2"
DEFAULT_CARD_FOOTER = "{server} • Leveling System"

_HEX_COLOR_PATTERN = re.compile(r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")


def calculate_level(xp: int | float | None) -> int:
    """Mirror Node ``calculateLevel``: ``floor(0.1 * sqrt(xp))``."""
    if xp is None or xp <= 0:
        return 0
    return math.floor(0.1 * math.sqrt(xp))


def xp_for_next_level(current_level: int) -> float:
    """Mirror Node ``xpForNextLevel``: ``((level + 1) / 0.1) ** 2``."""
    return ((current_level + 1) / 0.1) ** 2


def is_valid_hex_color(color: Any) -> bool:
    """Mirror Node ``isValidHex``: optional 3 or 6 hex digits after ``#``."""
    if not color or not isinstance(color, str) or color == "undefined":
        return False
    return _HEX_COLOR_PATTERN.fullmatch(color.strip()) is not None


def replace_level_placeholders(
    text: Any,
    *,
    user_id: str,
    username: str | None = None,
    tag: str | None = None,
    server_name: str | None = None,
    level: int = 0,
    xp: int = 0,
    member_count: int | None = None,
) -> str:
    """Mirror Node ``replaceLvlPlaceholders`` (case-sensitive placeholders)."""
    if not text or not isinstance(text, str) or text == "undefined":
        return ""
    replacements = {
        "{user}": f"<@{user_id}>",
        "{username}": username or "User",
        "{tag}": tag or username or "User",
        "{server}": server_name or "Server",
        "{level}": f"{level}",
        "{xp}": f"{xp:,}",
        "{count}": f"{member_count or 0}",
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    return text


def has_custom_level_up_card(settings: Mapping[str, Any] | None) -> bool:
    """Mirror Node ``hasCustomLevelUpCard`` default-string comparison."""
    settings = settings or {}
    return bool(
        (settings.get("authorName") and settings["authorName"] != DEFAULT_CARD_AUTHOR)
        or (settings.get("title") and settings["title"] != DEFAULT_CARD_TITLE)
        or (
            settings.get("description")
            and settings["description"] != DEFAULT_CARD_DESCRIPTION
        )
        or (
            settings.get("color")
            and str(settings["color"]).upper() != DEFAULT_CARD_COLOR
        )
        or (settings.get("footer") and settings["footer"] != DEFAULT_CARD_FOOTER)
        or (settings.get("image") and str(settings["image"]).strip())
        or (settings.get("thumbnail") and settings["thumbnail"] != "avatar")
    )

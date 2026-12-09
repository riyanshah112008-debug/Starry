"""Birthday scheduling logic, ported from src/modules/birthdayEngine.js.

Node behaviour mirrored exactly:

- ``dateInZone`` resolves the calendar date in a guild timezone and builds the
  zero-padded ``YYYY-MM-DD`` key used for ``lastAnnouncedDate`` bookkeeping.
- Announcement matching is ``guildId`` + ``month`` + ``day`` (with
  ``lastAnnouncedDate != today``), so a February 29 entry simply never matches
  in non-leap years — identical to Node (no leap-day shifting exists there).
- Birthday placeholders are replaced **case-insensitively** (Node ``/gi``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_BIRTHDAY_MESSAGE = (
    "🎂 Happy birthday {user}! We hope your day is full of joy, "
    "laughter and lovely surprises. 💖"
)
DEFAULT_BIRTHDAY_ROLE_NAME = "🎂 Birthday Star"
DEFAULT_BIRTHDAY_ROLE_COLOR = "#F472B6"

_PLACEHOLDER_PATTERN = re.compile(r"\{(user|username|server)\}", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ZonedDate:
    """Calendar date in a guild timezone plus the storage key."""

    year: str
    month: int
    day: int
    key: str


def today_in_zone(
    timezone_name: str | None,
    when: datetime | None = None,
) -> ZonedDate:
    """Mirror Node ``dateInZone``: calendar date plus ``YYYY-MM-DD`` key."""
    try:
        zone = ZoneInfo(timezone_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown timezone: {timezone_name!r}") from exc
    resolved = (
        when.astimezone(zone)
        if when is not None
        else datetime.now(tz=zone)
    )
    key = (
        f"{resolved.year:04d}-"
        f"{resolved.month:02d}-"
        f"{resolved.day:02d}"
    )
    return ZonedDate(
        year=str(resolved.year), month=resolved.month, day=resolved.day, key=key
    )


def birthday_announcement_filter(guild_id: str, today: ZonedDate) -> dict[str, Any]:
    """Mongo query mirroring the Node ``Birthday.find`` announcement pass."""
    return {
        "guildId": guild_id,
        "month": today.month,
        "day": today.day,
        "lastAnnouncedDate": {"$ne": today.key},
    }


def expired_role_filter(guild_id: str, today_key: str) -> dict[str, Any]:
    """Mongo query mirroring Node ``removeExpiredBirthdayRoles``."""
    return {
        "guildId": guild_id,
        "birthdayRoleGrantedDate": {"$ne": "", "$lt": today_key},
        "birthdayRoleId": {"$ne": ""},
    }


def render_birthday_message(
    raw: str | None,
    *,
    user_mention: str,
    display_name: str,
    server_name: str,
) -> str:
    """Replace ``{user}``, ``{username}`` and ``{server}`` case-insensitively."""
    template = raw or DEFAULT_BIRTHDAY_MESSAGE

    def replace(match: re.Match[str]) -> str:
        placeholder = match.group(1).lower()
        if placeholder == "user":
            return user_mention
        if placeholder == "username":
            return display_name
        return server_name

    return _PLACEHOLDER_PATTERN.sub(replace, template)


def birthday_role_name(settings: Mapping[str, Any] | None) -> str:
    """Mirror ``ensureBirthdayRole``: trimmed, max 100 chars, default fallback."""
    settings = settings or {}
    name = str(settings.get("roleName") or DEFAULT_BIRTHDAY_ROLE_NAME).strip()
    return name[:100] or DEFAULT_BIRTHDAY_ROLE_NAME


def birthday_role_color(settings: Mapping[str, Any] | None) -> str:
    """Hex-validated role color (3 or 6 digits) or the Starry pink default."""
    settings = settings or {}
    color = settings.get("roleColor") or ""
    if re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", color):
        return color
    return DEFAULT_BIRTHDAY_ROLE_COLOR


def role_ping_prefix(mention_role_id: str | None) -> str:
    """Node: ``settings.mentionRoleId ? '<@&' + id + '> ' : ''``."""
    return f"<@&{mention_role_id}> " if mention_role_id else ""

"""Moderation log embed assembly, ported from buildStarryLogEmbed in
src/commands/moderation/mod.js.

The Discord.js ``EmbedBuilder`` call chain becomes a plain payload dict so the
gateway layer can hand it to discord.py. Every default, field name, emoji and
inline flag mirrors the Node original, including ``parseModeratorDisplay``'s
bot-execution attribution ("human moderator via bot" extraction from reasons).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

DEFAULT_LOG_COLOR = "#ED4245"

_HUMAN_ID_IN_REASON = re.compile(
    r"(?:mod(?:erator)?|by|responsible|staff|user)[:\s]*<@!?(\d{17,19})>|(\d{17,19})",
    re.IGNORECASE,
)
_HUMAN_TAG_IN_REASON = re.compile(
    r"(?:responsible\s*mod(?:erator)?|mod(?:erator)?|by|issued\s*by)[:\s]*"
    r"([a-zA-Z0-9_.]+)(?:#\d{4})?",
    re.IGNORECASE,
)


def safe_icon(url: str | None) -> str | None:
    """Node ``safeIcon``: only http(s) URLs are usable as icon URLs."""
    if not url or not isinstance(url, str):
        return None
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return url.strip()
    return None


def parse_moderator_display(
    moderator: Mapping[str, Any] | None,
    reason: str | None,
    member_lookup: Callable[[str], tuple[str, str] | None] | None = None,
) -> str:
    """Mirror Node ``parseModeratorDisplay``.

    ``member_lookup`` maps a lowercase username to ``(id, tag)`` when the
    caller has a member cache (Node searches ``guild.members.cache``).
    """
    if not moderator:
        return "`Audit Log / Discord UI`"

    is_bot = bool(moderator.get("bot"))
    fallback_tag = moderator.get("tag") or moderator.get("username") or ""
    if not is_bot:
        return f"<@{moderator.get('id')}> (`{fallback_tag}`)"

    human_display = None
    if reason:
        id_match = _HUMAN_ID_IN_REASON.search(reason)
        if id_match:
            found_id = id_match.group(1) or id_match.group(2)
            if found_id and found_id != moderator.get("id"):
                human_display = f"<@{found_id}>"

        if not human_display:
            tag_match = _HUMAN_TAG_IN_REASON.search(reason)
            if tag_match and tag_match.group(1):
                username = tag_match.group(1).lower()
                found = member_lookup(username) if member_lookup else None
                if found:
                    human_display = f"<@{found[0]}> (`{found[1]}`)"
                else:
                    human_display = f"`{tag_match.group(1)}`"

    if human_display:
        return f"{human_display} (using <@{moderator.get('id')}>)"
    return f"<@{moderator.get('id')}> (`{fallback_tag}`) [Bot]"


def build_moderation_log(
    *,
    title: str,
    emoji: str | None = None,
    color: str | None = None,
    target: Mapping[str, Any] | None = None,
    moderator: Mapping[str, Any] | None = None,
    reason: str | None = None,
    duration: str | None = None,
    expires_at: datetime | None = None,
    case_id: int | None = None,
    extra_fields: list[dict[str, Any]] | None = None,
    guild_icon_url: str | None = None,
    member_lookup: Callable[[str], tuple[str, str] | None] | None = None,
) -> dict[str, Any]:
    """Assemble the Starry security log payload (Node ``buildStarryLogEmbed``)."""
    target_avatar = _target_avatar(target) or guild_icon_url

    fields: list[dict[str, Any]] = []
    if target:
        target_tag = (
            target.get("tag")
            or (target.get("user") or {}).get("tag")
            or target.get("username")
            or "Unknown User"
        )
        target_id = target.get("id") or "N/A"
        fields.append(
            {
                "name": "\U0001F464 Target User",
                "value": (
                    f"<@{target_id}> (`{target_tag}`)\n**User ID:** `{target_id}`"
                ),
                "inline": False,
            }
        )

    fields.append(
        {
            "name": "\U0001F6E1\ufe0f Moderator",
            "value": parse_moderator_display(moderator, reason, member_lookup),
            "inline": False,
        }
    )

    if case_id:
        fields.append(
            {"name": "\U0001F3F7\ufe0f Case ID", "value": f"`#{case_id}`", "inline": True}
        )
    if duration:
        fields.append({"name": "⏳ Duration", "value": f"`{duration}`", "inline": True})
    if expires_at:
        timestamp = int(expires_at.timestamp())
        fields.append(
            {
                "name": "⏰ Until",
                "value": f"<t:{timestamp}:F> (<t:{timestamp}:R>)",
                "inline": True,
            }
        )
    if reason:
        fields.append(
            {"name": "\U0001F4DD Reason", "value": f">>> {reason}", "inline": False}
        )

    for field in extra_fields or []:
        fields.append(field)

    footer_user_id = (target or {}).get("id") or "N/A"
    return {
        "color": color or DEFAULT_LOG_COLOR,
        "author": {
            "name": f"{emoji + ' ' if emoji else ''}{title}",
            "icon_url": safe_icon(target_avatar),
        },
        "fields": fields,
        "footer": {
            "text": f"User ID: {footer_user_id} • Starry Security Engine",
            "icon_url": safe_icon(guild_icon_url),
        },
    }


def _target_avatar(target: Mapping[str, Any] | None) -> str | None:
    if not target:
        return None
    avatar = target.get("avatar")
    if callable(avatar):
        avatar = avatar()
    return avatar

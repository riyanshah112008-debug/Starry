"""Welcome and goodbye message rendering, ported from src/modules/welcome.js
and src/modules/goodbye.js.

Node behaviour mirrored exactly:

- Placeholders are case-sensitive: ``{user}`` -> ``<@id>``, plus
  ``{username}``, ``{tag}``, ``{server}`` and ``{count}``.
- Welcome rendering has no username fallback (Node reads
  ``member.user.username`` directly); goodbye rendering falls back to
  ``'User'`` when username/tag are missing.
- Runtime defaults are resolved with the literal string ``'undefined'``
  treated as unset (Node truthiness check ``!== 'undefined'``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

WELCOME_DEFAULT_PING = "💫 Welcome {user}! Grab a seat and enjoy your stay! 🥂"
WELCOME_DEFAULT_TITLE = "✨ WELCOME TO {server} ✨"
WELCOME_DEFAULT_DESCRIPTION = (
    "💖 Hello {user}! We are so overjoyed to have you join our family! 🌟"
)
WELCOME_DEFAULT_FOOTER = "✨ Enjoy your stellar journey in {server}! ✨"

GOODBYE_DEFAULT_TITLE = "\U0001F940 FAREWELL FROM {server} \U0001F940"
GOODBYE_DEFAULT_DESCRIPTION = (
    "Goodbye {user}! We are sad to see you leave our community. "
    "We wish you the absolute best on your journey! ✨"
)

_PLACEHOLDERS = ("{user}", "{username}", "{tag}", "{server}", "{count}")

# Node: str.trim().replace(/[`<>\s]/g, '')
_INVITE_CODE_CLEANUP = re.compile(r"[`<>\s]")


def _resolved(settings: Mapping[str, Any] | None, key: str, default: str) -> str:
    """Node: ``settings.x && settings.x !== 'undefined' ? settings.x : default``."""
    value = (settings or {}).get(key)
    if value and value != "undefined":
        return value
    return default


def render_placeholders(
    text: str,
    *,
    user_id: str,
    username: str,
    tag: str,
    server_name: str,
    member_count: int,
) -> str:
    """Case-sensitive placeholder replacement shared by both modules."""
    replacements = {
        "{user}": f"<@{user_id}>",
        "{username}": username,
        "{tag}": tag,
        "{server}": server_name,
        "{count}": f"{member_count}",
    }
    for placeholder in _PLACEHOLDERS:
        text = text.replace(placeholder, replacements[placeholder])
    return text


def clean_invite_code(code: str | None) -> str:
    """Node: ``str.trim().replace(/[\\`\\<\\>\\s]/g, '')``."""
    return _INVITE_CODE_CLEANUP.sub("", (code or "").strip())


def render_welcome_message(
    template: str | None,
    *,
    user_id: str,
    username: str,
    tag: str,
    server_name: str,
    member_count: int,
) -> str:
    """Welcome greeting (no fallbacks — Node reads the member fields directly)."""
    return render_placeholders(
        template or WELCOME_DEFAULT_DESCRIPTION,
        user_id=user_id,
        username=username,
        tag=tag,
        server_name=server_name,
        member_count=member_count,
    )


def render_goodbye_message(
    template: str | None,
    *,
    user_id: str,
    username: str | None,
    tag: str | None,
    server_name: str,
    member_count: int,
) -> str:
    """Goodbye greeting (Node falls back to ``'User'`` when fields are empty)."""
    return render_placeholders(
        template or GOODBYE_DEFAULT_DESCRIPTION,
        user_id=user_id,
        username=username or "User",
        tag=tag or username or "User",
        server_name=server_name,
        member_count=member_count,
    )


def welcome_display_strings(settings: Mapping[str, Any] | None) -> dict[str, str]:
    """Resolve welcome ping/title/description/footer with Node defaults."""
    settings = settings or {}
    return {
        "ping": _resolved(settings, "pingContent", WELCOME_DEFAULT_PING),
        "title": _resolved(settings, "title", WELCOME_DEFAULT_TITLE),
        "description": _resolved(settings, "description", WELCOME_DEFAULT_DESCRIPTION),
        "footer": _resolved(settings, "footer", WELCOME_DEFAULT_FOOTER),
    }


def goodbye_display_strings(settings: Mapping[str, Any] | None) -> dict[str, str]:
    """Resolve goodbye title/description with Node defaults."""
    settings = settings or {}
    return {
        "title": _resolved(settings, "title", GOODBYE_DEFAULT_TITLE),
        "description": _resolved(settings, "description", GOODBYE_DEFAULT_DESCRIPTION),
    }

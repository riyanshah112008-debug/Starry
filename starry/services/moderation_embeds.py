"""Wick-style interactive moderation confirmations.

Port target for the Node confirmation flow in ``src/commands/moderation/mod.js``:
destructive punishments (ban / kick / timeout) are never applied immediately.
The bot first posts a dark confirmation embed - target, moderator, optional
duration and reason - with a green ``Save`` button and a red ``Cancel``
button. Only the invoking moderator may press them, and unanswered panels
expire after ``CONFIRMATION_TIMEOUT_SECONDS``.

Like ``moderation_log.py`` the embeds are plain payload dicts so the gateway
layer can hand them to discord.py; ``starry/bot/moderation_views.py`` wraps
them in a real ``discord.ui.View`` for the live bot.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

CONFIRMATION_TIMEOUT_SECONDS = 60

# Button style constants from the Discord API (mirror discord.js ButtonStyle).
STYLE_SUCCESS = 3
STYLE_DANGER = 4

_WICK_CUSTOM_ID = re.compile(r"^wick_(ban|kick|timeout)_(save|cancel)_(\d+)$")

_EMOJI_DEFINITIONS: dict[str, tuple[str, str, str]] = {
    "shield": ("starry_shield", "STARRY_EMOJI_SHIELD_ID", "\U0001F6E1\uFE0F"),
    "ban": ("starry_gavel", "STARRY_EMOJI_BAN_ID", "\U0001F528"),
    "user": ("starry_user", "STARRY_EMOJI_USER_ID", "\U0001F464"),
    "identity": ("starry_identity", "STARRY_EMOJI_IDENTITY_ID", "\U0001FAAA"),
    "timeout": ("starry_timeout", "STARRY_EMOJI_TIMEOUT_ID", "\u23F1\uFE0F"),
    "kick": ("starry_kick", "STARRY_EMOJI_KICK_ID", "\U0001F6AA"),
    "approved": ("starry_approved", "STARRY_EMOJI_APPROVED_ID", "\u2705"),
    "denied": ("starry_denied", "STARRY_EMOJI_DENIED_ID", "\U0001F6AB"),
    "reason": ("starry_reason", "STARRY_EMOJI_REASON_ID", "\U0001F4DD"),
}


def moderation_emoji(kind: str, environ: Mapping[str, str] | None = None) -> str:
    """Return a Starry server emoji, or a safe Unicode fallback."""
    definition = _EMOJI_DEFINITIONS.get(kind)
    if definition is None:
        raise ValueError(f"Unknown Starry moderation emoji: {kind!r}")
    name, env_key, fallback = definition
    source = os.environ if environ is None else environ
    emoji_id = str(source.get(env_key, "")).strip()
    if re.fullmatch(r"\d{17,20}", emoji_id):
        return f"<:{name}:{emoji_id}>"
    return fallback


# Per-action branding. Titles mirror the Wick screenshot set: the confirmation
# states the punishment under review, the executed outcome uses the past-tense
# log title ("Member Banned" etc.) so the reply matches the moderation log.
WICK_ACTIONS: dict[str, dict[str, str]] = {
    "ban": {
        "emoji": moderation_emoji("ban"),
        "label": "Member Ban",
        "past_title": "Member Banned",
    },
    "kick": {
        "emoji": moderation_emoji("kick"),
        "label": "Member Kick",
        "past_title": "Member Kicked",
    },
    "timeout": {
        "emoji": moderation_emoji("timeout"),
        "label": "Member Timeout",
        "past_title": "Member Timed Out",
    },
}

_NEUTRAL_COLOR = "#747F8D"


def _action(action: str) -> dict[str, str]:
    spec = WICK_ACTIONS.get(action)
    if not spec:
        raise ValueError(f"Unknown moderation action: {action!r}")
    return spec


def build_confirmation_embed(
    *,
    action: str,
    target: Mapping[str, Any] | None = None,
    moderator: Mapping[str, Any] | None = None,
    reason: str | None = None,
    duration: str | None = None,
    case_id: int | None = None,
    guild_icon_url: str | None = None,
) -> dict[str, Any]:
    """Wick-style confirmation panel shown before a destructive punishment."""
    spec = _action(action)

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
                "name": f"{moderation_emoji('user')} User",
                "value": f"<@{target_id}> (`{target_tag}`) • **ID:** `{target_id}`",
                "inline": False,
            }
        )
    if moderator:
        mod_tag = moderator.get("tag") or moderator.get("username") or "Unknown"
        mod_id = moderator.get("id") or "N/A"
        fields.append(
            {
                "name": f"{moderation_emoji('shield')} Moderator",
                "value": f"<@{mod_id}> (`{mod_tag}`) • **ID:** `{mod_id}`",
                "inline": False,
            }
        )
    if duration:
        fields.append(
            {
                "name": f"{moderation_emoji('timeout')} Duration",
                "value": f"`{duration}`",
                "inline": True,
            }
        )
    if reason:
        fields.append(
            {
                "name": f"{moderation_emoji('reason')} Reason",
                "value": f">>> {reason}",
                "inline": False,
            }
        )

    return {
        "author": {
            "name": f"{spec['emoji']} {spec['label']} Confirmation",
            "icon_url": None,
        },
        "fields": fields,
        "footer": {"text": f"Starry Moderation Engine \u2022 Case #{case_id or 'N/A'}"},
        "timestamp": datetime.now(UTC).isoformat(),
        "image": None,
        "thumbnail": {"url": guild_icon_url} if guild_icon_url else None,
    }


def build_confirmation_components(
    case_id: int | str, action: str
) -> list[dict[str, Any]]:
    """Green ``Save`` / red ``Cancel`` row with parseable custom ids."""
    _action(action)
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": STYLE_SUCCESS,
                    "label": "Save",
                    "custom_id": f"wick_{action}_save_{case_id}",
                },
                {
                    "type": 2,
                    "style": STYLE_DANGER,
                    "label": "Cancel",
                    "custom_id": f"wick_{action}_cancel_{case_id}",
                },
            ],
        }
    ]


def parse_confirmation_custom_id(custom_id: str | None) -> dict[str, Any] | None:
    """Parse ``wick_<action>_<verdict>_<caseId>`` button ids; None otherwise."""
    if not custom_id:
        return None
    match = _WICK_CUSTOM_ID.match(custom_id.strip())
    if not match:
        return None
    action, verdict, case_id = match.groups()
    return {"action": action, "verdict": verdict, "case_id": int(case_id)}


def interaction_allowed(
    parsed: dict[str, Any] | None,
    *,
    interaction_user_id: str | int | None,
    moderator_id: str | int | None,
) -> bool:
    """Only the moderator who opened the panel may press its buttons."""
    if not parsed:
        return False
    if interaction_user_id is None or moderator_id is None:
        return False
    return str(interaction_user_id) == str(moderator_id)


def build_outcome_embed(
    *,
    action: str,
    verdict: str,
    target: Mapping[str, Any] | None = None,
    moderator: Mapping[str, Any] | None = None,
    reason: str | None = None,
    case_id: int | None = None,
    guild_icon_url: str | None = None,
) -> dict[str, Any]:
    """Post-decision panel: executed (green), cancelled or expired (grey)."""
    spec = _action(action)
    if verdict == "save":
        author_name = f"{spec['emoji']} {spec['past_title']}"
        color = "#2ECC71"
    elif verdict == "cancel":
        author_name = f"{moderation_emoji('denied')} {spec['label']} Cancelled"
        color = "#ED4245"
    elif verdict == "expired":
        author_name = f"{moderation_emoji('timeout')} Confirmation Expired \u2014 no action taken"
        color = _NEUTRAL_COLOR
    else:
        raise ValueError(f"Unknown confirmation verdict: {verdict!r}")

    fields: list[dict[str, Any]] = []
    if target:
        target_id = target.get("id") or "N/A"
        target_tag = (
            target.get("tag")
            or (target.get("user") or {}).get("tag")
            or target.get("username")
            or "Unknown User"
        )
        fields.append(
            {
                "name": f"{moderation_emoji('user')} User",
                "value": f"<@{target_id}> (`{target_tag}`) • **ID:** `{target_id}`",
                "inline": False,
            }
        )
    if moderator:
        mod_tag = moderator.get("tag") or moderator.get("username") or "Unknown"
        mod_id = moderator.get("id") or "N/A"
        fields.append(
            {
                "name": f"{moderation_emoji('shield')} Moderator",
                "value": f"<@{mod_id}> (`{mod_tag}`) • **ID:** `{mod_id}`",
                "inline": False,
            }
        )
    if reason:
        fields.append(
            {
                "name": f"{moderation_emoji('reason')} Reason",
                "value": f">>> {reason}",
                "inline": False,
            }
        )

    return {
        "color": color,
        "author": {"name": author_name, "icon_url": None},
        "fields": fields,
        "footer": {"text": f"Starry Moderation Engine \u2022 Case #{case_id or 'N/A'}"},
        "timestamp": datetime.now(UTC).isoformat(),
    }

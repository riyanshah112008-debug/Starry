"""Moderation action rules, ported from src/commands/moderation/mod.js and
src/modules/advancedMod.js.

Node behaviour mirrored exactly:

- Timeout duration is an integer number of minutes, clamped by the slash
  command options to 1..40320 (Discord's 28-day maximum) and converted to
  milliseconds.
- Ban message deletion covers 0..7 days; purge takes 1..100 messages.
- Actions log ``"<reason> | By: <moderator tag>"`` and missing reasons default
  to ``"No reason provided"``.
- Hierarchy protection (``canModerate``): owners bypass, missing members are
  moderatable, you cannot moderate yourself, and a target whose top role
  position is >= the moderator's is protected.
- Case IDs are random integers 10000..99999.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable

TIMEOUT_MIN_MINUTES = 1
TIMEOUT_MAX_MINUTES = 40320  # 28 days — Discord's platform maximum
BAN_DELETE_DAYS_MAX = 7
PURGE_MIN_MESSAGES = 1
PURGE_MAX_MESSAGES = 100
DEFAULT_MOD_REASON = "No reason provided"

# From src/modules/advancedMod.js — the invite pattern the bot acts on.
DISCORD_INVITE_PATTERN = re.compile(
    r"(discord\.gg/|discord\.com/invite/)[a-zA-Z0-9-]+",
    re.IGNORECASE,
)


def timeout_duration_ms(minutes: int | None) -> int:
    """Validate a timeout length in minutes and return milliseconds."""
    if not isinstance(minutes, int) or isinstance(minutes, bool):
        raise ValueError("Timeout duration must be an integer number of minutes.")
    if not TIMEOUT_MIN_MINUTES <= minutes <= TIMEOUT_MAX_MINUTES:
        raise ValueError(
            "Timeout duration must be between 1 and 40320 minutes (28 days)."
        )
    return minutes * 60 * 1000


def validate_ban_delete_days(days: int | None) -> int:
    """Validate the ``delete_days`` option (0..7, matching the Node option)."""
    if (
        not isinstance(days, int)
        or isinstance(days, bool)
        or not 0 <= days <= BAN_DELETE_DAYS_MAX
    ):
        raise ValueError("Ban message deletion must be between 0 and 7 days.")
    return days


def validate_purge_amount(amount: int | None) -> int:
    """Validate the purge ``amount`` option (1..100, matching the Node option)."""
    if (
        not isinstance(amount, int)
        or isinstance(amount, bool)
        or not PURGE_MIN_MESSAGES <= amount <= PURGE_MAX_MESSAGES
    ):
        raise ValueError("Purge amount must be between 1 and 100 messages.")
    return amount


def with_moderator_suffix(reason: str | None, moderator_tag: str) -> str:
    """Node: ``${reason} | By: ${user.tag}`` with the default-reason fallback."""
    return f"{reason or DEFAULT_MOD_REASON} | By: {moderator_tag}"


def can_moderate(
    *,
    is_owner: bool,
    target_exists: bool,
    target_id: str | None,
    moderator_id: str,
    moderator_top_position: int,
    target_top_position: int | None,
) -> bool:
    """Mirror Node ``canModerate`` (role-hierarchy protection)."""
    if is_owner:
        return True
    if not target_exists or target_id is None:
        return True
    if target_id == moderator_id:
        return False
    if (target_top_position or 0) >= moderator_top_position:
        return False
    return True


def generate_case_id(rng: Callable[[], float] | None = None) -> int:
    """Node: ``Math.floor(Math.random() * 90000) + 10000`` -> 10000..99999."""
    chooser = rng if rng is not None else secrets.SystemRandom().random
    return int(chooser() * 90000) + 10000


def contains_discord_invite(content: str | None) -> bool:
    """True when the content contains a Discord invite link."""
    return bool(content) and DISCORD_INVITE_PATTERN.search(content) is not None

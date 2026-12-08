"""Server-side object-level access policy for premium payment orders."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def _to_bigint_compatible(value: Any) -> int:
    """Parse values accepted by JavaScript BigInt for permission bitfields."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return 0
        lowered = candidate.lower()
        if lowered.startswith(("0x", "0b", "0o")):
            return int(candidate, 0)
        return int(candidate, 10)
    raise ValueError("invalid permission bitfield")


def can_access_premium_order(
    order: Mapping[str, Any] | None,
    session: Mapping[str, Any] | None,
    bot_owners: Sequence[Any] = (),
) -> bool:
    """Allow only the order owner, an authorized guild manager, or a bot owner."""
    if not isinstance(order, Mapping) or not isinstance(session, Mapping):
        return False

    user = session.get("user")
    if not isinstance(user, Mapping) or not user.get("id"):
        return False
    user_id = user["id"]

    if user_id in bot_owners:
        return True
    if order.get("userId") and order.get("userId") == user_id:
        return True

    guild_id = order.get("guildId")
    guilds = session.get("guilds")
    if not guild_id or not isinstance(guilds, list):
        return False

    guild = next(
        (
            entry
            for entry in guilds
            if isinstance(entry, Mapping) and entry.get("id") == guild_id
        ),
        None,
    )
    if guild is None:
        return False

    try:
        permissions = _to_bigint_compatible(guild.get("permissions") or 0)
    except (TypeError, ValueError, OverflowError):
        return False

    return bool(guild.get("owner")) or (permissions & 8) == 8 or (permissions & 32) == 32

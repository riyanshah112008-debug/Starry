"""Giveaway duration parsing and winner drawing, ported from src/modules/giveaway.js.

Node behaviour mirrored here:

- ``parseTime`` accepts ``<number><s|m|h|d|w>`` and returns milliseconds, or
  ``null`` for anything else.
- Ending a giveaway splits stored giveaways into ended (``endsAt <= now``) and
  still-active ones.
- Winners are drawn from non-bot participants **without replacement**, so a
  participant can win at most once, and the draw yields
  ``min(winner_count, len(participants))`` winners.
"""

from __future__ import annotations

import random
import secrets
from collections.abc import Sequence
from typing import Any

DURATION_UNITS_MS: dict[str, int] = {
    "s": 1_000,
    "m": 60_000,
    "h": 60 * 60_000,
    "d": 24 * 60 * 60_000,
    "w": 7 * 24 * 60 * 60_000,
}


def parse_giveaway_duration_ms(duration_text: str | None) -> int | None:
    """Mirror Node ``parseTime``: ``10m`` -> 600000; anything else -> None."""
    if not duration_text:
        return None
    text = duration_text.strip()
    if len(text) < 2:
        return None
    unit = text[-1].lower()
    if unit not in DURATION_UNITS_MS:
        return None
    digits = text[:-1]
    if not digits.isdigit():
        return None
    return int(digits) * DURATION_UNITS_MS[unit]


def partition_ended_giveaways(
    giveaways: Sequence[dict[str, Any]],
    now_ms: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split giveaways into ``(ended, active)`` using ``endsAt <= now``."""
    ended = [g for g in giveaways if g.get("endsAt", 0) <= now_ms]
    active = [g for g in giveaways if g.get("endsAt", 0) > now_ms]
    return ended, active


def eligible_participants(
    user_ids: Sequence[str],
    bot_flags: Sequence[bool] | None = None,
) -> list[str]:
    """Drop bot participants (Node filters ``u.bot`` before drawing)."""
    if bot_flags is None:
        return list(dict.fromkeys(user_ids))
    eligible = [
        user_id
        for user_id, is_bot in zip(user_ids, bot_flags, strict=False)
        if not is_bot
    ]
    return list(dict.fromkeys(eligible))


def draw_giveaway_winners(
    participants: Sequence[str],
    winner_count: int,
    *,
    rng: random.Random | None = None,
) -> list[str]:
    """Draw unique winners without replacement, mirroring the Node splice loop."""
    if winner_count <= 0 or not participants:
        return []
    pool = list(dict.fromkeys(participants))
    draw_count = min(winner_count, len(pool))
    chooser = rng if rng is not None else secrets.SystemRandom()
    return chooser.sample(pool, draw_count)

"""Discord voice bitrate policy ported from Starry's existing resolver."""

from __future__ import annotations

import math
from typing import Any


DISCORD_GUILD_BITRATE_CAPS = (96_000, 128_000, 256_000, 384_000)
FREE_ENCODER_BITRATE = 128_000
PREMIUM_ENCODER_BITRATE = 384_000


def _number(value: Any) -> float:
    """Approximate JavaScript Number coercion for configuration values."""
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return 0.0
        try:
            return float(candidate)
        except ValueError:
            return math.nan
    return math.nan


def get_discord_guild_bitrate_cap(guild_tier: Any, maximum_bitrate: Any = None) -> int:
    tier_number = _number(guild_tier)
    tier = int(tier_number) if math.isfinite(tier_number) and tier_number.is_integer() else 0
    tier_cap = (
        DISCORD_GUILD_BITRATE_CAPS[tier]
        if 0 <= tier < len(DISCORD_GUILD_BITRATE_CAPS)
        else DISCORD_GUILD_BITRATE_CAPS[0]
    )
    reported_cap = _number(maximum_bitrate)
    return min(384_000, int(reported_cap) if reported_cap > 0 else tier_cap, tier_cap)


def resolve_audio_quality(
    *,
    premium: Any = False,
    guild_tier: Any = 0,
    guild_maximum_bitrate: Any = None,
    channel_bitrate: Any = None,
) -> dict[str, Any]:
    guild_cap = get_discord_guild_bitrate_cap(guild_tier, guild_maximum_bitrate)
    reported_channel_cap = _number(channel_bitrate)
    channel_cap = (
        min(int(reported_channel_cap), guild_cap)
        if reported_channel_cap > 0
        else guild_cap
    )
    is_premium = bool(premium)
    encoder_target = PREMIUM_ENCODER_BITRATE if is_premium else FREE_ENCODER_BITRATE
    bitrate_kbps = math.floor(max(16_000, min(encoder_target, guild_cap, channel_cap)) / 1000)
    return {
        "bitrateKbps": bitrate_kbps,
        "bitrate": bitrate_kbps * 1000,
        "premium": is_premium,
        "label": f"{bitrate_kbps} kbps{' • Premium' if is_premium else ''}",
    }

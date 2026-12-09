"""Discord gateway runtime package.

The gateway host lives in :mod:`starry.bot.client`; feature extensions are
added here as migration slices land (one cog module per ported Node feature).
"""

from __future__ import annotations

from starry.bot.client import create_bot

__all__ = ["create_bot"]

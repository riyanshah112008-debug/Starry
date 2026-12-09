"""Per-guild prefix resolution, ported from src/modules/commandHandler.js.

Node behaviour mirrored exactly:

- Default prefix is ``config.DEFAULT_PREFIX`` (``,`` in production config).
- Resolution order per guild: MongoDB ``ServerSettings.prefix`` (raced against
  a 350 ms timeout; a timeout or error silently falls through), then the
  local JSON store (``local?.prefix && local.prefix !== '?'``), then default.
- The resolved prefix (including the default) is cached per guild id.
- ``setCachedPrefix`` accepts falsy input by caching the default, and Node
  also syncs the value back to the local JSON store and MongoDB (fire and
  forget, errors swallowed).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

DEFAULT_PREFIX = ","
PREFIX_LOOKUP_TIMEOUT_S = 0.350  # Node: Promise.race with a 350 ms timeout
LOCAL_STORE_PLACEHOLDER = "?"  # Node: ignores a literal "?" prefix


class GuildPrefixResolver:
    """Async per-guild prefix cache with the Node fallback chain."""

    def __init__(
        self,
        *,
        default_prefix: str = DEFAULT_PREFIX,
        mongo_lookup: Callable[[str], Awaitable[str | None]] | None = None,
        local_lookup: Callable[[str], str | None] | None = None,
        mongo_persist: Callable[[str, str], Awaitable[None]] | None = None,
    ) -> None:
        self.default_prefix = default_prefix or DEFAULT_PREFIX
        self._mongo_lookup = mongo_lookup
        self._local_lookup = local_lookup
        self._mongo_persist = mongo_persist
        self._cache: dict[str, str] = {}

    async def _resolve(self, guild_id: str) -> str:
        resolved: str | None = None

        # 1. MongoDB ServerSettings (bounded by the Node 350 ms race).
        if self._mongo_lookup is not None and guild_id:
            try:
                settings = await asyncio.wait_for(
                    self._mongo_lookup(guild_id), timeout=PREFIX_LOOKUP_TIMEOUT_S
                )
                if settings:
                    resolved = settings
            except Exception:
                # Node: swallowed (empty catch), including the 350 ms timeout;
                # fall through to the local store.
                logger.debug("Prefix lookup failed for guild %s", guild_id)

        # 2. Local JSON store; Node also rejects the literal "?" placeholder.
        if not resolved and self._local_lookup is not None:
            try:
                local = self._local_lookup(guild_id)
            except Exception:  # noqa: BLE001 - Node swallows this too
                local = None
            if local and local != LOCAL_STORE_PLACEHOLDER:
                resolved = local

        return resolved or self.default_prefix

    async def get(self, guild_id: str | None) -> str:
        """Node ``getGuildPrefix`` (no guild id -> default prefix)."""
        if not guild_id:
            return self.default_prefix
        if guild_id in self._cache:
            return self._cache[guild_id]
        prefix = await self._resolve(guild_id)
        self._cache[guild_id] = prefix
        return prefix

    def set(self, guild_id: str | None, prefix: str | None) -> str:
        """Node ``setCachedPrefix``: cache now, then best-effort persistence."""
        if not guild_id:
            return self.default_prefix
        final_prefix = prefix or self.default_prefix
        self._cache[guild_id] = final_prefix

        if self._mongo_persist is not None:
            try:
                asyncio.get_running_loop().create_task(self._persist(guild_id, final_prefix))
            except RuntimeError:
                # No running loop (set outside dispatch); persistence skipped
                # the way Node's fire-and-forget writes are skipped offline.
                logger.debug("Prefix persist skipped (no running loop)")
        return final_prefix

    async def _persist(self, guild_id: str, prefix: str) -> None:
        try:
            await self._mongo_persist(guild_id, prefix)  # type: ignore[misc]
        except Exception:  # noqa: BLE001 - Node: .catch(() => {})
            logger.debug("Prefix persist failed for guild %s", guild_id)

    def invalidate(self, guild_id: str | None = None) -> None:
        if guild_id is None:
            self._cache.clear()
        else:
            self._cache.pop(guild_id, None)


def prefix_predicate(resolver: GuildPrefixResolver) -> Callable[..., Awaitable[str]]:
    """discord.py ``command_prefix`` callable backed by the resolver."""

    async def _prefix(bot: object, message: object) -> str:
        guild_id = getattr(getattr(message, "guild", None), "id", None)
        if guild_id is not None:
            return await resolver.get(str(guild_id))
        return resolver.default_prefix

    return _prefix

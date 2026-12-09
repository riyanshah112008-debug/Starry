"""Parity tests for per-guild prefix resolution (Node commandHandler.js)."""

from __future__ import annotations

import asyncio

import pytest

from starry.bot.prefix import (
    DEFAULT_PREFIX,
    LOCAL_STORE_PLACEHOLDER,
    PREFIX_LOOKUP_TIMEOUT_S,
    GuildPrefixResolver,
    prefix_predicate,
)


def run(coro):  # repo convention: pytest-asyncio runs in strict mode
    return asyncio.run(coro)


def test_defaults_match_node_config() -> None:
    assert DEFAULT_PREFIX == ","  # src/config.js DEFAULT_PREFIX
    assert PREFIX_LOOKUP_TIMEOUT_S == 0.350  # Node Promise.race timeout
    assert LOCAL_STORE_PLACEHOLDER == "?"


def test_default_prefix_without_guild() -> None:
    async def _case() -> None:
        resolver = GuildPrefixResolver()
        assert await resolver.get(None) == DEFAULT_PREFIX
        assert await resolver.get("") == DEFAULT_PREFIX

    run(_case())


def test_mongo_prefix_wins() -> None:
    async def _case() -> None:
        async def mongo(guild_id: str) -> str | None:
            return "?!" if guild_id == "g1" else None

        resolver = GuildPrefixResolver(mongo_lookup=mongo)
        assert await resolver.get("g1") == "?!"

    run(_case())


def test_local_store_fallback() -> None:
    async def _case() -> None:
        async def mongo(guild_id: str) -> str | None:
            return None

        def local(guild_id: str) -> str | None:
            return "+" if guild_id == "g2" else None

        resolver = GuildPrefixResolver(mongo_lookup=mongo, local_lookup=local)
        assert await resolver.get("g2") == "+"

    run(_case())


def test_local_placeholder_prefix_ignored() -> None:
    # Node: `local?.prefix && local.prefix !== '?'`
    async def _case() -> None:
        def local(guild_id: str) -> str | None:
            return "?"

        resolver = GuildPrefixResolver(local_lookup=local)
        assert await resolver.get("g3") == DEFAULT_PREFIX

    run(_case())


def test_mongo_timeout_falls_through() -> None:
    # Node: Promise.race with a 350 ms timeout; the timeout is swallowed and
    # the local store / default wins.
    async def _case() -> None:
        async def slow_lookup(guild_id: str) -> str | None:
            await asyncio.sleep(5)
            return "!!"

        resolver = GuildPrefixResolver(mongo_lookup=slow_lookup)
        assert await resolver.get("g4") == DEFAULT_PREFIX

    run(_case())


def test_mongo_error_falls_through() -> None:
    async def _case() -> None:
        async def broken_lookup(guild_id: str) -> str | None:
            raise RuntimeError("mongo down")

        resolver = GuildPrefixResolver(
            mongo_lookup=broken_lookup, local_lookup=lambda _gid: "->"
        )
        assert await resolver.get("g5") == "->"

    run(_case())


def test_prefix_cached_across_calls() -> None:
    async def _case() -> None:
        lookups: list[str] = []

        async def mongo(guild_id: str) -> str | None:
            lookups.append(guild_id)
            return "!!"

        resolver = GuildPrefixResolver(mongo_lookup=mongo)
        assert await resolver.get("g6") == "!!"
        assert await resolver.get("g6") == "!!"
        assert lookups == ["g6"]

    run(_case())


def test_default_prefix_is_cached_too() -> None:
    # Node caches finalPrefix even when it resolves to the default.
    async def _case() -> None:
        lookups: list[str] = []

        async def mongo(guild_id: str) -> str | None:
            lookups.append(guild_id)
            return None

        resolver = GuildPrefixResolver(mongo_lookup=mongo)
        assert await resolver.get("g7") == DEFAULT_PREFIX
        assert await resolver.get("g7") == DEFAULT_PREFIX
        assert len(lookups) == 1

    run(_case())


def test_set_updates_cache_and_default_fallback() -> None:
    async def _case() -> None:
        resolver = GuildPrefixResolver()
        assert resolver.set("g8", ">>") == ">>"
        assert await resolver.get("g8") == ">>"
        # Node: `prefix || config.DEFAULT_PREFIX` — falsy input caches default.
        assert resolver.set("g9", "") == DEFAULT_PREFIX
        assert await resolver.get("g9") == DEFAULT_PREFIX

    run(_case())


def test_set_without_guild_is_noop() -> None:
    async def _case() -> None:
        resolver = GuildPrefixResolver()
        assert resolver.set(None, ">>") == DEFAULT_PREFIX

    run(_case())


def test_set_persists_to_mongo_fire_and_forget() -> None:
    async def _case() -> None:
        persisted: list[tuple[str, str]] = []

        async def persist(guild_id: str, prefix: str) -> None:
            persisted.append((guild_id, prefix))

        resolver = GuildPrefixResolver(mongo_persist=persist)
        resolver.set("g10", ">>")
        await asyncio.sleep(0)  # flush the fire-and-forget task
        assert persisted == [("g10", ">>")]

    run(_case())


def test_persist_failure_is_swallowed() -> None:
    # Node: `.catch(() => {})` — a failed write leaves the cache intact.
    async def _case() -> None:
        async def persist(guild_id: str, prefix: str) -> None:
            raise RuntimeError("write failed")

        resolver = GuildPrefixResolver(mongo_persist=persist)
        resolver.set("g11", ">>")
        await asyncio.sleep(0)
        assert await resolver.get("g11") == ">>"

    run(_case())


def test_invalidate_clears_cache() -> None:
    resolver = GuildPrefixResolver()
    resolver._cache["g1"] = "!!"
    resolver.invalidate("g1")
    assert "g1" not in resolver._cache
    resolver._cache["g2"] = "!!"
    resolver.invalidate()
    assert not resolver._cache


def test_prefix_predicate_uses_guild_id() -> None:
    async def _case() -> None:
        resolver = GuildPrefixResolver()

        async def mongo(guild_id: str) -> str | None:
            return "++" if guild_id == "424242" else None

        resolver._mongo_lookup = mongo

        class Guild:
            id = 424242

        class Message:
            guild = Guild()

        predicate = prefix_predicate(resolver)
        assert await predicate(None, Message()) == "++"

        class NoGuildMessage:
            guild = None

        assert await predicate(None, NoGuildMessage()) == DEFAULT_PREFIX

    run(_case())


@pytest.mark.parametrize("prefix", [",", "?!", "star "])
def test_multi_char_prefixes_supported(prefix: str) -> None:
    async def _case() -> None:
        async def mongo(guild_id: str) -> str | None:
            return prefix

        resolver = GuildPrefixResolver(mongo_lookup=mongo)
        assert await resolver.get("g12") == prefix

    run(_case())

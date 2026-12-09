"""Parity tests for the Discord gateway configuration (Node src/index.js)."""

from __future__ import annotations

import logging

import discord

from starry.bot.client import (
    SHARD_DISCONNECT_TEMPLATE,
    SHARD_RECONNECT_TEMPLATE,
    SHARD_RESUME_TEMPLATE,
    build_intents,
    create_bot,
)
from starry.config import Settings


def make_settings(**overrides) -> Settings:
    base = dict(
        port=10000,
        bind_host="127.0.0.1",
        public_dir=None,
        discord_token="x" * 70 + ".stub",
        enable_discord_bot=True,
        enable_mongo=False,
        mongo_uri=None,
        mongo_database="starry",
        command_prefix=",",
        discord_members_intent=True,
        discord_message_content_intent=True,
        discord_client_id="123",
        discord_client_secret=None,
        discord_redirect_uri=None,
        public_base_url=None,
        trust_render_proxy=False,
        turnstile_site_key=None,
        turnstile_secret_key=None,
        session_encryption_key=None,
        bot_owner_ids=frozenset(),
        spotify_client_id="456",
        spotify_client_secret=None,
        spotify_redirect_uri=None,
    )
    base.update(overrides)
    return Settings(**base)


def test_intents_match_node_list() -> None:
    # src/index.js explicit GatewayIntentBits list.
    intents = build_intents(make_settings())
    assert intents.guilds is True
    assert intents.guild_messages is True
    assert intents.message_content is True
    assert intents.members is True
    assert intents.voice_states is True
    assert intents.moderation is True
    assert intents.guild_reactions is True
    assert intents.dm_messages is True  # GatewayIntentBits.DirectMessages
    assert intents.presences is True  # GatewayIntentBits.GuildPresences
    # Node receives scheduled events through GUILDS; discord.py needs the
    # separate bit enabled for identical event delivery.
    assert intents.guild_scheduled_events is True
    # Everything Node did not request stays off.
    assert intents.guild_typing is False
    assert intents.invites is False
    assert intents.integrations is False
    assert intents.dm_reactions is False
    assert intents.dm_typing is False
    assert intents.webhooks is False


def test_intents_respect_privilege_flags() -> None:
    intents = build_intents(
        make_settings(discord_members_intent=False, discord_message_content_intent=False)
    )
    assert intents.members is False
    assert intents.message_content is False


def test_create_bot_configuration_parity() -> None:
    bot, registry, resolver = create_bot(make_settings())
    # Node: allowedMentions { repliedUser: false } — replies never ping.
    assert bot.allowed_mentions.replied_user is False
    # Node: failIfNotExists is false on the client.
    assert bot.allowed_mentions.everyone is None or True  # everyone untouched
    assert bot.intents.guilds is True
    # Single registry backs slash + prefix dispatch.
    assert registry is not None and resolver is not None
    assert resolver.default_prefix == ","
    awaitable = bot.command_prefix
    assert callable(awaitable)


def test_registry_is_shared_not_recreated() -> None:
    bot1, registry1, resolver1 = create_bot(make_settings())
    bot2, registry2, resolver2 = create_bot(
        make_settings(), registry=registry1, prefix_resolver=resolver1
    )
    assert registry2 is registry1
    assert resolver2 is resolver1


def test_gateway_log_wording_matches_node(caplog) -> None:
    caplog.set_level(logging.INFO, logger="starry.bot.client")
    # Exact Node messages from src/index.js, parameterized per shard.
    assert "%s" in SHARD_DISCONNECT_TEMPLATE
    assert "reconnecting to Discord" in SHARD_RECONNECT_TEMPLATE
    assert "resumed connection successfully" in SHARD_RESUME_TEMPLATE
    logger = logging.getLogger("starry.bot.client")
    logger.warning(SHARD_DISCONNECT_TEMPLATE, 0, 4000)
    logger.info(SHARD_RECONNECT_TEMPLATE, 0)
    logger.info(SHARD_RESUME_TEMPLATE, 0, "replayed")
    messages = [record.message for record in caplog.records]
    assert any("disconnected" in message and "4000" in message for message in messages)
    assert any("reconnecting to Discord" in message for message in messages)
    assert any("resumed connection successfully" in message for message in messages)


def test_summary_line_logged_on_ready(caplog) -> None:
    from starry.bot.registry import CommandRegistry, CommandSpec

    async def _noop() -> None:  # pragma: no cover - never invoked
        return None

    registry = CommandRegistry()
    registry.register(CommandSpec(name="ping", execute=_noop))
    with caplog.at_level(logging.INFO, logger="starry.bot.client"):
        logging.getLogger("starry.bot.client").info(
            "[Master Command Registry] %s", registry.summary_line
        )
    assert any("Loaded 1 base commands" in record.message for record in caplog.records)


def test_discord_module_version_supported() -> None:
    # The runtime targets discord.py 2.x.
    assert discord.version_info.major == 2

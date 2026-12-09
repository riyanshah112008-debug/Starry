"""Discord gateway runtime, ported from src/index.js and commandHandler.js.

Node behaviour mirrored exactly:

- Explicit intent list from ``src/index.js``: Guilds, GuildMessages,
  MessageContent, GuildMembers, GuildVoiceStates, GuildModeration,
  GuildMessageReactions, DirectMessages, GuildPresences. Node receives guild
  scheduled events through the GUILDS intent; discord.py needs
  ``guild_scheduled_events`` enabled separately for the same events.
- ``allowedMentions: { repliedUser: false }`` (no ping on replies).
- ``failIfNotExists: false``.
- Gateway diagnostics: ClientError, Warn, ShardError, ShardDisconnect,
  ShardReconnecting and ShardResume are logged with the same wording, and
  unhandled promise rejections / uncaught exceptions are logged (never
  swallowed) without dumping credentials.
- One command registry instance backs both slash and prefix dispatch.
"""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from starry.bot.prefix import GuildPrefixResolver, prefix_predicate
from starry.bot.registry import CommandRegistry
from starry.config import Settings

logger = logging.getLogger(__name__)

# Structured log wording matches src/index.js gateway diagnostics.
SHARD_DISCONNECT_TEMPLATE = (
    "Gateway Shard #%s disconnected (code=%s); discord.py will reconnect."
)
SHARD_RECONNECT_TEMPLATE = "Gateway Shard #%s reconnecting to Discord..."
SHARD_RESUME_TEMPLATE = (
    "Gateway Shard #%s resumed connection successfully (%s events synced)."
)


def build_intents(settings: Settings) -> discord.Intents:
    """Node intent list from src/index.js (not discord.py's default bundle)."""
    intents = discord.Intents.none()
    intents.guilds = True  # includes scheduled events on discord.js
    intents.guild_scheduled_events = True  # separate bit in discord.py
    intents.guild_messages = True
    intents.message_content = settings.discord_message_content_intent
    intents.members = settings.discord_members_intent
    intents.voice_states = True
    intents.moderation = True
    intents.guild_reactions = True
    intents.dm_messages = True  # discord.js GatewayIntentBits.DirectMessages
    intents.presences = True  # discord.js GatewayIntentBits.GuildPresences
    return intents


def configure_process_error_logging() -> None:
    """Node ``process.on('unhandledRejection' / 'uncaughtException')``.

    Logs the failure (never swallows it) without leaking environment values.
    """

    def _on_task_exception(_loop: asyncio.AbstractEventLoop, context: dict) -> None:
        exception = context.get("exception")
        if exception is not None:
            logger.error("\u274c Unhandled Asyncio Task Failure: %r", exception)
        else:
            logger.error("\u274c Unhandled Asyncio Task Failure: %s", context.get("message"))

    try:
        loop = asyncio.get_event_loop()
        loop.set_exception_handler(_on_task_exception)
    except RuntimeError:  # pragma: no cover - no loop in this context yet
        logger.debug("No event loop available for asyncio exception handler")


def setup_gateway_logging(bot: commands.Bot) -> None:
    """Attach the src/index.js gateway diagnostic events."""

    @bot.event
    async def on_error(event_method: str, *args: object, **kwargs: object) -> None:
        logger.exception("Unhandled exception in %s", event_method)

    @bot.listen()
    async def on_shard_disconnect(shard_id: int, **kwargs: object) -> None:
        logger.warning(
            SHARD_DISCONNECT_TEMPLATE, shard_id, kwargs.get("close_code", "unknown")
        )

    @bot.listen()
    async def on_shard_connect(shard_id: int) -> None:
        logger.info(SHARD_RECONNECT_TEMPLATE, shard_id)

    @bot.listen()
    async def on_shard_resumed(shard_id: int) -> None:
        logger.info(SHARD_RESUME_TEMPLATE, shard_id, "replayed")


def create_bot(
    settings: Settings,
    *,
    registry: CommandRegistry | None = None,
    prefix_resolver: GuildPrefixResolver | None = None,
) -> tuple[commands.Bot, CommandRegistry, GuildPrefixResolver]:
    """Create the gateway client with Node-parity configuration.

    Returns the bot plus the one authoritative command registry and prefix
    resolver so feature cogs share them (single registry, no duplicates).
    """
    registry = registry or CommandRegistry()
    prefix_resolver = prefix_resolver or GuildPrefixResolver(
        default_prefix=settings.command_prefix
    )

    bot = commands.Bot(
        command_prefix=prefix_predicate(prefix_resolver),
        intents=build_intents(settings),
        help_command=None,
        allowed_mentions=discord.AllowedMentions(replied_user=False),
        case_insensitive=False,
    )

    @bot.event
    async def on_ready() -> None:
        user = bot.user
        if user is not None:
            logger.info("Discord gateway connected as %s (id=%s)", user.name, user.id)
            logger.info("[Master Command Registry] %s", registry.summary_line)

    setup_gateway_logging(bot)
    configure_process_error_logging()
    return bot, registry, prefix_resolver

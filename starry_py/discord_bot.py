"""Minimal Discord gateway host used while feature modules are migrated."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from starry_py.config import Settings

logger = logging.getLogger(__name__)


def create_bot(settings: Settings) -> commands.Bot:
    """Create a least-privilege bot shell; feature extensions are added per migration slice."""
    intents = discord.Intents.default()
    intents.guilds = True
    intents.guild_scheduled_events = True
    intents.members = settings.discord_members_intent
    intents.message_content = settings.discord_message_content_intent

    bot = commands.Bot(
        command_prefix=settings.command_prefix,
        intents=intents,
        help_command=None,
    )

    @bot.event
    async def on_ready() -> None:
        user = bot.user
        if user is not None:
            logger.info("Discord gateway connected as %s (id=%s)", user.name, user.id)

    return bot

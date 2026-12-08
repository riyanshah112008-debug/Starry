"""Authenticated guild dashboard API routes."""

from __future__ import annotations

from collections.abc import Mapping
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from typing import Any

import discord
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.domain.server_settings import serialize_server_settings
from starry_py.security.discord_oauth import get_manageable_guilds
from starry_py.services.audit_trail import AuditTrailService
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _auth_ready,
    _bearer_token,
    _no_store,
    _request_ip,
)

logger = logging.getLogger(__name__)

HEX_COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)


def create_dashboard_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    welcome_limiter = FixedWindowRateLimiter(30, 60)
    event_limiter = FixedWindowRateLimiter(30, 60)
    embed_limiter = FixedWindowRateLimiter(20, 60)
    moderation_limiter = FixedWindowRateLimiter(20, 60)
    default_welcome_settings = {
        "channelId": "",
        "title": "✨ WELCOME TO {server} ✨",
        "description": (
            "💖 Hello {user}! We are so overjoyed to have you join our family! 🌟"
        ),
        "color": "#FF73FA",
        "image": "https://cdn.otakugifs.xyz/gifs/wave/61621fefb2bce465.gif",
        "thumbnail": "avatar",
        "footer": "✨ Enjoy your stellar journey in {server}! ✨",
        "pingContent": "💫 Welcome {user}! Grab a seat and enjoy your stay! 🥂",
    }

    def _guild_id_is_valid(value: str) -> bool:
        return (
            17 <= len(value) <= 20
            and value.isascii()
            and value.isdigit()
        )

    async def _authorized_guild(request: Request, guild_id: str) -> tuple[Any, Any, Any]:
        if not _auth_ready(request):
            return None, None, JSONResponse(
                {"success": False, "error": "Session service temporarily unavailable."},
                status_code=503,
            )
        token = _bearer_token(request)
        if not token:
            return None, None, JSONResponse(
                {"success": False, "error": "Discord login required."},
                status_code=401,
            )
        session = await request.app.state.session_service.get_session(token)
        if session is None:
            return None, None, JSONResponse(
                {"success": False, "error": "Discord login required."},
                status_code=401,
            )
        manageable = get_manageable_guilds(session.guilds)
        if not any(guild["id"] == guild_id for guild in manageable):
            return None, None, JSONResponse(
                {"success": False, "error": "You need server owner or administrator permissions."},
                status_code=403,
            )
        bot = getattr(request.app.state, "bot", None)
        if bot is None or getattr(bot, "user", None) is None:
            return None, None, JSONResponse(
                {"success": False, "error": "Starry's Discord gateway is not ready."},
                status_code=503,
            )
        try:
            guild = bot.get_guild(int(guild_id))
        except (TypeError, ValueError, AttributeError):
            guild = None
        if guild is None:
            return None, None, JSONResponse(
                {"success": False, "error": "Starry is not available in this server."},
                status_code=404,
            )
        return session, guild, None

    def _welcome_payload(document: Any) -> dict[str, Any]:
        payload = dict(default_welcome_settings)
        if isinstance(document, dict):
            for key in default_welcome_settings:
                value = document.get(key)
                if isinstance(value, str):
                    payload[key] = value
        return payload

    @router.get("/api/guild/{guild_id}")
    async def get_guild_dashboard(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            _, guild, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Dashboard guild authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        try:
            document = await request.app.state.mongo.server_settings.find_one(
                {"guildId": guild_id}
            )
            settings_payload = serialize_server_settings(guild_id, document)
            effective_premium = dict(settings_payload.get("premium") or {})
            try:
                premium_record = await request.app.state.mongo.premium_guilds.find_one(
                    {
                        "targetId": guild_id,
                        "isPremium": True,
                        "$or": [
                            {"expiresAt": None},
                            {"expiresAt": {"$gt": datetime.now(UTC)}},
                        ],
                    }
                )
                if isinstance(premium_record, dict):
                    expires_at = premium_record.get("expiresAt")
                    effective_premium.update(
                        {
                            "isPremium": True,
                            "tier": premium_record.get("tier")
                            or (
                                "lifetime"
                                if expires_at is None
                                else effective_premium.get("tier", "premium")
                            ),
                            "expiresAt": (
                                expires_at.isoformat()
                                if isinstance(expires_at, datetime)
                                else None
                            ),
                        }
                    )
            except Exception as exc:
                logger.warning(
                    "Effective guild premium lookup failed (%s)",
                    type(exc).__name__,
                )

            channels = []
            for channel in getattr(guild, "channels", []):
                channel_type = getattr(channel, "type", None)
                channels.append(
                    {
                        "id": str(channel.id),
                        "name": str(getattr(channel, "name", "")),
                        "type": getattr(channel_type, "value", channel_type),
                        "isText": isinstance(channel, (discord.TextChannel, discord.Thread)),
                        "isVoice": isinstance(
                            channel, (discord.VoiceChannel, discord.StageChannel)
                        ),
                        "isCategory": isinstance(channel, discord.CategoryChannel),
                    }
                )

            roles = [
                {
                    "id": str(role.id),
                    "name": str(role.name),
                    "color": f"#{role.color.value:06X}",
                    "position": int(role.position),
                    "managed": bool(role.managed),
                }
                for role in getattr(guild, "roles", [])
            ]

            guild_icon = getattr(guild, "icon", None)
            icon_url = (
                str(guild_icon.url)
                if guild_icon is not None
                else "https://cdn.discordapp.com/embed/avatars/0.png"
            )
            guild_payload = {
                "id": guild_id,
                "name": str(guild.name),
                "icon": icon_url,
                "memberCount": getattr(guild, "member_count", 0) or 0,
                "ownerId": str(guild.owner_id) if getattr(guild, "owner_id", None) else None,
            }
        except Exception as exc:
            logger.error("Dashboard guild settings read failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load this server's dashboard data."},
                    status_code=500,
                ),
                private=True,
            )

        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "guild": guild_payload,
                    "settings": settings_payload,
                    "effectivePremium": effective_premium,
                    "channels": channels,
                    "roles": roles,
                    "publicUrl": settings.public_base_url or "",
                    "player": None,
                }
            ),
            private=True,
        )

    @router.get("/api/guild/{guild_id}/commands")
    async def get_command_catalog(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        _, _, error = await _authorized_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        bot = request.app.state.bot
        catalog: dict[str, dict[str, Any]] = {}
        try:
            for command in bot.tree.get_commands():
                name = str(getattr(command, "qualified_name", None) or command.name)
                description = str(
                    getattr(command, "description", None)
                    or "Starry Discord command"
                )[:240]
                category = str(
                    getattr(command, "category", None) or "General"
                )[:48]
                item = {
                    "name": name[:100],
                    "description": description,
                    "category": category,
                    "usage": f"/{name}"[:180],
                    "aliases": [],
                }
                catalog[name] = item

            prefix_commands = getattr(bot, "prefix_commands", {})
            values = (
                prefix_commands.values()
                if isinstance(prefix_commands, Mapping)
                else ()
            )
            for command in values:
                raw_name = (
                    getattr(command, "name", None)
                    or getattr(command, "command_name", None)
                )
                if not isinstance(raw_name, str) or not raw_name.strip():
                    continue
                name = raw_name.strip()
                description = str(
                    getattr(command, "description", None)
                    or "Starry Discord command"
                )[:240]
                category = str(getattr(command, "category", None) or "General")[:48]
                raw_aliases = getattr(command, "aliases", [])
                aliases = (
                    [str(alias)[:48] for alias in raw_aliases[:12]]
                    if isinstance(raw_aliases, (list, tuple))
                    else []
                )
                catalog.setdefault(
                    name,
                    {
                        "name": name[:100],
                        "description": description,
                        "category": category,
                        "usage": str(getattr(command, "usage", None) or f",{name}")[:180],
                        "aliases": aliases,
                    },
                )
            commands = sorted(
                catalog.values(),
                key=lambda item: (
                    item["category"].casefold(),
                    item["name"].casefold(),
                ),
            )
        except Exception as exc:
            logger.error("Dashboard command catalogue failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load Starry command catalogue."},
                    status_code=500,
                ),
                private=True,
            )

        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "count": len(commands),
                    "commands": commands,
                }
            ),
            private=True,
        )

    @router.get("/api/guild/{guild_id}/audit")
    async def get_guild_audit_trail(
        guild_id: str,
        request: Request,
        limit: int = Query(default=50),
        action: str | None = Query(default=None, max_length=120),
        actor_id: str | None = Query(default=None, alias="actorId", max_length=120),
    ) -> JSONResponse:
        if (
            len(guild_id) < 17
            or len(guild_id) > 20
            or not guild_id.isascii()
            or not guild_id.isdigit()
        ):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )

        token = _bearer_token(request)
        if not token:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )

        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Dashboard audit session lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )

        if session is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )

        manageable = get_manageable_guilds(session.guilds)
        if not any(guild["id"] == guild_id for guild in manageable):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "You need server owner or administrator permissions.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        try:
            entries = await AuditTrailService(
                request.app.state.mongo.audit_events
            ).get_audit_trail(
                guild_id,
                limit=limit,
                action=action,
                actor_id=actor_id,
            )
        except Exception as exc:
            logger.error("Dashboard audit trail query failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load the audit trail."},
                    status_code=500,
                ),
                private=True,
            )

        return _no_store(JSONResponse({"success": True, "entries": entries}), private=True)


    @router.get("/api/guild/{guild_id}/welcome")
    async def get_welcome_settings(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            _, _, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Dashboard welcome authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        try:
            document = await request.app.state.mongo.welcome_settings.find_one(
                {"guildId": guild_id}
            )
            payload = _welcome_payload(document)
        except Exception as exc:
            logger.error("Dashboard welcome settings read failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load welcome settings."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "configured": bool(document),
                    "settings": payload,
                }
            ),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/welcome")
    async def update_welcome_settings(guild_id: str, request: Request) -> JSONResponse:
        if not welcome_limiter.allow(f"welcome:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            session, guild, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Dashboard welcome authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > 16_384:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Welcome settings payload is too large."},
                            status_code=413,
                        ),
                        private=True,
                    )
            except ValueError:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Invalid request length."},
                        status_code=400,
                    ),
                    private=True,
                )
        raw_body = await request.body()
        if len(raw_body) > 16_384:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Welcome settings payload is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Welcome settings payload must be an object."},
                    status_code=400,
                ),
                private=True,
            )

        channel_id = body.get("channelId")
        if not isinstance(channel_id, str) or not _guild_id_is_valid(channel_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Choose a valid text channel from this server."},
                    status_code=400,
                ),
                private=True,
            )
        channel = guild.get_channel(int(channel_id))
        text_channel_types = {
            discord.ChannelType.text,
            getattr(discord.ChannelType, "news", discord.ChannelType.text),
        }
        if (
            channel is None
            or getattr(channel, "type", None) not in text_channel_types
            or getattr(getattr(channel, "guild", None), "id", None) != guild.id
            or not callable(getattr(channel, "send", None))
        ):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Choose a valid text channel from this server."},
                    status_code=400,
                ),
                private=True,
            )
        bot_member = getattr(guild, "me", None)
        permissions = channel.permissions_for(bot_member) if bot_member else None
        if not permissions or not permissions.send_messages or not permissions.embed_links:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry needs Send Messages and Embed Links in that channel.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        updates: dict[str, str] = {"channelId": channel_id}
        text_limits = {
            "title": 256,
            "description": 4000,
            "footer": 2048,
            "pingContent": 2000,
        }
        for key, maximum in text_limits.items():
            if key not in body:
                continue
            value = body[key]
            if not isinstance(value, str) or len(value) > maximum:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                                f"{key} must be text with at most {maximum} characters."
                            ),
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            updates[key] = value.strip()

        if "color" in body:
            value = body["color"]
            valid_color = isinstance(value, str) and re.fullmatch(
                r"#(?:[0-9a-f]{3}|[0-9a-f]{6})",
                value.strip(),
                re.IGNORECASE,
            )
            if not valid_color:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Color must be a valid hex value."},
                        status_code=400,
                    ),
                    private=True,
                )
            updates["color"] = value.strip()

        for key in ("image", "thumbnail"):
            if key not in body:
                continue
            value = body[key]
            if not isinstance(value, str) or len(value) > 1000:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": f"{key} must be a valid HTTP or HTTPS URL."},
                        status_code=400,
                    ),
                    private=True,
                )
            value = value.strip()
            if key == "thumbnail" and value.lower() == "avatar":
                updates[key] = "avatar"
                continue
            if value:
                try:
                    parsed = urlsplit(value)
                    if (
                        parsed.scheme not in {"http", "https"}
                        or not parsed.hostname
                        or parsed.username
                        or parsed.password
                    ):
                        raise ValueError("invalid URL")
                except ValueError:
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": f"{key} must be a valid HTTP or HTTPS URL.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
            elif key == "thumbnail":
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                                "Thumbnail must be avatar or a valid HTTP or HTTPS URL."
                            ),
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            updates[key] = value

        now = datetime.now(UTC)
        updates["updatedAt"] = now
        try:
            await request.app.state.mongo.welcome_settings.update_one(
                {"guildId": guild_id},
                {
                    "$set": updates,
                    "$setOnInsert": {"guildId": guild_id, "createdAt": now},
                },
                upsert=True,
            )
            saved = await request.app.state.mongo.welcome_settings.find_one(
                {"guildId": guild_id}
            )
            if not isinstance(saved, dict):
                raise RuntimeError("Welcome settings were not persisted.")
        except Exception as exc:
            logger.error("Dashboard welcome settings write failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not save welcome settings."},
                    status_code=500,
                ),
                private=True,
            )

        try:
            await AuditTrailService(
                request.app.state.mongo.audit_events
            ).record_audit_event(
                {
                    "guildId": guild_id,
                    "actor": session.user,
                    "action": "welcome.update",
                    "targetType": "channel",
                    "targetId": channel_id,
                    "summary": "Updated welcome settings",
                    "changes": updates,
                    "ip": _request_ip(request, settings),
                }
            )
        except Exception as exc:
            logger.warning("Welcome audit event was skipped (%s)", type(exc).__name__)

        payload = _welcome_payload(saved)
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "settings": payload,
                    "message": (
                        "Welcome settings saved. New members will receive the "
                        "configured welcome card."
                    ),
                }
            ),
            private=True,
        )

    @router.get("/api/guild/{guild_id}/events")
    async def get_scheduled_events(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            _, guild, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Scheduled event authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        bot_member = getattr(guild, "me", None)
        permissions = getattr(bot_member, "guild_permissions", None)
        if not permissions or not getattr(permissions, "manage_events", False):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry needs the Manage Events permission in this server.",
                    },
                    status_code=403,
                ),
                private=True,
            )
        try:
            events = await guild.fetch_scheduled_events(with_counts=True)
            events.sort(
                key=lambda event: event.start_time or datetime.max.replace(tzinfo=UTC)
            )
            serialized = [
                {
                    "id": str(event.id),
                    "name": event.name,
                    "description": event.description or "",
                    "start": event.start_time.isoformat() if event.start_time else None,
                    "end": event.end_time.isoformat() if event.end_time else None,
                    "status": getattr(event.status, "value", event.status),
                    "entityType": getattr(event.entity_type, "value", event.entity_type),
                    "location": getattr(event, "location", None),
                    "channelId": (
                        str(event.channel_id)
                        if getattr(event, "channel_id", None)
                        else None
                    ),
                    "userCount": getattr(event, "user_count", None),
                    "url": getattr(event, "url", None),
                }
                for event in events
            ]
        except Exception as exc:
            logger.error("Dashboard scheduled event fetch failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load Discord scheduled events."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse({"success": True, "events": serialized}),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/events")
    async def create_scheduled_event(guild_id: str, request: Request) -> JSONResponse:
        if not event_limiter.allow(f"events:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            session, guild, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Scheduled event authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        bot_member = getattr(guild, "me", None)
        permissions = getattr(bot_member, "guild_permissions", None)
        if not permissions or not getattr(permissions, "manage_events", False):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry needs the Manage Events permission in this server.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > 16_384:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Scheduled event payload is too large."},
                            status_code=413,
                        ),
                        private=True,
                    )
            except ValueError:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Invalid request length."},
                        status_code=400,
                    ),
                    private=True,
                )
        raw_body = await request.body()
        if len(raw_body) > 16_384:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Scheduled event payload is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            body = json.loads(raw_body) if raw_body else None
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Scheduled event payload must be an object."},
                    status_code=400,
                ),
                private=True,
            )

        name = body.get("name")
        description = body.get("description", "")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Event name is required and must be 100 characters or fewer.",
                    },
                    status_code=400,
                ),
                private=True,
            )
        if not isinstance(description, str) or len(description) > 1000:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Description must be 1,000 characters or fewer.",
                    },
                    status_code=400,
                ),
                private=True,
            )

        try:
            start_raw = body.get("start")
            end_raw = body.get("end")
            if not isinstance(start_raw, str) or not isinstance(end_raw, str):
                raise ValueError("Event start and end times are required.")
            start = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
            end = datetime.fromisoformat(end_raw.replace("Z", "+00:00"))
            if start.tzinfo is None or end.tzinfo is None:
                raise ValueError("Event start and end times must include a timezone.")
            start = start.astimezone(UTC)
            end = end.astimezone(UTC)
        except (ValueError, OverflowError):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Choose valid start and end times with a timezone.",
                    },
                    status_code=400,
                ),
                private=True,
            )

        now = datetime.now(UTC)
        if start <= now or end <= start:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Choose a future start time and an end time after the start.",
                    },
                    status_code=400,
                ),
                private=True,
            )
        if start > now + timedelta(days=365):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            "Discord scheduled events can only be created up to "
                            "one year ahead."
                        ),
                    },
                    status_code=400,
                ),
                private=True,
            )

        event_type = body.get("type", "external")
        if event_type not in {"voice", "external"}:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Choose voice or external for the event type."},
                    status_code=400,
                ),
                private=True,
            )

        create_options: dict[str, Any] = {
            "name": name.strip(),
            "description": description.strip() or None,
            "start_time": start,
            "end_time": end,
            "privacy_level": discord.PrivacyLevel.guild_only,
            "reason": "Created from the Starry dashboard",
        }
        if event_type == "voice":
            channel_id = body.get("channelId")
            if not isinstance(channel_id, str) or not _guild_id_is_valid(channel_id):
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": "Choose a valid voice channel from this server.",
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            channel = guild.get_channel(int(channel_id))
            if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": "Choose a valid voice channel from this server.",
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            create_options["channel"] = channel
        else:
            location = body.get("location")
            if not isinstance(location, str) or not 2 <= len(location.strip()) <= 100:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                                "External event location must be between 2 and 100 characters."
                            ),
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            create_options["entity_type"] = discord.EntityType.external
            create_options["location"] = location.strip()

        try:
            event = await guild.create_scheduled_event(**create_options)
        except Exception as exc:
            logger.error("Dashboard scheduled event create failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            "Discord could not create this event. Check Starry's "
                            "permissions and the event details."
                        ),
                    },
                    status_code=502,
                ),
                private=True,
            )

        await AuditTrailService(
            request.app.state.mongo.audit_events
        ).record_audit_event(
            {
                "guildId": guild_id,
                "actor": session.user,
                "action": "events.create",
                "targetType": "event",
                "targetId": str(event.id),
                "summary": f"Created scheduled event {name.strip()}",
                "changes": {
                    "name": name.strip(),
                    "type": event_type,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                },
                "ip": _request_ip(request, settings),
            }
        )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "message": "Discord scheduled event created.",
                    "event": {
                        "id": str(event.id),
                        "name": event.name,
                        "start": event.start_time.isoformat() if event.start_time else None,
                        "end": event.end_time.isoformat() if event.end_time else None,
                        "status": getattr(event.status, "value", event.status),
                        "entityType": getattr(event.entity_type, "value", event.entity_type),
                        "location": getattr(event, "location", None),
                        "channelId": (
                            str(event.channel_id)
                            if getattr(event, "channel_id", None)
                            else None
                        ),
                        "url": getattr(event, "url", None),
                    },
                },
                status_code=201,
            ),
            private=True,
        )

    @router.delete("/api/guild/{guild_id}/events/{event_id}")
    async def delete_scheduled_event(
        guild_id: str,
        event_id: str,
        request: Request,
    ) -> JSONResponse:
        if not event_limiter.allow(f"events:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )
        if not _guild_id_is_valid(guild_id) or not _guild_id_is_valid(event_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server or event ID."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            session, guild, error = await _authorized_guild(request, guild_id)
        except Exception as exc:
            logger.error("Scheduled event authorization failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if error is not None:
            return _no_store(error, private=True)

        bot_member = getattr(guild, "me", None)
        permissions = getattr(bot_member, "guild_permissions", None)
        if not permissions or not getattr(permissions, "manage_events", False):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry needs the Manage Events permission in this server.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        try:
            event = await guild.fetch_scheduled_event(int(event_id))
        except discord.NotFound:
            event = None
        except Exception as exc:
            logger.error("Dashboard scheduled event fetch failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load this scheduled event."},
                    status_code=502,
                ),
                private=True,
            )
        if event is None or int(getattr(event.guild, "id", 0)) != guild.id:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Scheduled event not found in this server."},
                    status_code=404,
                ),
                private=True,
            )

        try:
            await event.delete(reason="Cancelled from the Starry dashboard")
        except Exception as exc:
            logger.error("Dashboard scheduled event delete failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not cancel this scheduled event."},
                    status_code=502,
                ),
                private=True,
            )

        await AuditTrailService(
            request.app.state.mongo.audit_events
        ).record_audit_event(
            {
                "guildId": guild_id,
                "actor": session.user,
                "action": "events.delete",
                "targetType": "event",
                "targetId": event_id,
                "summary": f"Cancelled scheduled event {event.name}",
                "ip": _request_ip(request, settings),
            }
        )
        return _no_store(
            JSONResponse(
                {"success": True, "message": "Scheduled event cancelled."}
            ),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/embed/send")
    async def send_dashboard_embed(guild_id: str, request: Request) -> JSONResponse:
        if not embed_limiter.allow(f"embed:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        session, guild, error = await _authorized_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > 16_384:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Embed payload is too large."},
                            status_code=413,
                        ),
                        private=True,
                    )
            except ValueError:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Invalid request length."},
                        status_code=400,
                    ),
                    private=True,
                )
        raw_body = await request.body()
        if len(raw_body) > 16_384:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Embed payload is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            body = json.loads(raw_body) if raw_body else None
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Embed payload must be a JSON object."},
                    status_code=400,
                ),
                private=True,
            )

        allowed_keys = {
            "channelId",
            "title",
            "description",
            "color",
            "author",
            "authorIcon",
            "thumbnail",
            "image",
            "footer",
            "footerIcon",
        }
        unknown = set(body) - allowed_keys
        if unknown:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Embed payload contains unsupported fields."},
                    status_code=400,
                ),
                private=True,
            )

        channel_id = body.get("channelId")
        if not isinstance(channel_id, str) or not _guild_id_is_valid(channel_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid text channel selected."},
                    status_code=400,
                ),
                private=True,
            )
        channel = guild.get_channel(int(channel_id))
        if (
            not isinstance(channel, (discord.TextChannel, discord.Thread))
            or int(getattr(getattr(channel, "guild", None), "id", 0)) != guild.id
        ):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid text channel selected."},
                    status_code=400,
                ),
                private=True,
            )
        bot_member = getattr(guild, "me", None)
        permissions = channel.permissions_for(bot_member) if bot_member else None
        if (
            permissions is None
            or not getattr(permissions, "send_messages", False)
            or not getattr(permissions, "embed_links", False)
        ):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry needs Send Messages and Embed Links in that channel.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        def clean_text(key: str, maximum: int) -> str:
            value = body.get(key)
            if value is None or value == "":
                return ""
            if not isinstance(value, str) or len(value) > maximum:
                raise ValueError(f"{key} is too long or invalid.")
            return value.strip()

        def clean_url(key: str) -> str:
            raw = clean_text(key, 500)
            if not raw:
                return ""
            try:
                parsed = urlsplit(raw)
                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                ):
                    raise ValueError("invalid URL")
            except ValueError:
                raise ValueError(f"{key} must be an HTTP or HTTPS URL.") from None
            return raw

        try:
            title = clean_text("title", 256)
            description = clean_text("description", 4096)
            author = clean_text("author", 256)
            footer = clean_text("footer", 2048)
            author_icon = clean_url("authorIcon")
            footer_icon = clean_url("footerIcon")
            thumbnail = clean_url("thumbnail")
            image = clean_url("image")
        except ValueError as exc:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": str(exc)},
                    status_code=400,
                ),
                private=True,
            )

        theme: dict[str, Any] = {}
        try:
            stored_settings = await request.app.state.mongo.server_settings.find_one(
                {"guildId": guild_id}
            )
            server_payload = serialize_server_settings(guild_id, stored_settings)
            theme = server_payload.get("embedTheme") or {}
        except Exception as exc:
            logger.warning("Embed theme lookup failed (%s)", type(exc).__name__)

        selected_color = body.get("color")
        if selected_color is None or selected_color == "":
            selected_color = theme.get("color") or "#5865F2"
        if (
            not isinstance(selected_color, str)
            or not HEX_COLOR.fullmatch(selected_color.strip())
        ):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Embed accent color must be a valid hex color."},
                    status_code=400,
                ),
                private=True,
            )

        color_hex = selected_color.strip().lstrip("#")
        if len(color_hex) == 3:
            color_hex = "".join(character * 2 for character in color_hex)
        total_text = (
            len(title)
            + len(description)
            + len(author or theme.get("authorName", ""))
            + len(footer or theme.get("footer", ""))
        )
        if total_text > 6000:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Combined embed text cannot exceed 6,000 characters.",
                    },
                    status_code=400,
                ),
                private=True,
            )

        author_name = author or theme.get("authorName") or ""
        author_image = author_icon or theme.get("authorIcon") or ""
        footer_text = footer or theme.get("footer") or ""
        footer_image = footer_icon or theme.get("footerIcon") or ""
        embed = discord.Embed(
            colour=discord.Colour(int(color_hex, 16)),
            timestamp=datetime.now(UTC),
        )
        if title:
            embed.title = title
        if description:
            embed.description = description
        if author_name:
            if author_image:
                embed.set_author(name=author_name, icon_url=author_image)
            else:
                embed.set_author(name=author_name)
        if thumbnail:
            embed.set_thumbnail(url=thumbnail)
        if image:
            embed.set_image(url=image)
        if footer_text:
            if footer_image:
                embed.set_footer(text=footer_text, icon_url=footer_image)
            else:
                embed.set_footer(text=footer_text)

        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception as exc:
            logger.error("Dashboard embed delivery failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not send the embed to that channel."},
                    status_code=502,
                ),
                private=True,
            )

        await AuditTrailService(
            request.app.state.mongo.audit_events
        ).record_audit_event(
            {
                "guildId": guild_id,
                "actor": session.user,
                "action": "embed.send",
                "targetType": "channel",
                "targetId": channel_id,
                "summary": f"Dispatched embed to #{channel.name}",
                "changes": {
                    "title": title,
                    "description": description,
                    "color": f"#{color_hex}",
                },
                "ip": _request_ip(request, settings),
            }
        )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "message": f"Embed successfully dispatched to #{channel.name}!",
                }
            ),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/mod/action")
    async def execute_moderation_action(guild_id: str, request: Request) -> JSONResponse:
        if not moderation_limiter.allow(f"moderation:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        session, guild, error = await _authorized_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        raw_body = await request.body()
        if len(raw_body) > 8192:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Moderation request is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            body = json.loads(raw_body) if raw_body else None
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Moderation request must be a JSON object."},
                    status_code=400,
                ),
                private=True,
            )
        allowed_fields = {
            "action",
            "targetId",
            "reason",
            "durationMinutes",
            "roleId",
            "nickname",
        }
        if set(body) - allowed_fields:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Moderation request contains unsupported fields."},
                    status_code=400,
                ),
                private=True,
            )

        action = body.get("action")
        target_id = body.get("targetId")
        if action not in {
            "kick",
            "ban",
            "unban",
            "timeout",
            "role_add",
            "role_remove",
            "nickname",
        }:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Unknown moderation action."},
                    status_code=400,
                ),
                private=True,
            )
        if not isinstance(target_id, str) or not _guild_id_is_valid(target_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "A valid target member ID is required."},
                    status_code=400,
                ),
                private=True,
            )
        if getattr(guild, "owner_id", None) == int(target_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "The server owner cannot be moderated."},
                    status_code=403,
                ),
                private=True,
            )

        reason = body.get("reason", "")
        if reason is None:
            reason = ""
        if not isinstance(reason, str) or len(reason) > 512:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Reason must be text with at most 512 characters."},
                    status_code=400,
                ),
                private=True,
            )
        reason = reason.strip() or f"{action.replace('_', ' ').title()} via Starry dashboard"

        bot_member = getattr(guild, "me", None)
        bot_permissions = getattr(bot_member, "guild_permissions", None)
        required_permissions = {
            "kick": "kick_members",
            "ban": "ban_members",
            "unban": "ban_members",
            "timeout": "moderate_members",
            "role_add": "manage_roles",
            "role_remove": "manage_roles",
            "nickname": "manage_nicknames",
        }
        required_permission = required_permissions[action]
        if bot_permissions is None or not getattr(
            bot_permissions,
            required_permission,
            False,
        ):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            f"Starry needs the "
                            f"{required_permission.replace('_', ' ').title()} "
                            "permission in this server."
                        ),
                    },
                    status_code=403,
                ),
                private=True,
            )

        member = None
        if action != "unban":
            try:
                member = await guild.fetch_member(int(target_id))
            except discord.NotFound:
                member = None
            except Exception as exc:
                logger.error("Moderation member lookup failed (%s)", type(exc).__name__)
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Could not load that server member."},
                        status_code=502,
                    ),
                    private=True,
                )
            if member is None:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Member not found in server."},
                        status_code=404,
                    ),
                    private=True,
                )
            if member.id == getattr(bot_member, "id", None):
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Starry cannot moderate itself."},
                        status_code=400,
                    ),
                    private=True,
                )
            if member.top_role >= bot_member.top_role:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                                "That member's highest role is equal to or above "
                                "Starry's highest role."
                            ),
                        },
                        status_code=403,
                    ),
                    private=True,
                )

        try:
            if action == "kick":
                await member.kick(reason=reason)
                message = f"👢 Successfully kicked {member.display_name}"
                action_name = "mod.kick"
                summary = f"Kicked member {target_id}"
                changes = {"reason": reason}
            elif action == "ban":
                await guild.ban(
                    discord.Object(id=int(target_id)),
                    reason=reason,
                    delete_message_seconds=0,
                )
                message = f"🔨 Successfully banned user ID: {target_id}"
                action_name = "mod.ban"
                summary = f"Banned user {target_id}"
                changes = {"reason": reason}
            elif action == "unban":
                await guild.unban(discord.Object(id=int(target_id)), reason=reason)
                message = f"🔓 Successfully unbanned user ID: {target_id}"
                action_name = "mod.unban"
                summary = f"Unbanned user {target_id}"
                changes = {"reason": reason}
            elif action == "timeout":
                duration = body.get("durationMinutes", 60)
                if (
                    isinstance(duration, bool)
                    or not isinstance(duration, int)
                    or not 1 <= duration <= 40_320
                ):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": (
                                    "Timeout duration must be a whole number from "
                                    "1 to 40,320 minutes."
                                ),
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                until = datetime.now(UTC) + timedelta(minutes=duration)
                await member.edit(timed_out_until=until, reason=reason)
                message = f"⏳ Successfully timed out {member.display_name} for {duration}m"
                action_name = "mod.timeout"
                summary = f"Timed out member {target_id} for {duration} minutes"
                changes = {"reason": reason, "durationMinutes": duration}
            elif action in {"role_add", "role_remove"}:
                role_id = body.get("roleId")
                if not isinstance(role_id, str) or not _guild_id_is_valid(role_id):
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "A valid role ID is required."},
                            status_code=400,
                        ),
                        private=True,
                    )
                role = guild.get_role(int(role_id))
                if (
                    role is None
                    or role.managed
                    or role.id == guild.id
                    or role.position >= bot_member.top_role.position
                ):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": (
                                    "Choose a normal role below Starry's highest role "
                                    "in this server."
                                ),
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                if action == "role_add":
                    await member.add_roles(role, reason=reason, atomic=True)
                    message = f"✅ Role added to {member.display_name}"
                    action_name = "mod.role_add"
                    summary = f"Added role {role.name} to {target_id}"
                else:
                    await member.remove_roles(role, reason=reason, atomic=True)
                    message = f"➖ Role removed from {member.display_name}"
                    action_name = "mod.role_remove"
                    summary = f"Removed role {role.name} from {target_id}"
                changes = {"roleId": role_id, "reason": reason}
            else:
                nickname = body.get("nickname")
                if nickname is not None and (
                    not isinstance(nickname, str) or len(nickname) > 32
                ):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": "Nickname must be text with at most 32 characters.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                normalized_nickname = nickname.strip() if isinstance(nickname, str) else ""
                await member.edit(nick=normalized_nickname or None, reason=reason)
                message = f"✏️ Nickname updated for {member.display_name}"
                action_name = "mod.nickname"
                summary = f"Updated nickname for {target_id}"
                changes = {"nickname": normalized_nickname, "reason": reason}
        except discord.Forbidden:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            "Discord denied this action. Check the bot's permissions "
                            "and role hierarchy."
                        ),
                    },
                    status_code=403,
                ),
                private=True,
            )
        except discord.NotFound:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "The target or role was not found in this server."},
                    status_code=404,
                ),
                private=True,
            )
        except discord.HTTPException as exc:
            logger.error("Moderation API call failed (Discord status %s)", exc.status)
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Discord could not complete this moderation action.",
                    },
                    status_code=502,
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Dashboard moderation action failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not complete this moderation action."},
                    status_code=500,
                ),
                private=True,
            )

        await AuditTrailService(
            request.app.state.mongo.audit_events
        ).record_audit_event(
            {
                "guildId": guild_id,
                "actor": session.user,
                "action": action_name,
                "targetType": "user",
                "targetId": target_id,
                "summary": summary,
                "changes": changes,
                "ip": _request_ip(request, settings),
            }
        )
        return _no_store(
            JSONResponse({"success": True, "message": message}),
            private=True,
        )

    return router

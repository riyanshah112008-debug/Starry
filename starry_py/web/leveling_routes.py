"""Leveling and economy dashboard APIs backed by the existing Mongo collections."""

from __future__ import annotations

import json
import logging
import re

import discord
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.domain.leveling_settings import (
    DEFAULT_LEVEL_SETTINGS,
    serialize_level_settings,
)
from starry_py.services.audit_trail import AuditTrailService
from starry_py.security.discord_oauth import get_manageable_guilds
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _auth_ready,
    _bearer_token,
    _no_store,
    _request_ip,
)

logger = logging.getLogger(__name__)
SNOWFLAKE = re.compile(r"[0-9]{17,20}")
HEX_COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)
MAX_SETTINGS_BODY = 32 * 1024
TEXT_LIMITS = {
    "title": 300,
    "description": 1800,
    "footer": 300,
    "pingContent": 300,
    "authorName": 300,
}


def _guild_id_is_valid(value: str) -> bool:
    return bool(SNOWFLAKE.fullmatch(value))


def _serialize_member_row(document: Mapping[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for key in fields:
        value = document.get(key)
        if isinstance(value, (str, int, float, bool)) or value is None:
            output[key] = value
    return output


def create_leveling_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    limiter = FixedWindowRateLimiter(30, 60)

    async def authorize_guild(
        request: Request,
        guild_id: str,
    ) -> tuple[Any, Any, JSONResponse | None]:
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
        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Leveling dashboard session lookup failed (%s)", type(exc).__name__)
            return None, None, JSONResponse(
                {"success": False, "error": "Could not verify dashboard access."},
                status_code=503,
            )
        if session is None:
            return None, None, JSONResponse(
                {"success": False, "error": "Discord login required."},
                status_code=401,
            )
        if not any(
            guild["id"] == guild_id
            for guild in get_manageable_guilds(session.guilds)
        ):
            return None, None, JSONResponse(
                {
                    "success": False,
                    "error": "You need server owner or administrator permissions.",
                },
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

    @router.get("/api/guild/{guild_id}/leveling")
    async def get_leveling_dashboard(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        _, _, error = await authorize_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        try:
            settings_document = await request.app.state.mongo.level_settings.find_one(
                {"guildId": guild_id}
            )
            settings_payload = serialize_level_settings(guild_id, settings_document)
            users = request.app.state.mongo.level_users
            members_tracked = await users.count_documents({"guildId": guild_id})
            aggregate = await users.aggregate(
                [
                    {"$match": {"guildId": guild_id}},
                    {
                        "$group": {
                            "_id": None,
                            "totalXp": {"$sum": "$xp"},
                            "totalMessages": {"$sum": "$messages"},
                            "highestLevel": {"$max": "$level"},
                        }
                    },
                ]
            ).to_list(length=1)
            totals = aggregate[0] if aggregate else {}
            cursor = users.find(
                {"guildId": guild_id},
                {
                    "_id": 0,
                    "userId": 1,
                    "xp": 1,
                    "level": 1,
                    "messages": 1,
                },
            ).sort("xp", -1).limit(10)
            leaderboard_docs = await cursor.to_list(length=10)
            leaderboard = [
                _serialize_member_row(
                    row,
                    ("userId", "xp", "level", "messages"),
                )
                for row in leaderboard_docs
                if isinstance(row, Mapping)
            ]
        except Exception as exc:
            logger.error("Dashboard leveling data read failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load leveling data."},
                    status_code=500,
                ),
                private=True,
            )

        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "settings": settings_payload,
                    "stats": {
                        "membersTracked": int(members_tracked or 0),
                        "totalXp": totals.get("totalXp") or 0,
                        "totalMessages": totals.get("totalMessages") or 0,
                        "highestLevel": totals.get("highestLevel") or 0,
                    },
                    "leaderboard": leaderboard,
                }
            ),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/leveling/settings")
    async def update_leveling_settings(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"leveling:{_request_ip(request, settings)}"):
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
        session, guild, error = await authorize_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        bot_member = getattr(guild, "me", None)
        if bot_member is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Starry could not resolve its server member."},
                    status_code=503,
                ),
                private=True,
            )

        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > MAX_SETTINGS_BODY:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Leveling settings payload is too large."},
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
        if len(raw_body) > MAX_SETTINGS_BODY:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Leveling settings payload is too large."},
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
                    {"success": False, "error": "Leveling settings payload must be a JSON object."},
                    status_code=400,
                ),
                private=True,
            )

        allowed = {
            "enabled",
            "embedEnabled",
            "announcementChannelId",
            "logChannelId",
            "messageXpMin",
            "messageXpMax",
            "messageCooldownSeconds",
            "voiceXpPerMinute",
            "ignoredChannelIds",
            "ignoredRoleIds",
            "roleRewards",
            "title",
            "description",
            "footer",
            "pingContent",
            "authorName",
            "color",
            "image",
            "thumbnail",
        }
        unknown = set(body) - allowed
        if unknown:
            name = sorted(str(item) for item in unknown)[0]
            return _no_store(
                JSONResponse(
                    {"success": False, "error": f"Unsupported leveling setting {name!r}."},
                    status_code=400,
                ),
                private=True,
            )

        updates: dict[str, Any] = {}
        for key in ("enabled", "embedEnabled"):
            if key in body:
                if not isinstance(body[key], bool):
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": f"{key} must be true or false."},
                            status_code=400,
                        ),
                        private=True,
                    )
                updates[key] = body[key]

        requested_channel = body.get(
            "announcementChannelId",
            body.get("logChannelId"),
        )
        if "announcementChannelId" in body or "logChannelId" in body:
            if requested_channel is None:
                updates["announcementChannelId"] = None
            elif not isinstance(requested_channel, str):
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                            "Choose a valid text announcement channel from this server."
                        ),
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            else:
                channel_id = requested_channel.strip()
                if channel_id:
                    if not _guild_id_is_valid(channel_id):
                        return _no_store(
                            JSONResponse(
                                {
                                    "success": False,
                                    "error": (
                            "Choose a valid text announcement channel from this server."
                        ),
                                },
                                status_code=400,
                            ),
                            private=True,
                        )
                    channel = guild.get_channel(int(channel_id))
                    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                        return _no_store(
                            JSONResponse(
                                {
                                    "success": False,
                                    "error": (
                            "Choose a valid text announcement channel from this server."
                        ),
                                },
                                status_code=400,
                            ),
                            private=True,
                        )
                    updates["announcementChannelId"] = channel_id
                else:
                    updates["announcementChannelId"] = None
            updates["logChannelId"] = None

        numeric_ranges = {
            "messageXpMin": (0, 100),
            "messageXpMax": (0, 100),
            "messageCooldownSeconds": (5, 3600),
            "voiceXpPerMinute": (0, 100),
        }
        for key, (minimum, maximum) in numeric_ranges.items():
            if key not in body:
                continue
            value = body[key]
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not minimum <= value <= maximum
            ):
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": f"{key} must be a whole number from {minimum} to {maximum}.",
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            updates[key] = value

        if "messageXpMin" in body or "messageXpMax" in body:
            try:
                current = await request.app.state.mongo.level_settings.find_one(
                    {"guildId": guild_id}
                )
            except Exception as exc:
                logger.error(
                    "Could not read current leveling XP bounds (%s)",
                    type(exc).__name__,
                )
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": "Could not validate current leveling settings.",
                        },
                        status_code=503,
                    ),
                    private=True,
                )
            current_settings = serialize_level_settings(guild_id, current)
            effective_min = updates.get(
                "messageXpMin",
                current_settings["messageXpMin"],
            )
            effective_max = updates.get(
                "messageXpMax",
                current_settings["messageXpMax"],
            )
            if effective_max < effective_min:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": (
                                "Maximum message XP must be greater than or equal "
                                "to minimum XP."
                            ),
                        },
                        status_code=400,
                    ),
                    private=True,
                )

        for key in ("ignoredChannelIds", "ignoredRoleIds"):
            if key not in body:
                continue
            values = body[key]
            if not isinstance(values, list) or len(values) > 100:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": f"Invalid {key} selection."},
                        status_code=400,
                    ),
                    private=True,
                )
            normalized_ids: list[str] = []
            for value in values:
                if not isinstance(value, str) or not _guild_id_is_valid(value):
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": f"Invalid {key} selection."},
                            status_code=400,
                        ),
                        private=True,
                    )
                selected = (
                    guild.get_channel(int(value))
                    if key == "ignoredChannelIds"
                    else guild.get_role(int(value))
                )
                if selected is None:
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": "One or more ignored items do not belong to this server.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                normalized_ids.append(value)
            updates[key] = list(dict.fromkeys(normalized_ids))

        if "roleRewards" in body:
            rewards = body["roleRewards"]
            if not isinstance(rewards, list) or len(rewards) > 50:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Configure up to 50 level rewards."},
                        status_code=400,
                    ),
                    private=True,
                )
            reward_list: list[dict[str, Any]] = []
            top_position = getattr(getattr(bot_member, "top_role", None), "position", 0)
            seen_levels: set[int] = set()
            for item in rewards:
                if not isinstance(item, dict):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": "Each reward needs a valid level and role.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                level = item.get("level")
                role_id = item.get("roleId")
                if (
                    isinstance(level, bool)
                    or not isinstance(level, int)
                    or not 1 <= level <= 10_000
                    or not isinstance(role_id, str)
                    or not _guild_id_is_valid(role_id)
                ):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": "Each reward needs a valid level and role.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                role = guild.get_role(int(role_id))
                if (
                    role is None
                    or role.managed
                    or role.position >= top_position
                    or role.id == guild.id
                ):
                    return _no_store(
                        JSONResponse(
                            {
                                "success": False,
                                "error": "Each reward role must be below Starry's highest role.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
                if level in seen_levels:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Reward levels must be unique."},
                            status_code=400,
                        ),
                        private=True,
                    )
                seen_levels.add(level)
                reward_list.append({"level": level, "roleId": role_id})
            updates["roleRewards"] = sorted(reward_list, key=lambda item: item["level"])

        for key, maximum in TEXT_LIMITS.items():
            if key not in body:
                continue
            value = body[key]
            if not isinstance(value, str) or len(value) > maximum:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": f"Invalid {key} value."},
                        status_code=400,
                    ),
                    private=True,
                )
            updates[key] = value.strip()

        if "color" in body:
            color = body["color"]
            if not isinstance(color, str) or not HEX_COLOR.fullmatch(color.strip()):
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Color must be a valid hex value."},
                        status_code=400,
                    ),
                    private=True,
                )
            updates["color"] = color.strip()

        for key in ("image", "thumbnail"):
            if key not in body:
                continue
            value = body[key]
            if not isinstance(value, str) or len(value) > 1000:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": "Image fields must be valid HTTP or HTTPS URLs.",
                        },
                        status_code=400,
                    ),
                    private=True,
                )
            value = value.strip()
            if key == "thumbnail" and value.casefold() == "avatar":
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
                                "error": "Image fields must be valid HTTP or HTTPS URLs.",
                            },
                            status_code=400,
                        ),
                        private=True,
                    )
            elif key == "thumbnail":
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Thumbnail must be avatar or a valid URL."},
                        status_code=400,
                    ),
                    private=True,
                )
            updates[key] = value

        now = datetime.now(UTC)
        updates["updatedAt"] = now
        try:
            await request.app.state.mongo.level_settings.update_one(
                {"guildId": guild_id},
                {
                    "$set": updates,
                    "$setOnInsert": {
                        "guildId": guild_id,
                        "createdAt": now,
                    },
                },
                upsert=True,
            )
            stored = await request.app.state.mongo.level_settings.find_one(
                {"guildId": guild_id}
            )
            if not isinstance(stored, dict):
                raise RuntimeError("Leveling settings were not persisted.")
        except Exception as exc:
            logger.error("Dashboard leveling settings write failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not save leveling settings."},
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
                "action": "leveling.update",
                "targetType": "settings",
                "summary": "Updated leveling settings",
                "changes": updates,
                "ip": _request_ip(request, settings),
            }
        )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "settings": serialize_level_settings(guild_id, stored),
                    "message": "Leveling settings saved.",
                }
            ),
            private=True,
        )

    @router.get("/api/guild/{guild_id}/economy")
    async def get_economy_dashboard(guild_id: str, request: Request) -> JSONResponse:
        if not _guild_id_is_valid(guild_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
                private=True,
            )
        _, _, error = await authorize_guild(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)

        try:
            users = request.app.state.mongo.users
            members_tracked = await users.count_documents({"guildId": guild_id})
            aggregate = await users.aggregate(
                [
                    {"$match": {"guildId": guild_id}},
                    {
                        "$group": {
                            "_id": None,
                            "totalCredits": {"$sum": "$credits"},
                            "totalXp": {"$sum": "$xp"},
                            "totalPrestige": {"$sum": "$prestige"},
                        }
                    },
                ]
            ).to_list(length=1)
            totals = aggregate[0] if aggregate else {}
            cursor = users.find(
                {"guildId": guild_id},
                {
                    "_id": 0,
                    "userId": 1,
                    "credits": 1,
                    "xp": 1,
                    "prestige": 1,
                },
            ).sort("credits", -1).limit(10)
            leaderboard_docs = await cursor.to_list(length=10)
            leaderboard = [
                _serialize_member_row(
                    row,
                    ("userId", "credits", "xp", "prestige"),
                )
                for row in leaderboard_docs
                if isinstance(row, Mapping)
            ]
        except Exception as exc:
            logger.error("Dashboard economy read failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load economy data."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "stats": {
                        "membersTracked": int(members_tracked or 0),
                        "totalCredits": totals.get("totalCredits") or 0,
                        "totalXp": totals.get("totalXp") or 0,
                        "totalPrestige": totals.get("totalPrestige") or 0,
                    },
                    "leaderboard": leaderboard,
                }
            ),
            private=True,
        )

    return router

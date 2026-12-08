"""Booster Studio API with guild, booster, role-hierarchy and entitlement checks."""

from __future__ import annotations

import base64
import binascii
import logging
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import discord
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.services.audit_trail import AuditTrailService
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _bearer_token,
    _no_store,
    _request_ip,
)

logger = logging.getLogger(__name__)
SNOWFLAKE = re.compile(r"[0-9]{17,20}")
HEX_COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)
ICON_DATA_URL = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", re.IGNORECASE)
MAX_ICON_BYTES = 256 * 1024


class BoosterRequestError(ValueError):
    """A validated booster-role request cannot be completed."""


def _is_snowflake(value: object) -> bool:
    return isinstance(value, str) and SNOWFLAKE.fullmatch(value) is not None


def _color_value(value: object) -> discord.Colour:
    if not isinstance(value, str) or not HEX_COLOR.fullmatch(value.strip()):
        raise BoosterRequestError("Color must be a valid 3- or 6-digit hex value.")
    raw = value.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(character * 2 for character in raw)
    return discord.Colour(int(raw, 16))


def _icon_bytes(value: object) -> bytes | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 400_000:
        raise BoosterRequestError("Role icon must be a small PNG, JPEG or WebP data URL.")
    match = ICON_DATA_URL.fullmatch(value)
    if not match:
        raise BoosterRequestError("Role icon must be a PNG, JPEG or WebP data URL.")
    try:
        decoded = base64.b64decode(match.group(2), validate=True)
    except (ValueError, binascii.Error):
        raise BoosterRequestError("Role icon data is invalid.") from None
    if not decoded or len(decoded) > MAX_ICON_BYTES:
        raise BoosterRequestError("Role icon must be no larger than 256 KB.")
    return decoded


def _is_active(value: Any, now: datetime) -> bool:
    if value is None:
        return False
    if not isinstance(value, datetime):
        return False
    expires = value if value.tzinfo else value.replace(tzinfo=UTC)
    return expires > now


class BoosterRoleService:
    def __init__(self, mongo: Any, settings: Settings) -> None:
        self.mongo = mongo
        self.settings = settings

    async def server_settings(self, guild_id: str) -> dict[str, Any]:
        doc = await self.mongo.server_settings.find_one({"guildId": guild_id})
        return dict(doc) if isinstance(doc, Mapping) else {}

    async def is_premium(
        self,
        guild_id: str,
        user_id: str,
        settings_doc: Mapping[str, Any],
    ) -> tuple[bool, str]:
        if user_id in self.settings.bot_owner_ids:
            return True, "lifetime"

        now = datetime.now(UTC)
        premium = settings_doc.get("premium")
        if isinstance(premium, Mapping) and premium.get("isPremium") is True:
            expiry = premium.get("expiresAt")
            if expiry is None or _is_active(expiry, now):
                tier = premium.get("tier")
                return True, tier if isinstance(tier, str) else "premium"

        targets = [guild_id, user_id]
        record = await self.mongo.premium_guilds.find_one(
            {
                "targetId": {"$in": targets},
                "isPremium": True,
                "$or": [
                    {"expiresAt": None},
                    {"expiresAt": {"$gt": now}},
                ],
            }
        )
        if isinstance(record, Mapping):
            tier = record.get("tier")
            return True, tier if isinstance(tier, str) else "premium"
        return False, "free"

    async def allowed_shares(
        self,
        guild_id: str,
        user_id: str,
        settings_doc: Mapping[str, Any],
    ) -> tuple[bool, int]:
        config = settings_doc.get("boosterRoleSystem")
        config = config if isinstance(config, Mapping) else {}
        default_slots = config.get("defaultMaxShares", 1)
        premium_slots = config.get("premiumMaxShares", 5)
        if (
            isinstance(default_slots, bool)
            or not isinstance(default_slots, int)
            or not 1 <= default_slots <= 15
        ):
            default_slots = 1
        if (
            isinstance(premium_slots, bool)
            or not isinstance(premium_slots, int)
            or not 1 <= premium_slots <= 15
        ):
            premium_slots = 5

        is_premium, tier = await self.is_premium(guild_id, user_id, settings_doc)
        if not is_premium:
            return False, default_slots
        if tier == "lifetime":
            return True, 15
        if tier == "pro_cluster":
            return True, 10
        return True, premium_slots

    async def get_owned_role(self, guild_id: str, user_id: str) -> dict[str, Any] | None:
        record = await self.mongo.booster_roles.find_one({"guildId": guild_id, "userId": user_id})
        return dict(record) if isinstance(record, Mapping) else None


def create_booster_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    limiter = FixedWindowRateLimiter(30, 60)

    async def authorize_member(
        request: Request,
        guild_id: str,
    ) -> tuple[Any, Any, Any, JSONResponse | None]:
        if not _is_snowflake(guild_id):
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Invalid Discord server ID."},
                    status_code=400,
                ),
            )
        if not getattr(request.app.state, "mongo", None):
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
            )
        if getattr(request.app.state, "mongo_status", "disabled") != "connected":
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
            )
        token = _bearer_token(request)
        if not token:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
            )
        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Booster dashboard session lookup failed (%s)", type(exc).__name__)
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
            )
        if session is None:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
            )
        raw_guild = next(
            (
                item
                for item in session.guilds
                if isinstance(item, Mapping) and str(item.get("id")) == guild_id
            ),
            None,
        )
        if raw_guild is None:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "You are not a member of this server."},
                    status_code=403,
                ),
            )

        bot = getattr(request.app.state, "bot", None)
        if bot is None or getattr(bot, "user", None) is None:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Starry's Discord gateway is not ready."},
                    status_code=503,
                ),
            )
        try:
            guild = bot.get_guild(int(guild_id))
        except (TypeError, ValueError, AttributeError):
            guild = None
        if guild is None:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Starry is not available in this server."},
                    status_code=404,
                ),
            )

        try:
            member = await guild.fetch_member(int(session.user["id"]))
        except discord.NotFound:
            member = None
        except Exception as exc:
            logger.error("Booster dashboard member lookup failed (%s)", type(exc).__name__)
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "Could not load your Discord server membership."},
                    status_code=502,
                ),
            )
        if member is None:
            return (
                None,
                None,
                None,
                JSONResponse(
                    {"success": False, "error": "You are not a member of this server."},
                    status_code=403,
                ),
            )
        return session, guild, member, None

    async def audit(
        request: Request,
        guild_id: str,
        actor: Any,
        action: str,
        *,
        target_type: str,
        target_id: str | None,
        summary: str,
        changes: Mapping[str, Any] | None = None,
    ) -> None:
        try:
            await AuditTrailService(request.app.state.mongo.audit_events).record_audit_event(
                {
                    "guildId": guild_id,
                    "actor": actor,
                    "action": action,
                    "targetType": target_type,
                    "targetId": target_id,
                    "summary": summary,
                    "changes": changes,
                    "ip": _request_ip(request, settings),
                }
            )
        except Exception as exc:
            logger.warning("Booster role audit write failed (%s)", type(exc).__name__)

    @router.get("/api/guild/{guild_id}/booster-roles")
    async def get_booster_roles(guild_id: str, request: Request) -> JSONResponse:
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        try:
            service = BoosterRoleService(request.app.state.mongo, settings)
            settings_doc = await service.server_settings(guild_id)
            config = settings_doc.get("boosterRoleSystem")
            config = dict(config) if isinstance(config, Mapping) else {}
            is_booster = (
                int(member.id) == int(guild.owner_id)
                or getattr(member, "premium_since", None) is not None
            )
            is_premium, _tier = await service.is_premium(
                guild_id,
                str(member.id),
                settings_doc,
            )
            my_doc = await service.get_owned_role(guild_id, str(member.id))
            my_role = None
            if my_doc:
                role = guild.get_role(int(my_doc["roleId"]))
                my_role = {
                    **my_doc,
                    "hexColor": (
                        f"#{role.colour.value:06X}" if role else my_doc.get("color", "#FF73FA")
                    ),
                    "existsInGuild": role is not None,
                }
            cursor = (
                request.app.state.mongo.booster_roles.find({"guildId": guild_id, "active": True})
                .sort("createdAt", -1)
                .limit(50)
            )
            records = await cursor.to_list(length=50)
            public_roles = []
            for record in records:
                role = guild.get_role(int(record["roleId"]))
                public_roles.append(
                    {
                        "id": str(record["roleId"]),
                        "name": str(record.get("name") or "Booster Role"),
                        "color": (
                            f"#{role.colour.value:06X}"
                            if role
                            else str(record.get("color") or "#FF73FA")
                        ),
                        "ownerId": str(record["userId"]),
                        "sharedCount": len(record.get("sharedWith") or []),
                        "maxShares": int(record.get("maxShares") or 1),
                    }
                )
        except Exception as exc:
            logger.error("Booster role dashboard read failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load Booster Studio."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "isBooster": is_booster,
                    "settings": config,
                    "isPremium": is_premium,
                    "myRole": _safe_role_record(my_role),
                    "roles": public_roles,
                }
            ),
            private=True,
        )

    @router.post("/api/guild/{guild_id}/booster-roles/create")
    async def create_booster_role(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"booster:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse({"success": False, "error": "Rate limit exceeded."}, status_code=429),
                private=True,
            )
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        raw_body = await request.body()
        if len(raw_body) > 8192:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Role payload is too large."}, status_code=413
                ),
                private=True,
            )
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict) or set(body) - {"name", "color", "icon"}:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid booster role payload."}, status_code=400
                ),
                private=True,
            )
        try:
            if (
                int(member.id) != int(guild.owner_id)
                and getattr(member, "premium_since", None) is None
            ):
                raise BoosterRequestError(
                    "Your server boost must be active to create a custom role."
                )
            service = BoosterRoleService(request.app.state.mongo, settings)
            settings_doc = await service.server_settings(guild_id)
            config = settings_doc.get("boosterRoleSystem")
            config = config if isinstance(config, Mapping) else {}
            if config.get("enabled") is False:
                raise BoosterRequestError(
                    "The Custom Booster Role System is disabled in this server."
                )
            if await service.get_owned_role(guild_id, str(member.id)):
                raise BoosterRequestError("You already have a custom booster role.")
            bot_member = getattr(guild, "me", None)
            if bot_member is None:
                bot_member = await guild.fetch_member(int(request.app.state.bot.user.id))
            if not bot_member.guild_permissions.manage_roles:
                raise BoosterRequestError(
                    "Starry needs Manage Roles to create custom booster roles."
                )
            name = body.get("name")
            if name is None:
                name = f"{member.display_name}'s VIP"
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                raise BoosterRequestError("Role name must contain between 1 and 100 characters.")
            color_text = body.get("color") or "#FF73FA"
            color = _color_value(color_text)
            icon = _icon_bytes(body.get("icon"))
            if icon is not None and (
                not config.get("allowIcons", True)
                or "ROLE_ICONS" not in getattr(guild, "features", ())
            ):
                raise BoosterRequestError("Role icons are not available in this server.")
            is_premium, max_shares = await service.allowed_shares(
                guild_id,
                str(member.id),
                settings_doc,
            )
            anchor = config.get("anchorRoleId")
            anchor_role = (
                guild.get_role(int(anchor))
                if isinstance(anchor, str) and _is_snowflake(anchor)
                else None
            )
            if anchor_role is None:
                anchor_role = discord.utils.get(
                    guild.roles,
                    name="--- Booster Roles ---",
                )
            bot_top = bot_member.top_role.position
            safe_position = (
                max(1, anchor_role.position - 1)
                if anchor_role and bot_top > anchor_role.position
                else max(1, bot_top - 1)
            )
            role = await guild.create_role(
                name=name.strip(),
                colour=color,
                permissions=discord.Permissions.none(),
                mentionable=False,
                hoist=False,
                reason=f"Starry Booster Synergy for user {member.id}",
            )
            try:
                await role.edit(
                    position=safe_position, reason="Position Starry booster role safely"
                )
                if icon is not None:
                    await role.edit(display_icon=icon, reason="Set Starry booster role icon")
                await member.add_roles(role, reason="Assigned personal Starry booster role")
            except Exception:
                try:
                    await role.delete(reason="Rollback failed Starry booster role setup")
                except Exception:
                    logger.exception("Booster role rollback failed")
                raise

            record = {
                "guildId": guild_id,
                "userId": str(member.id),
                "roleId": str(role.id),
                "name": role.name,
                "color": f"#{role.colour.value:06X}",
                "icon": body.get("icon"),
                "sharedWith": [],
                "maxShares": max_shares,
                "active": True,
                "createdAt": datetime.now(UTC),
                "updatedAt": datetime.now(UTC),
            }
            try:
                await request.app.state.mongo.booster_roles.insert_one(record)
            except Exception:
                try:
                    await member.remove_roles(role, reason="Rollback unsaved Starry booster role")
                    await role.delete(reason="Rollback unsaved Starry booster role")
                except Exception:
                    logger.exception("Booster role persistence rollback failed")
                raise
            await audit(
                request,
                guild_id,
                session.user,
                "booster.role.create",
                target_type="role",
                target_id=str(role.id),
                summary=f"Created custom booster role {role.name}",
                changes={"name": role.name, "color": record["color"], "maxShares": max_shares},
            )
            return _no_store(
                JSONResponse(
                    {
                        "success": True,
                        "message": f"✨ Custom booster role [{role.name}] created successfully!",
                        "role": {
                            "id": str(role.id),
                            "name": role.name,
                            "color": record["color"],
                        },
                        "doc": _safe_role_record(record),
                    },
                ),
                private=True,
            )
        except BoosterRequestError as exc:
            return _no_store(
                JSONResponse({"success": False, "error": str(exc)}, status_code=400),
                private=True,
            )
        except discord.Forbidden:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Discord denied role creation. Check Manage Roles and hierarchy.",
                    },
                    status_code=403,
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Booster role creation failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not create the booster role."},
                    status_code=500,
                ),
                private=True,
            )

    @router.post("/api/guild/{guild_id}/booster-roles/update")
    async def update_booster_role(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"booster:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse({"success": False, "error": "Rate limit exceeded."}, status_code=429),
                private=True,
            )
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        raw_body = await request.body()
        if len(raw_body) > 8192:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Role payload is too large."}, status_code=413
                ),
                private=True,
            )
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict) or set(body) - {"name", "color", "icon"}:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid booster role payload."}, status_code=400
                ),
                private=True,
            )
        try:
            service = BoosterRoleService(request.app.state.mongo, settings)
            record = await service.get_owned_role(guild_id, str(member.id))
            if not record:
                raise BoosterRequestError("You do not have a custom booster role.")
            role = guild.get_role(int(record["roleId"]))
            if role is None:
                await request.app.state.mongo.booster_roles.delete_one(
                    {"guildId": guild_id, "userId": str(member.id)}
                )
                raise BoosterRequestError("Your custom role no longer exists. Create it again.")
            bot_member = guild.me
            if not bot_member.guild_permissions.manage_roles or role >= bot_member.top_role:
                raise BoosterRequestError(
                    "Starry cannot manage this role because of its role hierarchy."
                )
            updates: dict[str, Any] = {}
            record_updates: dict[str, Any] = {}
            if "name" in body:
                name = body["name"]
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                    raise BoosterRequestError(
                        "Role name must contain between 1 and 100 characters."
                    )
                updates["name"] = name.strip()
                record_updates["name"] = name.strip()
            if "color" in body:
                color = _color_value(body["color"])
                updates["colour"] = color
                record_updates["color"] = f"#{color.value:06X}"
            if "icon" in body:
                icon = _icon_bytes(body["icon"])
                config_doc = await service.server_settings(guild_id)
                config = config_doc.get("boosterRoleSystem")
                config = config if isinstance(config, Mapping) else {}
                if icon is not None and (
                    not config.get("allowIcons", True)
                    or "ROLE_ICONS" not in getattr(guild, "features", ())
                ):
                    raise BoosterRequestError("Role icons are not available in this server.")
                updates["display_icon"] = icon
                record_updates["icon"] = body["icon"] or None
            if not updates:
                raise BoosterRequestError("Provide a role name, color or icon to update.")
            await role.edit(**updates, reason="Updated personal Starry booster role")
            record_updates["updatedAt"] = datetime.now(UTC)
            await request.app.state.mongo.booster_roles.update_one(
                {"guildId": guild_id, "userId": str(member.id)},
                {"$set": record_updates},
            )
            await audit(
                request,
                guild_id,
                session.user,
                "booster.role.update",
                target_type="role",
                target_id=str(role.id),
                summary=f"Updated custom booster role {role.name}",
                changes=record_updates,
            )
            return _no_store(
                JSONResponse(
                    {
                        "success": True,
                        "message": "🎨 Custom booster role updated!",
                        "role": {
                            "id": str(role.id),
                            "name": role.name,
                            "color": f"#{role.colour.value:06X}",
                        },
                    }
                ),
                private=True,
            )
        except BoosterRequestError as exc:
            return _no_store(
                JSONResponse({"success": False, "error": str(exc)}, status_code=400),
                private=True,
            )
        except discord.Forbidden:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord denied this role update."}, status_code=403
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Booster role update failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not update the booster role."},
                    status_code=500,
                ),
                private=True,
            )

    @router.post("/api/guild/{guild_id}/booster-roles/share")
    async def share_booster_role(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"booster:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse({"success": False, "error": "Rate limit exceeded."}, status_code=429),
                private=True,
            )
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict) or set(body) != {"friendId"}:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "A friend user ID is required."}, status_code=400
                ),
                private=True,
            )
        friend_id = body["friendId"]
        if not _is_snowflake(friend_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid friend user ID."}, status_code=400
                ),
                private=True,
            )
        if friend_id == str(member.id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "You already own this custom booster role."},
                    status_code=400,
                ),
                private=True,
            )
        try:
            target = await guild.fetch_member(int(friend_id))
        except discord.NotFound:
            target = None
        except Exception as exc:
            logger.error("Booster role target lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load that server member."},
                    status_code=502,
                ),
                private=True,
            )
        if target is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Friend not found in server."}, status_code=404
                ),
                private=True,
            )
        if target.bot:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Custom booster roles cannot be assigned to bots."},
                    status_code=400,
                ),
                private=True,
            )
        if getattr(member, "premium_since", None) is None and int(member.id) != int(guild.owner_id):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Your server boost must be active to share your custom role.",
                    },
                    status_code=403,
                ),
                private=True,
            )

        try:
            service = BoosterRoleService(request.app.state.mongo, settings)
            settings_doc = await service.server_settings(guild_id)
            record = await service.get_owned_role(guild_id, str(member.id))
            if not record:
                raise BoosterRequestError("You do not have a custom booster role.")
            role = guild.get_role(int(record["roleId"]))
            if role is None:
                raise BoosterRequestError(
                    "Your custom booster role could not be found in this server."
                )
            shared = record.get("sharedWith") or []
            if friend_id in shared:
                raise BoosterRequestError("This member already has your custom booster role.")
            _is_premium, maximum = await service.allowed_shares(
                guild_id,
                str(member.id),
                settings_doc,
            )
            current_max = min(15, max(int(record.get("maxShares") or 1), maximum))
            collection = request.app.state.mongo.booster_roles
            claimed = await collection.update_one(
                {
                    "guildId": guild_id,
                    "userId": str(member.id),
                    "sharedWith": {"$ne": friend_id},
                    "$expr": {
                        "$lt": [
                            {"$size": {"$ifNull": ["$sharedWith", []]}},
                            current_max,
                        ]
                    },
                },
                {
                    "$set": {"maxShares": current_max, "updatedAt": datetime.now(UTC)},
                    "$push": {"sharedWith": friend_id},
                },
            )
            if getattr(claimed, "modified_count", 0) < 1:
                raise BoosterRequestError(
                    f"You have reached your maximum share limit ({len(shared)}/{current_max})."
                )
            try:
                await target.add_roles(
                    role,
                    reason=f"Shared Starry booster role by user {member.id}",
                )
            except Exception:
                await collection.update_one(
                    {"guildId": guild_id, "userId": str(member.id)},
                    {
                        "$pull": {"sharedWith": friend_id},
                        "$set": {"updatedAt": datetime.now(UTC)},
                    },
                )
                raise
            refreshed = await service.get_owned_role(guild_id, str(member.id)) or record
            await audit(
                request,
                guild_id,
                session.user,
                "booster.role.share",
                target_type="user",
                target_id=friend_id,
                summary=f"Shared custom booster role with {target.display_name}",
                changes={"maxShares": current_max},
            )
            return _no_store(
                JSONResponse(
                    {
                        "success": True,
                        "message": (
                            f"💜 Successfully shared your custom role with {target.display_name}!"
                        ),
                        "sharedWith": refreshed.get("sharedWith", []),
                    }
                ),
                private=True,
            )
        except BoosterRequestError as exc:
            return _no_store(
                JSONResponse({"success": False, "error": str(exc)}, status_code=400),
                private=True,
            )
        except discord.Forbidden:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            "Starry cannot assign this role. "
                            "Check role hierarchy and Manage Roles."
                        ),
                    },
                    status_code=403,
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Booster role share failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not share the booster role."},
                    status_code=500,
                ),
                private=True,
            )

    @router.post("/api/guild/{guild_id}/booster-roles/unshare")
    async def unshare_booster_role(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"booster:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse({"success": False, "error": "Rate limit exceeded."}, status_code=429),
                private=True,
            )
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if (
            not isinstance(body, dict)
            or set(body) != {"friendId"}
            or not _is_snowflake(body["friendId"])
        ):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "A valid friend user ID is required."},
                    status_code=400,
                ),
                private=True,
            )
        friend_id = body["friendId"]
        try:
            service = BoosterRoleService(request.app.state.mongo, settings)
            record = await service.get_owned_role(guild_id, str(member.id))
            if not record:
                raise BoosterRequestError("You do not have a custom booster role.")
            shared = record.get("sharedWith") or []
            if friend_id not in shared:
                raise BoosterRequestError("This member does not currently have your shared role.")
            role = guild.get_role(int(record["roleId"]))
            try:
                target = await guild.fetch_member(int(friend_id))
            except discord.NotFound:
                target = None
            if role is not None and target is not None:
                try:
                    await target.remove_roles(
                        role, reason=f"Unshared Starry booster role by user {member.id}"
                    )
                except discord.Forbidden as exc:
                    raise BoosterRequestError(
                        "Starry cannot remove the shared role because of role hierarchy."
                    ) from exc
            await request.app.state.mongo.booster_roles.update_one(
                {"guildId": guild_id, "userId": str(member.id)},
                {
                    "$pull": {"sharedWith": friend_id},
                    "$set": {"updatedAt": datetime.now(UTC)},
                },
            )
            refreshed = await service.get_owned_role(guild_id, str(member.id)) or record
            await audit(
                request,
                guild_id,
                session.user,
                "booster.role.unshare",
                target_type="user",
                target_id=friend_id,
                summary="Revoked custom booster role from friend",
            )
            return _no_store(
                JSONResponse(
                    {
                        "success": True,
                        "message": "➖ Role revoked from friend.",
                        "sharedWith": refreshed.get("sharedWith", []),
                    }
                ),
                private=True,
            )
        except BoosterRequestError as exc:
            return _no_store(
                JSONResponse({"success": False, "error": str(exc)}, status_code=400),
                private=True,
            )
        except Exception as exc:
            logger.error("Booster role unshare failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not revoke the shared role."},
                    status_code=500,
                ),
                private=True,
            )

    @router.delete("/api/guild/{guild_id}/booster-roles")
    async def delete_booster_role(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"booster:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse({"success": False, "error": "Rate limit exceeded."}, status_code=429),
                private=True,
            )
        session, guild, member, error = await authorize_member(request, guild_id)
        if error is not None:
            return _no_store(error, private=True)
        try:
            service = BoosterRoleService(request.app.state.mongo, settings)
            record = await service.get_owned_role(guild_id, str(member.id))
            if not record:
                raise BoosterRequestError("You do not have an active booster role to delete.")
            role = guild.get_role(int(record["roleId"]))
            if role is not None:
                bot_member = guild.me
                if not bot_member.guild_permissions.manage_roles or role >= bot_member.top_role:
                    raise BoosterRequestError(
                        "Starry cannot delete this role because of role hierarchy."
                    )
                await role.delete(reason="Booster requested custom role deletion")
            await request.app.state.mongo.booster_roles.delete_one(
                {"guildId": guild_id, "userId": str(member.id)}
            )
            await audit(
                request,
                guild_id,
                session.user,
                "booster.role.delete",
                target_type="role",
                target_id=str(record.get("roleId") or ""),
                summary="Deleted own custom booster role",
            )
        except BoosterRequestError as exc:
            return _no_store(
                JSONResponse({"success": False, "error": str(exc)}, status_code=400),
                private=True,
            )
        except discord.Forbidden:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Starry cannot delete this role because of role hierarchy.",
                    },
                    status_code=403,
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Booster role delete failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not delete the booster role."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse(
                {"success": True, "message": "🗑️ Your custom booster role has been deleted."}
            ),
            private=True,
        )

    return router


def _safe_role_record(record: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(record, Mapping):
        return None
    allowed = {
        "guildId",
        "userId",
        "roleId",
        "name",
        "color",
        "icon",
        "sharedWith",
        "maxShares",
        "active",
        "unboostDetectedAt",
        "graceExpiresAt",
        "createdAt",
        "updatedAt",
        "hexColor",
        "existsInGuild",
    }

    def safe(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, list):
            return [str(item) for item in value[:15]]
        if value is None or isinstance(value, (str, bool, int, float)):
            return value
        return None

    return {key: safe(value) for key, value in record.items() if key in allowed}

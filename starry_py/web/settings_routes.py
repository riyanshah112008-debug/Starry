"""Authenticated and schema-validated dashboard ServerSettings mutations."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.domain.settings_validation import (
    SettingsValidationError,
    flatten_settings_updates,
    validate_settings_payload,
)
from starry_py.domain.server_settings import serialize_server_settings
from starry_py.services.audit_trail import AuditTrailService
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _auth_ready,
    _bearer_token,
    _no_store,
    _request_ip,
)

logger = logging.getLogger(__name__)
DISCORD_SNOWFLAKE = re.compile(r"[0-9]{17,20}")
MAX_SETTINGS_BODY = 64 * 1024


def create_settings_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    limiter = FixedWindowRateLimiter(30, 60)

    @router.post("/api/guild/{guild_id}/settings")
    async def update_guild_settings(guild_id: str, request: Request) -> JSONResponse:
        if not limiter.allow(f"settings:{_request_ip(request, settings)}"):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded."},
                    status_code=429,
                ),
                private=True,
            )

        if not DISCORD_SNOWFLAKE.fullmatch(guild_id):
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
            logger.error("Settings session lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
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

        from starry_py.security.discord_oauth import get_manageable_guilds

        if not any(
            item["id"] == guild_id
            for item in get_manageable_guilds(session.guilds)
        ):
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

        bot = getattr(request.app.state, "bot", None)
        if bot is None or getattr(bot, "user", None) is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Starry's Discord gateway is not ready."},
                    status_code=503,
                ),
                private=True,
            )
        try:
            guild = bot.get_guild(int(guild_id))
        except (TypeError, ValueError, AttributeError):
            guild = None
        if guild is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Starry is not available in this server."},
                    status_code=404,
                ),
                private=True,
            )

        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > MAX_SETTINGS_BODY:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "Settings payload is too large."},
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
                    {"success": False, "error": "Settings payload is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            payload = json.loads(raw_body) if raw_body else None
        except (ValueError, UnicodeDecodeError):
            payload = None
        if not isinstance(payload, dict):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Settings payload must be a JSON object."},
                    status_code=400,
                ),
                private=True,
            )

        try:
            normalized = validate_settings_payload(payload, guild)
        except SettingsValidationError as exc:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": str(exc)},
                    status_code=400,
                ),
                private=True,
            )
        except Exception as exc:
            logger.error("Settings validation failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Settings payload could not be validated."},
                    status_code=400,
                ),
                private=True,
            )

        now = datetime.now(UTC)
        updates = flatten_settings_updates(normalized)
        updates["updatedAt"] = now
        try:
            await request.app.state.mongo.server_settings.update_one(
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
            stored = await request.app.state.mongo.server_settings.find_one(
                {"guildId": guild_id}
            )
            if not isinstance(stored, dict):
                raise RuntimeError("Settings record was not persisted.")
        except Exception as exc:
            logger.error("Dashboard settings write failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not save server settings."},
                    status_code=500,
                ),
                private=True,
            )

        if "logging" in normalized:
            invalidate = getattr(bot, "invalidate_log_settings", None)
            if callable(invalidate):
                try:
                    invalidate(guild_id)
                except Exception as exc:
                    logger.warning(
                        "Log settings cache invalidation failed (%s)",
                        type(exc).__name__,
                    )

        try:
            await AuditTrailService(
                request.app.state.mongo.audit_events
            ).record_audit_event(
                {
                    "guildId": guild_id,
                    "actor": session.user,
                    "action": "settings.update",
                    "targetType": "settings",
                    "summary": "Updated server settings",
                    "changes": normalized,
                    "ip": _request_ip(request, settings),
                }
            )
        except Exception as exc:
            logger.warning("Settings audit event was skipped (%s)", type(exc).__name__)

        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "message": "Settings saved successfully!",
                    "settings": serialize_server_settings(guild_id, stored),
                }
            ),
            private=True,
        )

    return router

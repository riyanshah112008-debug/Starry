"""Authenticated guild dashboard API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.security.discord_oauth import get_manageable_guilds
from starry_py.services.audit_trail import AuditTrailService
from starry_py.web.auth_routes import _auth_ready, _bearer_token, _no_store

logger = logging.getLogger(__name__)


def create_dashboard_router(settings: Settings) -> APIRouter:
    router = APIRouter()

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

    return router

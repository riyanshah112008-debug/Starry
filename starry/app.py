"""FastAPI application host for the staged Python migration."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from starry.config import Settings
from starry.bot.client import create_bot
from starry.persistence.mongo import MongoRuntime
from starry.policies.dashboard_origins import get_dashboard_origins
from starry.policies.health_state import compute_health_state
from starry.policies.security_headers import (
    is_hidden_source_map,
    is_production,
    response_headers_for,
)
from starry.security.sessions import SessionService
from starry.api.auth_routes import create_auth_router
from starry.api.dashboard_routes import create_dashboard_router
from starry.api.settings_routes import create_settings_router
from starry.api.leveling_routes import create_leveling_router
from starry.api.premium_routes import create_premium_router
from starry.api.spotify_routes import create_spotify_router
from starry.api.booster_routes import create_booster_router

logger = logging.getLogger(__name__)


def _parse_form_body(body: bytes) -> dict[str, str]:
    """Parse a small URL-encoded form without accepting unbounded field counts."""
    decoded = body.decode("utf-8", errors="replace")
    parsed = parse_qs(decoded, keep_blank_values=True, max_num_fields=8)
    return {key: values[0] for key, values in parsed.items() if values}


def create_app(settings: Settings | None = None) -> FastAPI:
    runtime_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.bot = None
        application.state.bot_task = None
        application.state.bot_status = "disabled"
        application.state.mongo = None
        application.state.mongo_status = "disabled"
        application.state.session_service = None

        try:
            if runtime_settings.enable_mongo:
                if not runtime_settings.mongo_uri:
                    raise RuntimeError(
                        "STARRY_ENABLE_MONGO is true but MONGO_URI is not configured"
                    )
                application.state.mongo_status = "connecting"
                try:
                    application.state.mongo = await MongoRuntime.connect(
                        runtime_settings.mongo_uri,
                        database_name=runtime_settings.mongo_database,
                    )
                    application.state.session_service = SessionService(
                        application.state.mongo.oauth_sessions
                    )
                except Exception as exc:
                    application.state.mongo_status = "failed"
                    logger.error("MongoDB startup failed (%s)", type(exc).__name__)
                    raise RuntimeError(
                        "MongoDB is enabled but could not be reached"
                    ) from exc
                application.state.mongo_status = "connected"

            if runtime_settings.enable_discord_bot:
                if not runtime_settings.discord_token:
                    raise RuntimeError(
                        "STARRY_ENABLE_DISCORD_BOT is true but no Discord token is configured"
                    )
                bot, command_registry, prefix_resolver = create_bot(runtime_settings)
                application.state.bot = bot
                application.state.bot_registry = command_registry
                application.state.prefix_resolver = prefix_resolver
                application.state.bot_status = "starting"

                async def run_gateway() -> None:
                    try:
                        await bot.start(runtime_settings.discord_token, reconnect=True)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.exception(
                            "Discord gateway task failed (%s)",
                            type(exc).__name__,
                        )
                        application.state.last_bootstrap_error = (
                            f"gateway task failed: {type(exc).__name__}"
                        )
                        application.state.bot_status = "failed"
                    else:
                        application.state.bot_status = "stopped"

                application.state.bot_task = asyncio.create_task(run_gateway())

            yield
        finally:
            bot = application.state.bot
            task = application.state.bot_task
            mongo = application.state.mongo
            if bot is not None and not bot.is_closed():
                await bot.close()
            if task is not None:
                await asyncio.gather(task, return_exceptions=True)
            application.state.session_service = None
            if mongo is not None:
                await mongo.close()

    application = FastAPI(
        title="Starry API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    application.state.started_at = time.time()
    production = is_production(
        node_env=os.environ.get("NODE_ENV"), render=os.environ.get("RENDER")
    )
    application.state.production = production
    application.state.last_bootstrap_error: str | None = None

    @application.middleware("http")
    async def security_headers_middleware(request: Request, call_next: object) -> Response:
        """Port of src/utils/securityHeaders.js (Node Express middleware)."""
        forwarded_proto = request.headers.get("x-forwarded-proto")
        headers = response_headers_for(
            scheme=request.url.scheme, forwarded_proto=forwarded_proto
        )
        path = request.url.path
        if is_hidden_source_map(path, production=production):
            return Response(status_code=404, headers=headers)
        response = await call_next(request)  # type: ignore[operator]
        for name, value in headers.items():
            response.headers.setdefault(name, value)
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(get_dashboard_origins()),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Authorization",
            "Content-Type",
            "X-Setup-Secret",
            "bypass-tunnel-reminder",
        ],
    )
    application.state.form_parser = _parse_form_body
    application.include_router(create_auth_router(runtime_settings))
    application.include_router(create_dashboard_router(runtime_settings))
    application.include_router(create_settings_router(runtime_settings))
    application.include_router(create_leveling_router(runtime_settings))
    application.include_router(create_premium_router(runtime_settings))
    application.include_router(create_spotify_router(runtime_settings))
    application.include_router(create_booster_router(runtime_settings))

    def _gateway_state() -> tuple[bool, bool]:
        """(gateway_ready, booting) from the current application state."""
        bot = application.state.bot
        gateway_ready = bool(bot is not None and bot.is_ready())
        booting = getattr(application.state, "bot_status", "disabled") == "starting"
        return gateway_ready, booting

    def _mongo_connected() -> bool:
        return getattr(application.state, "mongo_status", "disabled") == "connected"

    def _uptime_seconds() -> float:
        return max(0.0, time.time() - application.state.started_at)

    @application.get("/health", include_in_schema=False)
    @application.get("/ping", include_in_schema=False)
    async def health() -> JSONResponse:
        """Port of src/index.js /health (readiness-aware, Render restarts on 503)."""
        gateway_ready, booting = _gateway_state()
        state = compute_health_state(
            gateway_ready=gateway_ready,
            booting=booting,
            has_token=bool(runtime_settings.discord_token),
            last_error=application.state.last_bootstrap_error,
            uptime_ms=_uptime_seconds() * 1000,
        )
        bot = application.state.bot
        bot_label = "not_ready"
        if bot is not None and bot.user is not None:
            bot_label = str(bot.user)
        payload = {
            "status": state.status,
            "runtime": "python",
            "uptime": round(_uptime_seconds(), 3),
            "bot": bot_label,
            "mongo": "connected" if _mongo_connected() else "disconnected",
        }
        if state.http_status != 200 and application.state.last_bootstrap_error:
            payload["lastError"] = application.state.last_bootstrap_error
        return JSONResponse(payload, status_code=state.http_status)

    @application.get("/api/status", include_in_schema=False)
    async def api_status() -> JSONResponse:
        """Port of src/index.js /api/status (human-readable diagnostics)."""
        gateway_ready, booting = _gateway_state()
        bot = application.state.bot
        user = bot.user if bot is not None else None
        if gateway_ready:
            status = "online"
        elif booting:
            status = "booting"
        elif application.state.last_bootstrap_error:
            status = "error"
        else:
            status = "waiting_for_token"
        return JSONResponse(
            {
                "status": status,
                "runtime": "python",
                "bot": str(user) if user is not None else None,
                "botId": str(user.id) if user is not None else None,
                "uptime": round(_uptime_seconds(), 3),
                "mongo": "connected" if _mongo_connected() else "disconnected",
                "hasToken": bool(runtime_settings.discord_token),
                "lastError": application.state.last_bootstrap_error,
            }
        )

    @application.get("/ready", include_in_schema=False)
    async def ready() -> JSONResponse:
        return JSONResponse({"status": "ready", "runtime": "python"})

    if runtime_settings.public_dir.is_dir():
        application.mount(
            "/",
            StaticFiles(directory=str(runtime_settings.public_dir), html=True),
            name="website",
        )

    return application


app = create_app()

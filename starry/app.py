"""FastAPI application host for the staged Python migration."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from starry.config import Settings
from starry.bot.client import create_bot
from starry.persistence.mongo import MongoRuntime
from starry.policies.dashboard_origins import get_dashboard_origins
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

    @application.get("/health", include_in_schema=False)
    @application.get("/ping", include_in_schema=False)
    async def health() -> JSONResponse:
        return JSONResponse(
            {
                "status": "ok",
                "runtime": "python",
                "discord_bot": getattr(application.state, "bot_status", "disabled"),
                "mongo": getattr(application.state, "mongo_status", "disabled"),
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

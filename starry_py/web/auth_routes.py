"""Discord OAuth2, Turnstile and dashboard session routes."""

from __future__ import annotations

import hmac
import ipaddress
import json
import html
import logging
import secrets
import time
from collections.abc import Callable
from typing import Any
from threading import Lock
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from starry_py.config import Settings
from starry_py.security.discord_oauth import (
    DiscordOAuthError,
    create_discord_authorization_url,
    exchange_discord_authorization_code,
    fetch_discord_user_and_guilds,
    get_manageable_guilds,
    fetch_discord_guilds,
    refresh_discord_access_token,
)
from starry_py.security.encryption import decrypt_oauth_secret, encrypt_oauth_secret
from starry_py.security.oauth import (
    consume_oauth_handoff,
    consume_oauth_login_grant,
    issue_oauth_handoff,
    issue_oauth_login_grant,
)
from starry_py.security.turnstile import (
    claim_turnstile_token,
    is_turnstile_configured,
    verify_turnstile,
)

logger = logging.getLogger(__name__)


class FixedWindowRateLimiter:
    """Process-local limiter matching the existing Express fixed-window behavior."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._entries: dict[str, tuple[int, float]] = {}
        self._lock = Lock()
        self._calls = 0

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            count, expires_at = self._entries.get(key, (0, now + self.window_seconds))
            if now >= expires_at:
                count = 0
                expires_at = now + self.window_seconds
            if count >= self.limit:
                return False
            self._entries[key] = (count + 1, expires_at)

            self._calls += 1
            if self._calls % 256 == 0:
                self._entries = {
                    entry_key: entry
                    for entry_key, entry in self._entries.items()
                    if entry[1] > now
                }
            return True


def _base_url(settings: Settings) -> str | None:
    raw = settings.public_base_url
    if not raw:
        return None
    try:
        parsed = urlsplit(raw)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        if parsed.scheme != "https" and parsed.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            return None
        return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    except ValueError:
        return None


def _redirect_uri(settings: Settings, base_url: str) -> str | None:
    """Allow only the canonical public host's HTTPS OAuth callback URL."""
    candidate = settings.discord_redirect_uri or f"{base_url}/auth/callback"
    try:
        configured = urlsplit(candidate)
        public = urlsplit(base_url)
        configured_port = configured.port or (443 if configured.scheme == "https" else 80)
        public_port = public.port or (443 if public.scheme == "https" else 80)
        if (
            configured.scheme != "https"
            or public.scheme != "https"
            or configured.hostname != public.hostname
            or configured_port != public_port
            or configured.path != "/auth/callback"
            or configured.username is not None
            or configured.password is not None
            or configured.query
            or configured.fragment
        ):
            return None
        return candidate
    except ValueError:
        return None


def _request_ip(request: Request, settings: Settings) -> str:
    if settings.trust_render_proxy:
        # Render routes public web-service traffic through Cloudflare. Prefer
        # Cloudflare's single-value client-IP header rather than parsing XFF,
        # which can contain caller-supplied values and multiple proxy hops.
        forwarded_client = request.headers.get("cf-connecting-ip", "").strip()
        if forwarded_client:
            try:
                return str(ipaddress.ip_address(forwarded_client))
            except ValueError:
                pass
    if request.client is None or not request.client.host:
        return "unknown"
    try:
        return str(ipaddress.ip_address(request.client.host))
    except ValueError:
        return "unknown"


def _no_store(response: Response, *, private: bool = False) -> Response:
    response.headers["Cache-Control"] = "no-store, private" if private else "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _cookie_secure(base_url: str | None) -> bool:
    return bool(base_url and base_url.startswith("https://"))


def _clear_state_cookie(response: Response, *, secure: bool) -> None:
    response.delete_cookie(
        "starry_oauth_state",
        path="/auth/callback",
        httponly=True,
        secure=secure,
        samesite="lax",
    )


def _error_redirect(
    base_url: str | None,
    error: str,
    *,
    secure: bool,
) -> RedirectResponse:
    query = urlencode({"error": error})
    target = f"{base_url}/?{query}" if base_url else f"/?{query}"
    response = RedirectResponse(target, status_code=302)
    _clear_state_cookie(response, secure=secure)
    _no_store(response)
    return response


def _challenge_page(settings: Settings, *, status_code: int, message: str = "") -> HTMLResponse:
    if not is_turnstile_configured(
        {
            "TURNSTILE_SITE_KEY": settings.turnstile_site_key or "",
            "TURNSTILE_SECRET_KEY": settings.turnstile_secret_key or "",
        }
    ):
        body = (
            "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Starry sign-in unavailable</title><body "
            "style=\"font:16px system-ui;max-width:560px;margin:12vh auto;padding:24px\">"
            "<h1>Sign-in is temporarily unavailable</h1>"
            "<p>Starry sign-in protection is not configured. The site owner must set "
            "TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY in the hosting environment.</p>"
            "</body></html>"
        )
        response = HTMLResponse(body, status_code=503 if status_code == 200 else status_code)
    else:
        site_key = html.escape(settings.turnstile_site_key or "", quote=True)
        safe_message = f"<p role=\"alert\">{html.escape(message)}</p>" if message else ""
        body = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"referrer\" content=\"no-referrer\">"
            "<title>Verify to continue · Starry</title>"
            "<script src=\"https://challenges.cloudflare.com/turnstile/v0/api.js\" "
            "async defer></script>"
            "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
            "background:#101522;color:#f4f6fb;font:16px system-ui,sans-serif;padding:24px;"
            "box-sizing:border-box}.card{width:min(100%,440px);padding:32px;"
            "border:1px solid #343d50;border-radius:18px;background:#1a2232;"
            "box-shadow:0 24px 80px #0006}h1{margin:0 0 10px;font-size:26px}"
            "p{color:#b9c3d3;line-height:1.55}.cf-turnstile{margin:22px 0}"
            ".button{width:100%;border:0;border-radius:10px;padding:13px 18px;"
            "background:#7b72f5;color:white;font-weight:700;font-size:15px;cursor:pointer}"
            ".brand{font-weight:800;letter-spacing:.08em;color:#a8a3ff;margin-bottom:22px;"
            "font-size:13px}</style></head><body><main class=\"card\">"
            "<div class=\"brand\">STARRY</div><h1>Verify to continue</h1>"
            "<p>Complete the security check before continuing to Discord sign-in.</p>"
            f"{safe_message}<form method=\"post\" action=\"/auth/login\">"
            f"<div class=\"cf-turnstile\" data-sitekey=\"{site_key}\" "
            "data-action=\"login\" data-theme=\"dark\"></div>"
            "<button class=\"button\" type=\"submit\">Continue with Discord</button>"
            "</form></main></body></html>"
        )
        response = HTMLResponse(body, status_code=status_code)

    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "; ".join(
        (
            "default-src 'none'",
            "base-uri 'none'",
            "form-action 'self' https://discord.com",
            "style-src 'unsafe-inline'",
            "script-src https://challenges.cloudflare.com",
            "frame-src https://challenges.cloudflare.com",
            "connect-src https://challenges.cloudflare.com",
        )
    )
    return response


def _encryption_env(settings: Settings) -> dict[str, str]:
    return {
        "SESSION_ENCRYPTION_KEY": settings.session_encryption_key or "",
        "CLIENT_SECRET": settings.discord_client_secret or "",
    }


def _auth_ready(request: Request) -> bool:
    return (
        getattr(request.app.state, "mongo", None) is not None
        and getattr(request.app.state, "session_service", None) is not None
        and getattr(request.app.state, "mongo_status", "disabled") == "connected"
    )


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    return token if token and len(token) <= 4096 else None


def create_auth_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    login_limiter = FixedWindowRateLimiter(15, 10 * 60)
    action_limiter = FixedWindowRateLimiter(30, 60)

    @router.get("/auth/status")
    async def auth_status(request: Request) -> JSONResponse:
        base_url = _base_url(settings)
        configured_redirect = settings.discord_redirect_uri
        redirect_uri = _redirect_uri(settings, base_url) if base_url else None
        redirect_mismatch = bool(configured_redirect and not redirect_uri)

        mongo_connected = getattr(request.app.state, "mongo_status", "disabled") == "connected"
        response = JSONResponse(
            {
                "service": "ok",
                "oauthConfigured": bool(
                    settings.discord_client_id
                    and settings.discord_client_secret
                    and redirect_uri
                ),
                "clientSecretConfigured": bool(settings.discord_client_secret),
                "clientIdConfigured": bool(settings.discord_client_id),
                "redirectConfigured": bool(redirect_uri),
                "redirectUriMismatch": redirect_mismatch,
                "mongoConfigured": bool(settings.mongo_uri),
                "mongoConnected": mongo_connected,
                "sessionStoreReady": mongo_connected,
                "turnstileConfigured": is_turnstile_configured(
                    {
                        "TURNSTILE_SITE_KEY": settings.turnstile_site_key or "",
                        "TURNSTILE_SECRET_KEY": settings.turnstile_secret_key or "",
                    }
                ),
            }
        )
        return _no_store(response)

    @router.get("/auth/login")
    async def auth_login(request: Request) -> HTMLResponse:
        if not login_limiter.allow(f"login:{_request_ip(request, settings)}"):
            return _challenge_page(
                settings,
                status_code=429,
                message="Too many sign-in attempts. Please wait before trying again.",
            )
        return _challenge_page(settings, status_code=200)

    @router.post("/auth/login")
    async def auth_login_submit(request: Request) -> Response:
        if not login_limiter.allow(f"login:{_request_ip(request, settings)}"):
            return _challenge_page(
                settings,
                status_code=429,
                message="Too many sign-in attempts. Please wait before trying again.",
            )
        if not is_turnstile_configured(
            {
                "TURNSTILE_SITE_KEY": settings.turnstile_site_key or "",
                "TURNSTILE_SECRET_KEY": settings.turnstile_secret_key or "",
            }
        ):
            return _challenge_page(settings, status_code=503)
        if not _auth_ready(request):
            return _challenge_page(
                settings,
                status_code=503,
                message="Starry sign-in protection is temporarily unavailable. Please retry.",
            )

        raw_body = await request.body()
        if len(raw_body) > 8192:
            return _challenge_page(settings, status_code=413, message="Invalid security response.")
        try:
            fields = request.app.state.form_parser(raw_body)
        except Exception:
            return _challenge_page(settings, status_code=400, message="Invalid security response.")
        token = fields.get("cf-turnstile-response", "")
        if not token or len(token) > 2048:
            return _challenge_page(
                settings,
                status_code=403,
                message="The security check did not pass or has expired. Please complete it again.",
            )

        base_url = _base_url(settings)
        if not base_url:
            return _challenge_page(
                settings,
                status_code=503,
                message="Starry's public sign-in URL is not configured.",
            )
        redirect_uri = _redirect_uri(settings, base_url)
        if not redirect_uri:
            return _challenge_page(
                settings,
                status_code=503,
                message="Starry's Discord callback URL is not configured correctly.",
            )

        expected_hostname = urlsplit(base_url).hostname
        request_hostname = request.url.hostname
        if (
            not expected_hostname
            or not request_hostname
            or request_hostname.casefold() != expected_hostname.casefold()
        ):
            return _challenge_page(
                settings,
                status_code=400,
                message="The sign-in host did not match Starry's configured public address.",
            )

        try:
            verification = await verify_turnstile(
                token=token,
                secret=settings.turnstile_secret_key,
                hostname=expected_hostname,
                remote_ip=_request_ip(request, settings),
            )
        except Exception as exc:
            logger.error("Turnstile verification failed (%s)", type(exc).__name__)
            verification = {"success": False, "reason": "verification_unavailable"}

        if not verification.get("success"):
            unavailable = verification.get("reason") == "verification_unavailable"
            return _challenge_page(
                settings,
                status_code=503 if unavailable else 403,
                message=(
                    "The security verification service is temporarily unavailable. Please retry."
                    if unavailable
                    else "The security check did not pass or has expired. Please complete it again."
                ),
            )

        mongo = request.app.state.mongo
        claim = await claim_turnstile_token(token, collection=mongo.turnstile_token_receipts)
        if not claim.get("success"):
            duplicate = claim.get("reason") == "duplicate_token"
            return _challenge_page(
                settings,
                status_code=403 if duplicate else 503,
                message=(
                    "This security check has already been used. Please complete a new check."
                    if duplicate
                    else "Starry sign-in protection is temporarily unavailable. Please retry."
                ),
            )

        state = secrets.token_hex(24)
        grant = await issue_oauth_login_grant(
            state,
            collection=mongo.oauth_login_grants,
        )
        if not grant.get("success"):
            return _challenge_page(
                settings,
                status_code=503,
                message="Starry could not start a secure sign-in session. Please retry.",
            )

        authorization_url = create_discord_authorization_url(
            client_id=settings.discord_client_id,
            redirect_uri=redirect_uri,
            state=state,
        )
        response = RedirectResponse(authorization_url, status_code=303)
        response.set_cookie(
            "starry_oauth_state",
            state,
            max_age=600,
            path="/auth/callback",
            httponly=True,
            secure=_cookie_secure(base_url),
            samesite="lax",
        )
        return _no_store(response)

    @router.get("/auth/callback")
    async def auth_callback(request: Request) -> Response:
        base_url = _base_url(settings)
        secure = _cookie_secure(base_url)
        if not action_limiter.allow(_request_ip(request, settings)):
            return _error_redirect(base_url, "oauth_rate_limited", secure=secure)

        code = request.query_params.get("code", "")
        returned_state = request.query_params.get("state", "")
        cookie_state = request.cookies.get("starry_oauth_state", "")
        valid_state = bool(
            returned_state
            and cookie_state
            and len(returned_state) == len(cookie_state)
            and hmac.compare_digest(returned_state, cookie_state)
        )
        if not valid_state:
            return _error_redirect(base_url, "oauth_state_invalid", secure=secure)
        if not _auth_ready(request):
            return _error_redirect(base_url, "oauth_login_grant_unavailable", secure=secure)

        mongo = request.app.state.mongo
        try:
            consumed = await consume_oauth_login_grant(
                returned_state,
                collection=mongo.oauth_login_grants,
            )
        except Exception as exc:
            logger.error("OAuth grant consumption failed (%s)", type(exc).__name__)
            return _error_redirect(base_url, "oauth_login_grant_unavailable", secure=secure)
        if not consumed:
            return _error_redirect(base_url, "oauth_login_grant_invalid", secure=secure)
        if request.query_params.get("error"):
            return _error_redirect(base_url, "discord_authorization_denied", secure=secure)
        if not code:
            return _error_redirect(base_url, "no_code", secure=secure)
        if not base_url:
            return _error_redirect(None, "oauth_not_configured", secure=False)
        if not settings.discord_client_secret:
            return _error_redirect(base_url, "oauth_not_configured", secure=secure)

        redirect_uri = _redirect_uri(settings, base_url)
        if not redirect_uri:
            return _error_redirect(base_url, "oauth_not_configured", secure=secure)
        client_factory: Callable[..., Any] = getattr(
            request.app.state,
            "http_client_factory",
            httpx.AsyncClient,
        )
        try:
            async with client_factory(timeout=10.0) as client:
                tokens = await exchange_discord_authorization_code(
                    client,
                    client_id=settings.discord_client_id,
                    client_secret=settings.discord_client_secret,
                    code=code,
                    redirect_uri=redirect_uri,
                )
                user, guilds = await fetch_discord_user_and_guilds(
                    client,
                    access_token=tokens["access_token"],
                )

            encrypted_refresh_token = encrypt_oauth_secret(
                tokens.get("refresh_token"),
                env=_encryption_env(settings),
            )
            session_service = request.app.state.session_service
            session_token = await session_service.create_session(
                user=user,
                guilds=guilds,
                discord_refresh_token_encrypted=encrypted_refresh_token,
            )

            handoff_code = secrets.token_hex(32)
            encrypted_session_token = encrypt_oauth_secret(
                session_token,
                env=_encryption_env(settings),
            )
            if not encrypted_session_token:
                await session_service.delete_session(session_token)
                return _error_redirect(base_url, "session_store_failed", secure=secure)

            handoff = await issue_oauth_handoff(
                handoff_code,
                encrypted_session_token,
                collection=mongo.oauth_login_handoffs,
            )
            if not handoff.get("success"):
                await session_service.delete_session(session_token)
                return _error_redirect(base_url, "session_store_failed", secure=secure)

            response = RedirectResponse(
                f"{base_url}/dashboard.html#handoff={handoff_code}",
                status_code=303,
            )
            _clear_state_cookie(response, secure=secure)
            return _no_store(response)
        except DiscordOAuthError as exc:
            logger.warning("Discord OAuth callback rejected (%s)", exc.reason)
            return _error_redirect(base_url, exc.reason, secure=secure)
        except Exception as exc:
            logger.error("Discord OAuth callback failed (%s)", type(exc).__name__)
            return _error_redirect(base_url, "session_store_failed", secure=secure)

    @router.post("/auth/exchange")
    async def auth_exchange(request: Request) -> JSONResponse:
        if not action_limiter.allow(_request_ip(request, settings)):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Rate limit exceeded for actions."},
                    status_code=429,
                ),
                private=True,
            )
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Session service temporarily unavailable. Please retry.",
                    },
                    status_code=503,
                ),
                private=True,
            )
        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                if int(declared_length) > 4096:
                    return _no_store(
                        JSONResponse(
                            {"success": False, "error": "OAuth handoff request is too large."},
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
        if len(raw_body) > 4096:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "OAuth handoff request is too large."},
                    status_code=413,
                ),
                private=True,
            )
        try:
            payload = json.loads(raw_body) if raw_body else None
        except (TypeError, ValueError):
            payload = None
        code = payload.get("code") if isinstance(payload, dict) else None
        if not isinstance(code, str) or not code:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "OAuth handoff code is required."},
                    status_code=400,
                ),
                private=True,
            )

        try:
            session_token = await consume_oauth_handoff(
                code,
                collection=request.app.state.mongo.oauth_login_handoffs,
                decrypt=lambda value: decrypt_oauth_secret(
                    value,
                    env=_encryption_env(settings),
                ),
            )
        except Exception as exc:
            logger.error("OAuth handoff redemption failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not complete sign-in. Please retry."},
                    status_code=503,
                ),
                private=True,
            )
        if not session_token:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "OAuth handoff expired or already used. Please sign in again.",
                    },
                    status_code=401,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse({"success": True, "sessionToken": session_token}),
            private=True,
        )

    @router.get("/auth/user")
    async def auth_user(request: Request) -> JSONResponse:
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {"authenticated": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )
        token = _bearer_token(request)
        if not token:
            return _no_store(
                JSONResponse(
                    {"authenticated": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )
        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Dashboard session lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"authenticated": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )
        if session is None:
            return _no_store(
                JSONResponse(
                    {"authenticated": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )

        manageable_guilds = []
        bot = getattr(request.app.state, "bot", None)
        for guild in get_manageable_guilds(session.guilds):
            guild_id = guild["id"]
            icon = guild["icon"]
            try:
                bot_in_guild = bool(bot and bot.get_guild(int(guild_id)))
            except (TypeError, ValueError):
                bot_in_guild = False
            manageable_guilds.append(
                {
                    "id": guild_id,
                    "name": guild["name"],
                    "icon": (
                        f"https://cdn.discordapp.com/icons/{guild_id}/{icon}.png"
                        if icon
                        else "https://cdn.discordapp.com/embed/avatars/0.png"
                    ),
                    "botInGuild": bot_in_guild,
                    "owner": guild["owner"],
                }
            )

        user = session.user
        avatar_hash = user.get("avatar")
        discriminator = user.get("discriminator") or "0"
        try:
            default_avatar_index = int(discriminator) % 6
        except (TypeError, ValueError):
            default_avatar_index = 0
        if isinstance(avatar_hash, str) and avatar_hash:
            extension = "gif" if avatar_hash.startswith("a_") else "png"
            avatar_url = (
                f"https://cdn.discordapp.com/avatars/{user['id']}/"
                f"{avatar_hash}.{extension}?size=128"
            )
        else:
            avatar_url = (
                f"https://cdn.discordapp.com/embed/avatars/{default_avatar_index}.png"
            )

        return _no_store(
            JSONResponse(
                {
                    "authenticated": True,
                    "user": {
                        "id": user["id"],
                        "username": user.get("username", "Discord user"),
                        "globalName": user.get("globalName")
                        or user.get("username", "Discord user"),
                        "discriminator": discriminator,
                        "avatar": avatar_url,
                        "email": user.get("email"),
                    },
                    "guilds": manageable_guilds,
                }
            ),
            private=True,
        )

    async def destroy_session(request: Request) -> JSONResponse:
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not complete logout. Please retry."},
                    status_code=503,
                ),
                private=True,
            )
        token = _bearer_token(request)
        try:
            if token:
                await request.app.state.session_service.delete_session(token)
            return _no_store(
                JSONResponse({"success": True, "message": "Logged out successfully."}),
                private=True,
            )
        except Exception as exc:
            logger.error("Dashboard logout failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not complete logout. Please retry."},
                    status_code=503,
                ),
                private=True,
            )

    @router.get("/auth/logout")
    async def auth_logout_get(request: Request) -> JSONResponse:
        return await destroy_session(request)

    @router.post("/auth/logout")
    async def auth_logout_post(request: Request) -> JSONResponse:
        return await destroy_session(request)

    @router.get("/api/guilds")
    async def api_guilds(request: Request) -> JSONResponse:
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Session service temporarily unavailable. Please retry.",
                    },
                    status_code=503,
                ),
                private=True,
            )
        session_token = _bearer_token(request)
        if not session_token:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Authentication required. Please log in via Discord.",
                    },
                    status_code=401,
                ),
                private=True,
            )
        try:
            session = await request.app.state.session_service.get_session(session_token)
        except Exception as exc:
            logger.error("Dashboard guild session lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Session service temporarily unavailable. Please retry.",
                    },
                    status_code=503,
                ),
                private=True,
            )
        if session is None:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Authentication required. Please log in via Discord.",
                    },
                    status_code=401,
                ),
                private=True,
            )
        encrypted_refresh = session.discord_refresh_token_encrypted
        if not encrypted_refresh:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": (
                            "Your Discord session predates live server-list sync. "
                            "Sign out and sign in again once to refresh it."
                        ),
                    },
                    status_code=401,
                ),
                private=True,
            )
        try:
            refresh_token = decrypt_oauth_secret(
                encrypted_refresh,
                env=_encryption_env(settings),
            )
        except Exception as exc:
            logger.warning(
                "Stored Discord refresh grant is no longer usable (%s)",
                type(exc).__name__,
            )
            refresh_token = None
        if not refresh_token:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Your Discord session needs a fresh login. Please sign in again.",
                    },
                    status_code=401,
                ),
                private=True,
            )
        if not settings.discord_client_secret:
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Discord OAuth is not configured on the dashboard.",
                    },
                    status_code=503,
                ),
                private=True,
            )

        client_factory: Callable[..., Any] = getattr(
            request.app.state,
            "http_client_factory",
            httpx.AsyncClient,
        )
        try:
            async with client_factory(timeout=10.0) as client:
                refreshed = await refresh_discord_access_token(
                    client,
                    client_id=settings.discord_client_id,
                    client_secret=settings.discord_client_secret,
                    refresh_token=refresh_token,
                )
                live_guilds = await fetch_discord_guilds(
                    client,
                    access_token=refreshed["access_token"],
                )
            encrypted_next_refresh = encrypt_oauth_secret(
                refreshed["refresh_token"],
                env=_encryption_env(settings),
            )
            if not encrypted_next_refresh:
                raise RuntimeError("Discord refresh token could not be encrypted")
            updated = await request.app.state.session_service.update_discord_guilds(
                session_token,
                live_guilds,
                encrypted_next_refresh,
            )
            if not updated:
                return _no_store(
                    JSONResponse(
                        {
                            "success": False,
                            "error": "Your Discord session expired. Please sign in again.",
                        },
                        status_code=401,
                    ),
                    private=True,
                )
        except DiscordOAuthError as exc:
            status = 401 if exc.reason == "guilds_refresh_failed" else 503
            message = (
                "Discord could not refresh your server access. Sign out and sign in again."
                if status == 401
                else "Discord did not return a fresh server list. Please retry in a moment."
            )
            return _no_store(
                JSONResponse({"success": False, "error": message}, status_code=status),
                private=True,
            )
        except Exception as exc:
            logger.error("Dashboard live guild refresh failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {
                        "success": False,
                        "error": "Could not refresh your Discord servers. Please retry.",
                    },
                    status_code=503,
                ),
                private=True,
            )

        bot = getattr(request.app.state, "bot", None)
        bot_client_id = (
            getattr(getattr(bot, "user", None), "id", None)
            or settings.discord_client_id
        )
        guild_payload = []
        for item in get_manageable_guilds(live_guilds):
            guild_id = item["id"]
            try:
                bot_guild = bot.get_guild(int(guild_id)) if bot else None
            except (TypeError, ValueError):
                bot_guild = None
            invite_url = (
                "https://discord.com/oauth2/authorize?"
                + urlencode(
                    {
                        "client_id": str(bot_client_id),
                        "permissions": "0",
                        "scope": "bot applications.commands",
                        "guild_id": guild_id,
                        "disable_guild_select": "true",
                    }
                )
            ) if bot_client_id else ""
            guild_payload.append(
                {
                    "id": guild_id,
                    "name": item["name"] or "Discord Server",
                    "icon": (
                        f"https://cdn.discordapp.com/icons/{guild_id}/{item['icon']}.png"
                        if item["icon"]
                        else "https://cdn.discordapp.com/embed/avatars/0.png"
                    ),
                    "memberCount": getattr(bot_guild, "member_count", 0) or 0,
                    "ownerId": getattr(bot_guild, "owner_id", None),
                    "botJoinedAt": getattr(bot_guild, "joined_at", None),
                    "botInGuild": bool(bot_guild),
                    "inviteUrl": invite_url,
                }
            )
        guild_payload.sort(
            key=lambda item: (not item["botInGuild"], item["name"].casefold())
        )
        return _no_store(
            JSONResponse(
                {
                    "success": True,
                    "guilds": guild_payload,
                    "publicUrl": _base_url(settings) or "",
                }
            ),
            private=True,
        )

    @router.get("/vote")
    async def vote_redirect() -> RedirectResponse:
        return RedirectResponse("https://top.gg/bot/1513589513648345368/vote", status_code=302)

    return router

"""Discord-authenticated Spotify account linking with one-time state and encrypted tokens."""

from __future__ import annotations

import base64
import html
import logging
import secrets
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from starry_py.config import Settings
from starry_py.security.encryption import encrypt_oauth_secret
from starry_py.security.spotify_oauth import (
    consume_spotify_oauth_state,
    issue_spotify_oauth_state,
)
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _auth_ready,
    _bearer_token,
    _no_store,
)

logger = logging.getLogger(__name__)

SPOTIFY_AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_PROFILE_URL = "https://api.spotify.com/v1/me"
SPOTIFY_SCOPES = (
    "playlist-read-private playlist-read-collaborative user-read-private "
    "user-top-read user-library-read"
)


def _spotify_redirect_uri(settings: Settings) -> str | None:
    """Resolve one exact HTTPS callback and reject host/path substitution."""
    public_base = settings.public_base_url
    configured = settings.spotify_redirect_uri

    try:
        if configured:
            redirect = urlsplit(configured)
            if (
                redirect.scheme != "https"
                or not redirect.hostname
                or redirect.username
                or redirect.password
                or redirect.path != "/api/spotify/callback"
                or redirect.query
                or redirect.fragment
            ):
                return None
            candidate = f"https://{redirect.netloc}/api/spotify/callback"
        else:
            if not public_base:
                return None
            base = urlsplit(public_base)
            if base.scheme != "https" or not base.hostname:
                return None
            candidate = f"{base.scheme}://{base.netloc}/api/spotify/callback"

        if public_base:
            base = urlsplit(public_base)
            redirect = urlsplit(candidate)
            if (
                base.scheme != "https"
                or not base.hostname
                or redirect.hostname != base.hostname
                or redirect.port != base.port
            ):
                return None
        return candidate
    except ValueError:
        return None


def _page(title: str, message: str, *, success: bool, status_code: int = 200) -> HTMLResponse:
    safe_title = html.escape(title, quote=True)
    safe_message = html.escape(message, quote=True)
    color = "#1DB954" if success else "#f87171"
    body = (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<meta name=\"referrer\" content=\"no-referrer\">"
        f"<title>{safe_title} · Starry</title>"
        "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
        "padding:24px;box-sizing:border-box;background:#080a10;color:#fff;"
        "font:16px system-ui,sans-serif}.card{width:min(100%,440px);padding:32px;"
        "border:1px solid #30394b;border-radius:20px;background:#121826;"
        "text-align:center;box-shadow:0 20px 60px #0008}h1{color:"
        f"{color};font-size:24px}}p{{color:#b8c1d1;line-height:1.6}}</style></head>"
        f"<body><main class=\"card\"><h1>{safe_title}</h1>"
        f"<p>{safe_message}</p><p>You may close this tab and return to Discord.</p>"
        "</main></body></html>"
    )
    response = HTMLResponse(body, status_code=status_code)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "style-src 'unsafe-inline'"
    )
    return response


def _configured(settings: Settings) -> bool:
    return bool(
        settings.spotify_client_id
        and settings.spotify_client_secret
        and _spotify_redirect_uri(settings)
    )


def _encryption_env(settings: Settings) -> dict[str, str]:
    return {
        "SESSION_ENCRYPTION_KEY": settings.session_encryption_key or "",
        "CLIENT_SECRET": settings.discord_client_secret or "",
    }


def create_spotify_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    limiter = FixedWindowRateLimiter(10, 10 * 60)

    @router.get("/api/spotify/login")
    async def spotify_login(request: Request) -> Response:
        if not limiter.allow(
            f"spotify-login:{request.client.host if request.client else 'unknown'}"
        ):
            return _page(
                "Please wait",
                "Too many Spotify connection attempts. Try again later.",
                success=False,
                status_code=429,
            )
        if not _configured(settings):
            return _page(
                "Spotify unavailable",
                "Spotify account linking is not configured on Starry.",
                success=False,
                status_code=503,
            )
        if not _auth_ready(request):
            return _page(
                "Sign in required",
                "Your Discord session is not ready. Sign in to Starry and try again.",
                success=False,
                status_code=503,
            )

        token = _bearer_token(request)
        if not token:
            return _page(
                "Sign in required",
                "Connect your Discord account to Starry before linking Spotify.",
                success=False,
                status_code=401,
            )
        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Spotify link session lookup failed (%s)", type(exc).__name__)
            return _page(
                "Sign in unavailable",
                "Starry could not verify your Discord session. Please retry.",
                success=False,
                status_code=503,
            )
        if session is None:
            return _page(
                "Sign in required",
                "Your Discord session has expired. Sign in again to link Spotify.",
                success=False,
                status_code=401,
            )

        redirect_uri = _spotify_redirect_uri(settings)
        if not redirect_uri:
            return _page(
                "Spotify unavailable",
                "The Spotify callback URL is not configured correctly.",
                success=False,
                status_code=503,
            )

        state = secrets.token_urlsafe(32)
        grant = await issue_spotify_oauth_state(
            state,
            user_id=str(session.user["id"]),
            redirect_uri=redirect_uri,
            collection=request.app.state.mongo.spotify_oauth_states,
        )
        if not grant.get("success"):
            return _page(
                "Spotify unavailable",
                "Starry could not start a secure Spotify connection. Please retry.",
                success=False,
                status_code=503,
            )

        query = urlencode(
            {
                "client_id": settings.spotify_client_id,
                "response_type": "code",
                "redirect_uri": redirect_uri,
                "scope": SPOTIFY_SCOPES,
                "state": state,
                "show_dialog": "true",
            }
        )
        response = RedirectResponse(f"{SPOTIFY_AUTHORIZE_URL}?{query}", status_code=303)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @router.get("/api/spotify/callback")
    async def spotify_callback(request: Request) -> HTMLResponse:
        state = request.query_params.get("state", "")
        try:
            grant = await consume_spotify_oauth_state(
                state,
                collection=request.app.state.mongo.spotify_oauth_states,
            )
        except Exception as exc:
            logger.error("Spotify OAuth state lookup failed (%s)", type(exc).__name__)
            return _page(
                "Connection unavailable",
                (
                    "Starry could not validate this Spotify connection. "
                    "Start again from the dashboard."
                ),
                success=False,
                status_code=503,
            )

        if grant is None:
            return _page(
                "Invalid connection",
                (
                    "This Spotify connection request expired or was already used. "
                    "Start again from Starry."
                ),
                success=False,
                status_code=400,
            )
        if request.query_params.get("error"):
            return _page(
                "Spotify authorization denied",
                (
                    "Spotify authorization was not completed. You can close this tab "
                    "and return to Starry."
                ),
                success=False,
                status_code=400,
            )

        code = request.query_params.get("code", "")
        redirect_uri = _spotify_redirect_uri(settings)
        if (
            not code
            or len(code) > 4096
            or not settings.spotify_client_secret
            or not redirect_uri
            or grant["redirectUri"] != redirect_uri
        ):
            return _page(
                "Invalid connection",
                "The Spotify callback did not match the request. Start again from Starry.",
                success=False,
                status_code=400,
            )

        credentials = base64.b64encode(
            f"{settings.spotify_client_id}:{settings.spotify_client_secret}".encode("utf-8")
        ).decode("ascii")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                token_response = await client.post(
                    SPOTIFY_TOKEN_URL,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": redirect_uri,
                    },
                    headers={
                        "Authorization": f"Basic {credentials}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
                if not token_response.is_success:
                    raise RuntimeError("Spotify token exchange was rejected.")
                token_data = token_response.json()
                if not isinstance(token_data, Mapping):
                    raise RuntimeError("Spotify token response was invalid.")
                access_token = token_data.get("access_token")
                refresh_token = token_data.get("refresh_token")
                expires_in = token_data.get("expires_in", 3600)
                if (
                    not isinstance(access_token, str)
                    or not access_token
                    or not isinstance(refresh_token, str)
                    or not refresh_token
                    or isinstance(expires_in, bool)
                    or not isinstance(expires_in, int)
                    or not 1 <= expires_in <= 86_400
                ):
                    raise RuntimeError("Spotify token response was incomplete.")

                profile_response = await client.get(
                    SPOTIFY_PROFILE_URL,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if not profile_response.is_success:
                    raise RuntimeError("Spotify profile request was rejected.")
                profile = profile_response.json()
                if not isinstance(profile, Mapping):
                    raise RuntimeError("Spotify profile response was invalid.")

            spotify_id = profile.get("id")
            if not isinstance(spotify_id, str) or not spotify_id:
                raise RuntimeError("Spotify profile did not contain an account ID.")
            display_name = profile.get("display_name")
            if not isinstance(display_name, str) or not display_name:
                display_name = spotify_id
            profile_urls = profile.get("external_urls")
            profile_url = (
                profile_urls.get("spotify")
                if isinstance(profile_urls, Mapping)
                else None
            )
            if not isinstance(profile_url, str):
                profile_url = f"https://open.spotify.com/user/{spotify_id}"
            images = profile.get("images")
            avatar_url = ""
            if isinstance(images, list) and images and isinstance(images[0], Mapping):
                image_candidate = images[0].get("url")
                if isinstance(image_candidate, str) and image_candidate.startswith("https://"):
                    avatar_url = image_candidate[:1000]

            encrypted_access = encrypt_oauth_secret(
                access_token,
                env=_encryption_env(settings),
            )
            encrypted_refresh = encrypt_oauth_secret(
                refresh_token,
                env=_encryption_env(settings),
            )
            if not encrypted_access or not encrypted_refresh:
                raise RuntimeError("Spotify tokens could not be encrypted.")

            user_id = grant["userId"]
            collection = request.app.state.mongo.user_spotify
            await collection.create_index([("userId", 1)], unique=True)
            now = datetime.now(UTC)
            await collection.update_one(
                {"userId": user_id},
                {
                    "$set": {
                        "spotifyId": spotify_id,
                        "displayName": display_name[:200],
                        "profileUrl": profile_url[:1000],
                        "avatarUrl": avatar_url,
                        "accessTokenEncrypted": encrypted_access,
                        "refreshTokenEncrypted": encrypted_refresh,
                        "tokenExpiresAt": now + timedelta(seconds=expires_in),
                        "updatedAt": now,
                    },
                    "$setOnInsert": {
                        "userId": user_id,
                        "savedPlaylists": [],
                        "createdAt": now,
                    },
                    "$unset": {
                        "accessToken": "",
                        "refreshToken": "",
                    },
                },
                upsert=True,
            )
        except (httpx.HTTPError, ValueError, TypeError, RuntimeError) as exc:
            logger.warning("Spotify OAuth callback failed (%s)", type(exc).__name__)
            return _page(
                "Spotify connection failed",
                "Starry could not finish linking your Spotify account. Please try again.",
                success=False,
                status_code=502,
            )
        except Exception as exc:
            logger.error("Spotify account persistence failed (%s)", type(exc).__name__)
            return _page(
                "Spotify connection failed",
                "Starry could not securely save your Spotify connection. Please try again.",
                success=False,
                status_code=500,
            )

        return _page(
            "Spotify connected",
            f"Connected as {display_name}. You can close this tab and return to Starry.",
            success=True,
            status_code=200,
        )

    return router

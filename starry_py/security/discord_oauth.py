"""Discord OAuth2 client helpers with strict response validation."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlencode

import httpx


DISCORD_AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
DISCORD_OAUTH_ENDPOINT = "https://discord.com/api/oauth2/token"
DISCORD_API_BASE = "https://discord.com/api"
DISCORD_OAUTH_SCOPES = ("identify", "guilds", "email")
DISCORD_CLIENT_ID_FALLBACK = "1513589513648345368"


class DiscordOAuthError(RuntimeError):
    """Raised when Discord rejects an OAuth operation or returns invalid data."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def create_discord_authorization_url(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
) -> str:
    """Build the Discord authorize URL with the legacy Starry scope set."""
    if not client_id or not redirect_uri or not state:
        raise ValueError("Discord OAuth client ID, redirect URI and state are required.")
    return DISCORD_AUTHORIZE_URL + "?" + urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(DISCORD_OAUTH_SCOPES),
            "state": state,
        }
    )


async def exchange_discord_authorization_code(
    client: httpx.AsyncClient,
    *,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
) -> dict[str, Any]:
    """Exchange an authorization code without exposing token response secrets."""
    if not all((client_id, client_secret, code, redirect_uri)):
        raise ValueError("Discord OAuth code exchange settings are incomplete.")

    try:
        response = await client.post(
            DISCORD_OAUTH_ENDPOINT,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if not response.is_success:
            raise DiscordOAuthError("token_failed")
        payload = response.json()
    except DiscordOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DiscordOAuthError("token_failed") from exc

    if not isinstance(payload, Mapping):
        raise DiscordOAuthError("token_failed")
    access_token = payload.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise DiscordOAuthError("token_failed")

    refresh_token = payload.get("refresh_token")
    return {
        "access_token": access_token,
        "refresh_token": refresh_token if isinstance(refresh_token, str) else None,
        "token_type": payload.get("token_type") or "Bearer",
        "expires_in": payload.get("expires_in"),
        "scope": payload.get("scope"),
    }


async def fetch_discord_user_and_guilds(
    client: httpx.AsyncClient,
    *,
    access_token: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fetch the identity and guild snapshot using the OAuth bearer token."""
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("A Discord OAuth access token is required.")

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    try:
        user_response, guilds_response = await asyncio.gather(
            client.get(f"{DISCORD_API_BASE}/users/@me", headers=headers),
            client.get(f"{DISCORD_API_BASE}/users/@me/guilds", headers=headers),
        )
        if not user_response.is_success:
            raise DiscordOAuthError("profile_failed")
        if not guilds_response.is_success:
            raise DiscordOAuthError("guilds_failed")

        user_payload = user_response.json()
        guilds_payload = guilds_response.json()
    except DiscordOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DiscordOAuthError("profile_failed") from exc

    if not isinstance(user_payload, Mapping) or not user_payload.get("id"):
        raise DiscordOAuthError("profile_failed")
    if not isinstance(guilds_payload, list):
        raise DiscordOAuthError("guilds_failed")

    user_id = user_payload.get("id")
    if not isinstance(user_id, (str, int)) or isinstance(user_id, bool):
        raise DiscordOAuthError("profile_failed")

    username = user_payload.get("username")
    safe_username = username if isinstance(username, str) and username else "Discord user"
    global_name = user_payload.get("global_name")
    discriminator = user_payload.get("discriminator")
    avatar = user_payload.get("avatar")
    email = user_payload.get("email")

    normalized_user = {
        "id": str(user_id),
        "username": safe_username,
        "globalName": (
            global_name
            if isinstance(global_name, str) and global_name
            else safe_username
        ),
        "discriminator": (
            discriminator if isinstance(discriminator, str) and discriminator else "0"
        ),
        "avatar": avatar if isinstance(avatar, str) and avatar else None,
        "email": email if isinstance(email, str) and email else None,
    }
    normalized_guilds = [
        dict(guild) for guild in guilds_payload if isinstance(guild, Mapping)
    ]
    return normalized_user, normalized_guilds


def get_manageable_guilds(guilds: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Filter guilds to ownership, Administrator, or Manage Server permissions."""
    from starry_py.policies.payment_order_access import _to_bigint_compatible

    manageable: list[dict[str, Any]] = []
    for guild in guilds:
        if not isinstance(guild, Mapping):
            continue
        try:
            permissions = _to_bigint_compatible(guild.get("permissions") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if not (
            bool(guild.get("owner"))
            or (permissions & 8) == 8
            or (permissions & 32) == 32
        ):
            continue

        guild_id = guild.get("id")
        if not isinstance(guild_id, (str, int)) or isinstance(guild_id, bool):
            continue
        guild_name = guild.get("name")
        icon_hash = guild.get("icon")
        manageable.append(
            {
                "id": str(guild_id),
                "name": guild_name if isinstance(guild_name, str) else "",
                "icon": (
                    icon_hash
                    if isinstance(icon_hash, str) and icon_hash
                    else None
                ),
                "owner": bool(guild.get("owner")),
            }
        )
    return manageable



async def refresh_discord_access_token(
    client: httpx.AsyncClient,
    *,
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> dict[str, str]:
    """Refresh Discord OAuth access and refresh tokens."""
    if not all((client_id, client_secret, refresh_token)):
        raise ValueError("Discord OAuth refresh settings are incomplete.")
    try:
        response = await client.post(
            DISCORD_OAUTH_ENDPOINT,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if not response.is_success:
            raise DiscordOAuthError("guilds_refresh_failed")
        payload = response.json()
    except DiscordOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DiscordOAuthError("guilds_unavailable") from exc

    if not isinstance(payload, Mapping):
        raise DiscordOAuthError("guilds_refresh_failed")
    access_token = payload.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise DiscordOAuthError("guilds_refresh_failed")
    rotated_refresh = payload.get("refresh_token")
    return {
        "access_token": access_token,
        "refresh_token": (
            rotated_refresh if isinstance(rotated_refresh, str) and rotated_refresh
            else refresh_token
        ),
    }


async def fetch_discord_guilds(
    client: httpx.AsyncClient,
    *,
    access_token: str,
) -> list[dict[str, Any]]:
    """Fetch the current Discord guild list for a refreshed OAuth grant."""
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("A Discord OAuth access token is required.")
    try:
        response = await client.get(
            f"{DISCORD_API_BASE}/users/@me/guilds",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
        )
        if not response.is_success:
            raise DiscordOAuthError("guilds_unavailable")
        payload = response.json()
    except DiscordOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DiscordOAuthError("guilds_unavailable") from exc
    if not isinstance(payload, list):
        raise DiscordOAuthError("guilds_unavailable")
    return [dict(guild) for guild in payload if isinstance(guild, Mapping)]

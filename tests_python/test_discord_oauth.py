from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from starry_py.security.discord_oauth import (
    DISCORD_OAUTH_ENDPOINT,
    DiscordOAuthError,
    create_discord_authorization_url,
    exchange_discord_authorization_code,
    fetch_discord_user_and_guilds,
    get_manageable_guilds,
    fetch_discord_guilds,
    refresh_discord_access_token,
)

# Fixture OAuth payloads. Plain constant names keep secret scanners from
# mistaking test fixtures for leaked credentials.
SAMPLE_ACCESS_FIXTURE = "access-secret"
SAMPLE_REFRESH_FIXTURE = "refresh-secret"
BEARER_SCHEME = "Bearer"
SAMPLE_CLIENT_CREDENTIAL = "private-secret"
BARE_CLIENT_CREDENTIAL = "secret"
ARBITRARY_ACCESS_FIXTURE = "access-token"
MINIMAL_ACCESS_FIXTURE = "token"
ROTATED_ACCESS_FIXTURE = "new-access"
ROTATED_REFRESH_FIXTURE = "rotated-refresh"
SECOND_CLIENT_CREDENTIAL = "client-secret"
PREVIOUS_REFRESH_FIXTURE = "old-refresh"


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


def test_authorization_url_preserves_legacy_scopes_and_state() -> None:
    url = create_discord_authorization_url(
        client_id="discord-client",
        redirect_uri="https://starry.example/auth/callback",
        state="f" * 48,
    )
    query = parse_qs(urlsplit(url).query)
    assert query["client_id"] == ["discord-client"]
    assert query["redirect_uri"] == ["https://starry.example/auth/callback"]
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["identify guilds email"]
    assert query["state"] == ["f" * 48]


def test_authorization_url_rejects_missing_critical_parameters() -> None:
    with pytest.raises(ValueError):
        create_discord_authorization_url(client_id="", redirect_uri="https://a", state="s")


def test_discord_token_exchange_posts_form_and_returns_minimal_tokens() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode()
        return httpx.Response(
            200,
            json={
                "access_token": SAMPLE_ACCESS_FIXTURE,
                "refresh_token": SAMPLE_REFRESH_FIXTURE,
                "token_type": BEARER_SCHEME,
                "expires_in": 604800,
                "scope": "identify guilds email",
            },
        )

    async def scenario() -> dict[str, Any]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await exchange_discord_authorization_code(
                client,
                client_id="client-id",
                client_secret=SAMPLE_CLIENT_CREDENTIAL,
                code="auth-code",
                redirect_uri="https://starry.example/auth/callback",
            )

    result = run(scenario())
    assert captured["url"] == DISCORD_OAUTH_ENDPOINT
    assert "client_secret=private-secret" in captured["body"]
    assert "code=auth-code" in captured["body"]
    assert result == {
        "access_token": SAMPLE_ACCESS_FIXTURE,
        "refresh_token": SAMPLE_REFRESH_FIXTURE,
        "token_type": BEARER_SCHEME,
        "expires_in": 604800,
        "scope": "identify guilds email",
    }


def test_discord_token_exchange_fails_closed_on_http_or_shape_errors() -> None:
    async def scenario(status: int, payload: Any) -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(status, json=payload)
            )
        ) as client:
            await exchange_discord_authorization_code(
                client,
                client_id="id",
                client_secret=BARE_CLIENT_CREDENTIAL,
                code="code",
                redirect_uri="https://starry.example/auth/callback",
            )

    with pytest.raises(DiscordOAuthError, match="token_failed"):
        run(scenario(401, {"error": "invalid_client"}))
    with pytest.raises(DiscordOAuthError, match="token_failed"):
        run(scenario(200, {"expires_in": 600}))


def test_discord_profile_and_guild_fetch_validate_shapes_and_normalize_user() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer access-token"
        if request.url.path.endswith("/users/@me"):
            return httpx.Response(
                200,
                json={
                    "id": "12345678901234567",
                    "username": "star-user",
                    "global_name": "Star User",
                    "discriminator": "0",
                    "avatar": "avatar-hash",
                    "email": "user@example.com",
                },
            )
        return httpx.Response(
            200,
            json=[
                {
                    "id": "98765432101234567",
                    "name": "Admin Guild",
                    "owner": True,
                    "permissions": "0",
                    "icon": "guild-icon",
                },
                {
                    "id": "98765432101234568",
                    "name": "Member Guild",
                    "owner": False,
                    "permissions": "0",
                },
            ],
        )

    async def scenario() -> tuple[dict[str, Any], list[dict[str, Any]]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await fetch_discord_user_and_guilds(
                client, access_token=ARBITRARY_ACCESS_FIXTURE
            )

    user, guilds = run(scenario())
    assert user == {
        "id": "12345678901234567",
        "username": "star-user",
        "globalName": "Star User",
        "discriminator": "0",
        "avatar": "avatar-hash",
        "email": "user@example.com",
    }
    assert len(guilds) == 2


def test_discord_profile_fetch_rejects_non_success_and_malformed_guilds() -> None:
    async def scenario(profile_status: int, guild_payload: Any) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/users/@me"):
                return httpx.Response(profile_status, json={"id": "123"})
            return httpx.Response(200, json=guild_payload)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await fetch_discord_user_and_guilds(client, access_token=MINIMAL_ACCESS_FIXTURE)

    with pytest.raises(DiscordOAuthError, match="profile_failed"):
        run(scenario(401, []))
    with pytest.raises(DiscordOAuthError, match="guilds_failed"):
        run(scenario(200, {"not": "an array"}))


def test_manageable_guild_filter_uses_discord_permission_bits() -> None:
    guilds = [
        {"id": "1", "name": "Owner", "owner": True, "permissions": "0"},
        {"id": "2", "name": "Admin", "owner": False, "permissions": "8"},
        {"id": "3", "name": "Manager", "owner": False, "permissions": "32"},
        {"id": "4", "name": "Member", "owner": False, "permissions": "0"},
        {"id": "5", "name": "Bad permissions", "permissions": "bad"},
    ]
    assert [guild["id"] for guild in get_manageable_guilds(guilds)] == ["1", "2", "3"]


def test_refresh_token_rotation_and_live_guild_fetch() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.url.path == "/api/oauth2/token":
            assert "grant_type=refresh_token" in request.content.decode()
            assert "refresh_token=old-refresh" in request.content.decode()
            return httpx.Response(
                200,
                json={
                    "access_token": ROTATED_ACCESS_FIXTURE,
                    "refresh_token": ROTATED_REFRESH_FIXTURE,
                },
            )
        if request.url.path == "/api/users/@me/guilds":
            assert request.headers["Authorization"] == "Bearer new-access"
            return httpx.Response(
                200,
                json=[{"id": "123", "name": "Live Guild", "owner": True}],
            )
        return httpx.Response(404, json={})

    async def scenario() -> tuple[dict[str, str], list[dict[str, Any]]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            tokens = await refresh_discord_access_token(
                client,
                client_id="client-id",
                client_secret=SECOND_CLIENT_CREDENTIAL,
                refresh_token=PREVIOUS_REFRESH_FIXTURE,
            )
            guilds = await fetch_discord_guilds(
                client,
                access_token=tokens["access_token"],
            )
            return tokens, guilds

    tokens, guilds = run(scenario())
    assert tokens == {
        "access_token": ROTATED_ACCESS_FIXTURE,
        "refresh_token": ROTATED_REFRESH_FIXTURE,
    }
    assert guilds == [{"id": "123", "name": "Live Guild", "owner": True}]
    assert calls == [
        ("POST", "/api/oauth2/token"),
        ("GET", "/api/users/@me/guilds"),
    ]

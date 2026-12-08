from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


DISCORD_USER_ID = "76543210987654321"
# Fixture Spotify grant values, referenced through plain-named constants so
# secret scanners do not mistake test fixtures for leaked credentials.
SAMPLE_ACCESS_VALUE = "spotify-access-token-secret"
SAMPLE_REFRESH_VALUE = "spotify-refresh-token-secret"
SAMPLE_DISCORD_CREDENTIAL = "discord-client-secret"
SAMPLE_SPOTIFY_CREDENTIAL = "spotify-client-secret"


class FakeSpotifyStateCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, Any]]] = []

    async def create_index(
        self,
        keys: list[tuple[str, int]],
        **kwargs: Any,
    ) -> None:
        self.indexes.append((keys, kwargs))

    async def insert_one(self, document: dict[str, Any]) -> None:
        for keys, options in self.indexes:
            if not options.get("unique"):
                continue
            key = keys[0][0]
            if any(row.get(key) == document.get(key) for row in self.rows):
                raise type("DuplicateKey", (Exception,), {"code": 11000})()
        self.rows.append(dict(document))

    async def find_one_and_delete(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for index, row in enumerate(self.rows):
            if (
                row.get("stateHash") == query["stateHash"]
                and row.get("expiresAt") > query["expiresAt"]["$gt"]
            ):
                return self.rows.pop(index)
        return None


class FakeSpotifyUserCollection:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, Any]]] = []

    async def create_index(
        self,
        keys: list[tuple[str, int]],
        **kwargs: Any,
    ) -> None:
        self.indexes.append((keys, kwargs))

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        *,
        upsert: bool = False,
    ) -> None:
        user_id = query["userId"]
        record = dict(self.rows.get(user_id, {}))
        for key, value in update.get("$setOnInsert", {}).items():
            record.setdefault(key, value)
        record.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            record.pop(key, None)
        self.rows[user_id] = record


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


class FakeSessionService:
    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": DISCORD_USER_ID, "username": "discord-user"},
            guilds=[],
        )


class FakeResponse:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeSpotifyHttpClient:
    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, Any]]] = []

    async def __aenter__(self) -> FakeSpotifyHttpClient:
        return self

    async def __aexit__(self, *_args: Any) -> None:
        return None

    async def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.requests.append((url, kwargs))
        assert url == "https://accounts.spotify.com/api/token"
        assert kwargs["data"]["grant_type"] == "authorization_code"
        assert kwargs["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
        return FakeResponse(
            {
                "access_token": SAMPLE_ACCESS_VALUE,
                "refresh_token": SAMPLE_REFRESH_VALUE,
                "expires_in": 3600,
            }
        )

    async def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.requests.append((url, kwargs))
        assert url == "https://api.spotify.com/v1/me"
        assert kwargs["headers"]["Authorization"] == f"Bearer {SAMPLE_ACCESS_VALUE}"
        return FakeResponse(
            {
                "id": "spotify-user-123",
                "display_name": "<script>alert(1)</script>",
                "external_urls": {"spotify": "https://open.spotify.com/user/spotify-user-123"},
                "images": [{"url": "https://images.example/spotify-avatar.png"}],
            }
        )


def _client(
    tmp_path: Path,
) -> tuple[TestClient, FakeSpotifyStateCollection, FakeSpotifyUserCollection]:
    states = FakeSpotifyStateCollection()
    users = FakeSpotifyUserCollection()
    application = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
                "CLIENT_SECRET": SAMPLE_DISCORD_CREDENTIAL,
                "SESSION_ENCRYPTION_KEY": "shared-session-encryption-secret",
                "SPOTIFY_CLIENT_ID": "spotify-client-id",
                "SPOTIFY_CLIENT_SECRET": SAMPLE_SPOTIFY_CREDENTIAL,
                "SPOTIFY_REDIRECT_URI": "https://starry.example/api/spotify/callback",
            }
        )
    )
    client = TestClient(application, follow_redirects=False)
    client.__enter__()
    application.state.mongo = FakeMongo(
        spotify_oauth_states=states,
        user_spotify=users,
    )
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService()
    return client, states, users


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_spotify_login_requires_discord_session_and_userid_query_is_not_trusted(
    tmp_path: Path,
) -> None:
    client, states, _ = _client(tmp_path)
    try:
        response = client.get(
            "/api/spotify/login?userId=12345678901234567",
        )
        assert response.status_code == 401
        assert states.rows == []
    finally:
        client.__exit__(None, None, None)


def test_spotify_oauth_binds_user_state_encrypts_tokens_and_rejects_replay(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    client, states, users = _client(tmp_path)
    http_client = FakeSpotifyHttpClient()
    monkeypatch.setattr(
        "starry_py.web.spotify_routes.httpx.AsyncClient",
        lambda **_kwargs: http_client,
    )
    try:
        start = client.get("/api/spotify/login", headers=_headers())
        assert start.status_code == 303
        authorize_url = urlsplit(start.headers["location"])
        assert authorize_url.scheme == "https"
        assert authorize_url.netloc == "accounts.spotify.com"
        query = parse_qs(authorize_url.query)
        state = query["state"][0]
        assert query["client_id"] == ["spotify-client-id"]
        assert "playlist-read-private" in query["scope"][0]
        assert "streaming" not in query["scope"][0]
        assert len(states.rows) == 1
        assert states.rows[0]["userId"] == DISCORD_USER_ID
        assert state not in repr(states.rows)

        callback = client.get(
            "/api/spotify/callback",
            params={"code": "spotify-authorization-code", "state": state},
        )
        assert callback.status_code == 200
        assert "Spotify connected" in callback.text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in callback.text
        assert "<script>alert(1)</script>" not in callback.text
        assert states.rows == []

        stored = users.rows[DISCORD_USER_ID]
        assert stored["spotifyId"] == "spotify-user-123"
        assert stored["displayName"] == "<script>alert(1)</script>"
        assert stored["accessTokenEncrypted"].startswith("v1:")
        assert stored["refreshTokenEncrypted"].startswith("v1:")
        assert SAMPLE_ACCESS_VALUE not in repr(stored)
        assert SAMPLE_REFRESH_VALUE not in repr(stored)
        assert "accessToken" not in stored
        assert "refreshToken" not in stored
        assert "spotify-user-123" in stored["profileUrl"]
        assert isinstance(stored["tokenExpiresAt"], datetime)
        assert len(http_client.requests) == 2

        replay = client.get(
            "/api/spotify/callback",
            params={"code": "spotify-authorization-code", "state": state},
        )
        assert replay.status_code == 400
        assert users.rows[DISCORD_USER_ID]["spotifyId"] == "spotify-user-123"
    finally:
        client.__exit__(None, None, None)


def test_spotify_redirect_uri_must_match_render_public_host(tmp_path: Path) -> None:
    application = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
                "SPOTIFY_CLIENT_ID": "spotify-client-id",
                "SPOTIFY_CLIENT_SECRET": SAMPLE_SPOTIFY_CREDENTIAL,
                "SPOTIFY_REDIRECT_URI": "https://attacker.example/api/spotify/callback",
            }
        )
    )
    with TestClient(application) as client:
        response = client.get("/api/spotify/login")
    assert response.status_code == 503

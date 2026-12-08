from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings
from starry_py.security.oauth import hash_oauth_state

# Fixture OAuth values for the fake Discord token endpoint. Referenced through
# plain-named constants so secret scanners do not mistake fixtures for leaks.
SAMPLE_CLIENT_CREDENTIAL = "test-discord-client-secret"
ROTATED_ACCESS_FIXTURE = "refreshed-access-token"
ROTATED_REFRESH_FIXTURE = "rotated-refresh-token"
PRIMARY_ACCESS_FIXTURE = "test-access-token"
PRIMARY_REFRESH_FIXTURE = "test-refresh-token"
BEARER_SCHEME = "Bearer"


class MemoryCollection:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, Any]]] = []

    async def create_index(self, keys: list[tuple[str, int]], **options: Any) -> None:
        self.indexes.append((keys, options))

    async def insert_one(self, document: Any) -> None:
        for keys, options in self.indexes:
            if not options.get("unique"):
                continue
            field = keys[0][0]
            if any(record.get(field) == document.get(field) for record in self.records):
                raise type("DuplicateKey", (Exception,), {"code": 11000})()
        self.records.append(dict(document))

    async def find_one_and_delete(self, query: Any) -> dict[str, Any] | None:
        field = next(key for key in query if key != "expiresAt")
        expected = query[field]
        expiry = query["expiresAt"]["$gt"]
        for index, record in enumerate(self.records):
            if record.get(field) == expected and record.get("expiresAt") > expiry:
                return self.records.pop(index)
        return None

    async def find_one(self, query: Any) -> dict[str, Any] | None:
        field = next(key for key in query if key != "expiresAt")
        expected = query[field]
        expiry = query["expiresAt"]["$gt"]
        for record in self.records:
            if record.get(field) == expected and record.get("expiresAt") > expiry:
                return dict(record)
        return None

    async def update_one(self, query: Any, update: Any) -> Any:
        field = next(key for key in query if key != "expiresAt")
        expected = query[field]
        expiry = query["expiresAt"]["$gt"]
        for record in self.records:
            if record.get(field) == expected and record.get("expiresAt") > expiry:
                record.update(update["$set"])
                return type("UpdateResult", (), {"matched_count": 1})()
        return type("UpdateResult", (), {"matched_count": 0})()

    async def delete_one(self, query: Any) -> Any:
        field, expected = next(iter(query.items()))
        for index, record in enumerate(self.records):
            if record.get(field) == expected:
                self.records.pop(index)
                return type("DeleteResult", (), {"deleted_count": 1})()
        return type("DeleteResult", (), {"deleted_count": 0})()


class FakeMongoRuntime:
    def __init__(self) -> None:
        self.oauth_sessions = MemoryCollection()
        self.oauth_login_grants = MemoryCollection()
        self.oauth_login_handoffs = MemoryCollection()
        self.turnstile_token_receipts = MemoryCollection()
        self.closed = False

    async def close(self) -> None:
        self.closed = True


def test_discord_oauth_callback_exchange_user_and_logout_round_trip(
    tmp_path: Any,
    monkeypatch: Any,
) -> None:
    runtime = FakeMongoRuntime()
    state = "a" * 48
    now = datetime.now(UTC)
    runtime.oauth_login_grants.records.append(
        {
            "stateHash": hash_oauth_state(state),
            "expiresAt": now + timedelta(minutes=9),
        }
    )

    settings = Settings.from_env(
        {
            "PORT": "10000",
            "STARRY_PUBLIC_DIR": str(tmp_path),
            "STARRY_ENABLE_MONGO": "true",
            "MONGO_URI": "mongodb://user:pass@db.example/starry",
            "PUBLIC_BASE_URL": "https://starry.example",
            "DISCORD_CLIENT_ID": "1513589513648345368",
            "CLIENT_SECRET": SAMPLE_CLIENT_CREDENTIAL,
            "DISCORD_REDIRECT_URI": "https://starry.example/auth/callback",
            "SESSION_ENCRYPTION_KEY": "test-session-encryption-secret",
        }
    )

    async def fake_mongo_connect(
        uri: str,
        *,
        database_name: str | None = None,
    ) -> FakeMongoRuntime:
        assert uri == "mongodb://user:pass@db.example/starry"
        assert database_name is None
        return runtime

    original_async_client = httpx.AsyncClient

    def discord_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/oauth2/token":
            assert request.method == "POST"
            if b"grant_type=refresh_token" in request.content:
                return httpx.Response(
                    200,
                    json={
                        "access_token": ROTATED_ACCESS_FIXTURE,
                        "refresh_token": ROTATED_REFRESH_FIXTURE,
                    },
                )
            assert b"grant_type=authorization_code" in request.content
            assert b"redirect_uri=https%3A%2F%2Fstarry.example%2Fauth%2Fcallback" in request.content
            return httpx.Response(
                200,
                json={
                    "access_token": PRIMARY_ACCESS_FIXTURE,
                    "refresh_token": PRIMARY_REFRESH_FIXTURE,
                    "token_type": BEARER_SCHEME,
                    "expires_in": 604800,
                    "scope": "identify guilds email",
                },
            )
        if request.url.path == "/api/users/@me":
            assert request.headers["Authorization"] == f"{BEARER_SCHEME} {PRIMARY_ACCESS_FIXTURE}"
            return httpx.Response(
                200,
                json={
                    "id": "12345678901234567",
                    "username": "starry-user",
                    "global_name": "Starry User",
                    "discriminator": "0",
                    "avatar": "avatar-hash",
                    "email": "starry@example.com",
                },
            )
        if request.url.path == "/api/users/@me/guilds":
            assert request.headers["Authorization"] in {
                "Bearer test-access-token",
                "Bearer refreshed-access-token",
            }
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "98765432101234567",
                        "name": "Starry Test Guild",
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
        return httpx.Response(404, json={"message": "Not found"})

    def fake_async_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return original_async_client(
            *args,
            transport=httpx.MockTransport(discord_handler),
            **kwargs,
        )

    monkeypatch.setattr("starry_py.app.MongoRuntime.connect", fake_mongo_connect)
    monkeypatch.setattr("starry_py.web.auth_routes.httpx.AsyncClient", fake_async_client)

    with TestClient(create_app(settings), follow_redirects=False) as client:
        callback = client.get(
            "/auth/callback",
            params={"code": "test-authorization-code", "state": state},
            cookies={"starry_oauth_state": state},
        )

        assert callback.status_code == 303
        assert callback.headers["cache-control"] == "no-store"
        assert "starry_oauth_state=" in callback.headers.get("set-cookie", "")
        assert "Max-Age=0" in callback.headers.get("set-cookie", "")
        fragment = urlsplit(callback.headers["location"]).fragment
        handoff_code = parse_qs(fragment)["handoff"][0]
        assert len(handoff_code) == 64
        assert "/dashboard.html#handoff=" in callback.headers["location"]

        stored_session_document = runtime.oauth_sessions.records[0]
        assert "tokenHash" in stored_session_document
        assert "test-access-token" not in repr(stored_session_document)
        assert "test-refresh-token" not in repr(stored_session_document)

        handoff_response = client.post("/auth/exchange", json={"code": handoff_code})
        assert handoff_response.status_code == 200
        payload = handoff_response.json()
        assert payload["success"] is True
        session_token = payload["sessionToken"]
        assert len(session_token) == 64
        assert session_token not in repr(runtime.oauth_sessions.records)

        replay = client.post("/auth/exchange", json={"code": handoff_code})
        assert replay.status_code == 401

        guild_response = client.get(
            "/api/guilds",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert guild_response.status_code == 200
        guild_payload = guild_response.json()
        assert guild_payload["success"] is True
        assert [guild["id"] for guild in guild_payload["guilds"]] == [
            "98765432101234567"
        ]
        assert guild_payload["guilds"][0]["botInGuild"] is False
        assert "guild_id=98765432101234567" in guild_payload["guilds"][0]["inviteUrl"]

        user_response = client.get(
            "/auth/user",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert user_response.status_code == 200
        user_payload = user_response.json()
        assert user_payload["authenticated"] is True
        assert user_payload["user"]["id"] == "12345678901234567"
        assert user_payload["user"]["globalName"] == "Starry User"
        assert [guild["id"] for guild in user_payload["guilds"]] == [
            "98765432101234567"
        ]

        logout = client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert logout.status_code == 200
        assert logout.json()["success"] is True

        expired_session = client.get(
            "/auth/user",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert expired_session.status_code == 401

    assert runtime.closed is True

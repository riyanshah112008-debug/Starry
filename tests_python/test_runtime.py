from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from starry.app import create_app
from starry.config import ConfigurationError, Settings

# Fixture bot credentials, referenced through plain-named constants so secret
# scanners do not mistake test fixtures for leaked credentials.
PRIVATE_BOT_CREDENTIAL = "private-token-value"
SAMPLE_BOT_CREDENTIAL = "test-token"


def make_settings(tmp_path: Path, **overrides: str) -> Settings:
    values = {
        "PORT": "10000",
        "DEFAULT_PREFIX": ",",
        "STARRY_PUBLIC_DIR": str(tmp_path),
        **overrides,
    }
    return Settings.from_env(values)


def test_health_endpoint_does_not_disclose_secrets(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, DISCORD_TOKEN=PRIVATE_BOT_CREDENTIAL)
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    # Node-parity readiness payload: token present, gateway not started yet,
    # still inside the boot grace window.
    assert payload["status"] == "starting"
    assert payload["runtime"] == "python"
    assert payload["bot"] == "not_ready"
    assert payload["mongo"] == "disconnected"
    assert "discord_bot" not in payload
    assert "private-token-value" not in response.text


def test_ping_alias_and_readiness(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        assert client.get("/ping").status_code == 200
        assert client.get("/ready").json() == {"status": "ready", "runtime": "python"}


def test_bot_is_not_started_without_explicit_opt_in(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, DISCORD_TOKEN=SAMPLE_BOT_CREDENTIAL)
    with TestClient(create_app(settings)) as client:
        payload = client.get("/health").json()
        assert payload["bot"] == "not_ready"
        # /api/status mirrors the Node diagnostics shape.
        status = client.get("/api/status").json()
        assert status["bot"] is None
        assert status["botId"] is None
        # Node /api/status: online | booting | error | waiting_for_token —
        # it does not consider the boot-grace "starting" state /health uses.
        assert status["status"] == "waiting_for_token"


def test_enable_bot_requires_token(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, STARRY_ENABLE_DISCORD_BOT="true")
    try:
        with TestClient(create_app(settings)):
            raise AssertionError("application startup should reject missing bot token")
    except RuntimeError as exc:
        assert "no Discord token" in str(exc)


def test_invalid_port_is_rejected() -> None:
    try:
        Settings.from_env({"PORT": "70000"})
        raise AssertionError("invalid port should be rejected")
    except ConfigurationError as exc:
        assert "PORT" in str(exc)


def test_invalid_boolean_is_rejected() -> None:
    try:
        Settings.from_env({"STARRY_ENABLE_DISCORD_BOT": "sometimes"})
        raise AssertionError("invalid boolean should be rejected")
    except ConfigurationError as exc:
        assert "Boolean" in str(exc)



def test_enable_mongo_requires_connection_uri(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, STARRY_ENABLE_MONGO="true")
    try:
        with TestClient(create_app(settings)):
            raise AssertionError("application startup should reject missing Mongo URI")
    except RuntimeError as exc:
        assert "MONGO_URI" in str(exc)


def test_mongo_runtime_lifecycle_is_explicitly_opt_in(
    tmp_path: Path, monkeypatch: Any
) -> None:
    class FakeMongoRuntime:
        closed = False
        oauth_sessions = object()

        async def close(self) -> None:
            self.closed = True

    fake_runtime = FakeMongoRuntime()
    seen: dict[str, Any] = {}

    async def fake_connect(uri: str, *, database_name: str | None = None) -> FakeMongoRuntime:
        seen["uri"] = uri
        seen["database_name"] = database_name
        return fake_runtime

    monkeypatch.setattr("starry.app.MongoRuntime.connect", fake_connect)
    settings = make_settings(
        tmp_path,
        STARRY_ENABLE_MONGO="true",
        MONGO_URI="mongodb://user:secret@db.example/starry",
        STARRY_MONGO_DATABASE="starry",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json()["mongo"] == "connected"

    assert seen == {
        "uri": "mongodb://user:secret@db.example/starry",
        "database_name": "starry",
    }
    assert fake_runtime.closed is True

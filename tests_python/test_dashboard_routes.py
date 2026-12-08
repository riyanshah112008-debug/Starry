from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.selected_limit = 0

    def sort(self, field: str, direction: int) -> FakeCursor:
        self.rows.sort(
            key=lambda row: row.get(field) or datetime.min.replace(tzinfo=UTC),
            reverse=direction < 0,
        )
        return self

    def limit(self, amount: int) -> FakeCursor:
        self.selected_limit = amount
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        amount = self.selected_limit or length or len(self.rows)
        return self.rows[:amount]


class FakeAuditCollection:
    def __init__(self) -> None:
        self.rows = [
            {
                "_id": "event-guild-one",
                "guildId": "12345678901234567",
                "actorId": "76543210987654321",
                "action": "welcome.update",
                "summary": "Changed welcome text",
                "changes": {"token": "private-token", "color": "#fff"},
                "createdAt": datetime(2026, 12, 4, 12, 0, tzinfo=UTC),
            },
            {
                "_id": "event-guild-two",
                "guildId": "99999999999999999",
                "actorId": "76543210987654321",
                "action": "welcome.update",
                "summary": "Different guild event",
                "createdAt": datetime(2026, 12, 4, 12, 1, tzinfo=UTC),
            },
        ]
        self.last_query: dict[str, Any] | None = None

    def find(self, query: dict[str, Any]) -> FakeCursor:
        self.last_query = query
        filtered = [
            row
            for row in self.rows
            if all(row.get(key) == value for key, value in query.items())
        ]
        return FakeCursor(filtered)


class FakeSessionService:
    def __init__(self, guilds: list[dict[str, Any]]) -> None:
        self.guilds = guilds

    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": "76543210987654321", "username": "dashboard-admin"},
            guilds=self.guilds,
        )


def _settings(tmp_path: Path) -> Settings:
    return Settings.from_env(
        {
            "PORT": "10000",
            "STARRY_PUBLIC_DIR": str(tmp_path),
            "PUBLIC_BASE_URL": "https://starry.example",
        }
    )


def _ready_client(
    tmp_path: Path,
    guilds: list[dict[str, Any]],
) -> tuple[TestClient, FakeAuditCollection]:
    application = create_app(_settings(tmp_path))
    audit_collection = FakeAuditCollection()
    client = TestClient(application)
    client.__enter__()
    application.state.mongo = SimpleNamespace(audit_events=audit_collection)
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService(guilds)
    return client, audit_collection


def test_audit_route_requires_authenticated_dashboard_session(tmp_path: Path) -> None:
    client, _ = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    try:
        response = client.get("/api/guild/12345678901234567/audit")
        assert response.status_code == 401
        assert response.json()["success"] is False
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_audit_route_denies_members_without_manage_permissions(tmp_path: Path) -> None:
    client, _ = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "0"}],
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567/audit",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 403
        assert response.json()["success"] is False
    finally:
        client.__exit__(None, None, None)


def test_audit_route_is_guild_scoped_and_redacts_secrets(tmp_path: Path) -> None:
    client, collection = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "32"}],
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567/audit?limit=500&action=welcome.update",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        payload = response.json()
        assert payload["success"] is True
        assert len(payload["entries"]) == 1
        entry = payload["entries"][0]
        assert entry["id"] == "event-guild-one"
        assert entry["guildId"] == "12345678901234567"
        assert entry["changes"] == {"token": "[redacted]", "color": "#fff"}
        assert "private-token" not in response.text
        assert "event-guild-two" not in response.text
        assert collection.last_query == {
            "guildId": "12345678901234567",
            "action": "welcome.update",
        }
    finally:
        client.__exit__(None, None, None)


def test_audit_route_rejects_malformed_guild_ids(tmp_path: Path) -> None:
    client, _ = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    try:
        response = client.get(
            "/api/guild/not-a-discord-id/audit",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 400
    finally:
        client.__exit__(None, None, None)

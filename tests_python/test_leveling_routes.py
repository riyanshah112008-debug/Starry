from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


GUILD_ID = "12345678901234567"


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = list(documents)
        self.limit_value = 0

    def sort(self, field: str, direction: int) -> FakeCursor:
        self.documents.sort(
            key=lambda row: row.get(field) or 0,
            reverse=direction < 0,
        )
        return self

    def limit(self, value: int) -> FakeCursor:
        self.limit_value = value
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        size = self.limit_value or length or len(self.documents)
        return self.documents[:size]


class FakeLevelUserCollection:
    def __init__(self) -> None:
        self.rows = [
            {"userId": "22345678901234567", "xp": 200, "level": 1, "messages": 20},
            {"userId": "32345678901234567", "xp": 500, "level": 2, "messages": 50},
        ]

    async def count_documents(self, _query: dict[str, Any]) -> int:
        return len(self.rows)

    def aggregate(self, _pipeline: list[dict[str, Any]]) -> FakeCursor:
        return FakeCursor(
            [
                {
                    "_id": None,
                    "totalXp": 700,
                    "totalMessages": 70,
                    "highestLevel": 2,
                }
            ]
        )

    def find(
        self,
        _query: dict[str, Any],
        _projection: dict[str, int],
    ) -> FakeCursor:
        return FakeCursor(self.rows)


class FakeUserCollection:
    def __init__(self) -> None:
        self.rows = [
            {"userId": "22345678901234567", "credits": 100, "xp": 200, "prestige": 1},
            {"userId": "32345678901234567", "credits": 500, "xp": 500, "prestige": 2},
        ]

    async def count_documents(self, _query: dict[str, Any]) -> int:
        return len(self.rows)

    def aggregate(self, _pipeline: list[dict[str, Any]]) -> FakeCursor:
        return FakeCursor(
            [
                {
                    "_id": None,
                    "totalCredits": 600,
                    "totalXp": 700,
                    "totalPrestige": 3,
                }
            ]
        )

    def find(
        self,
        _query: dict[str, Any],
        _projection: dict[str, int],
    ) -> FakeCursor:
        return FakeCursor(self.rows)


class FakeLevelSettingsCollection:
    def __init__(self) -> None:
        self.document: dict[str, Any] | None = None
        self.updates: list[dict[str, Any]] = []

    async def find_one(self, _query: dict[str, Any]) -> dict[str, Any] | None:
        return dict(self.document) if self.document else None

    async def update_one(
        self,
        _query: dict[str, Any],
        update: dict[str, Any],
        *,
        upsert: bool = False,
    ) -> None:
        self.updates.append(update)
        document = dict(self.document or {})
        document.update(update.get("$setOnInsert", {}))
        document.update(update.get("$set", {}))
        self.document = document


class FakeAuditCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(
            {
                **document,
                "_id": f"audit-{len(self.rows) + 1}",
                "createdAt": datetime.now(UTC),
            }
        )


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


class FakeSessionService:
    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": "76543210987654321", "username": "server-owner"},
            guilds=[{"id": GUILD_ID, "owner": True, "permissions": "0"}],
        )


class FakeGuild:
    def __init__(self) -> None:
        self.id = int(GUILD_ID)
        self.me = SimpleNamespace(
            top_role=SimpleNamespace(position=10),
            guild_permissions=SimpleNamespace(manage_events=True),
        )

    def get_channel(self, _channel_id: int) -> Any:
        return None

    def get_role(self, _role_id: int) -> Any:
        return None


class FakeBot:
    def __init__(self) -> None:
        self.user = SimpleNamespace(id=1513589513648345368)
        self.guild = FakeGuild()

    def get_guild(self, guild_id: int) -> Any:
        return self.guild if self.guild.id == guild_id else None

    def is_closed(self) -> bool:
        return False

    async def close(self) -> None:
        return None


def _client(
    tmp_path: Path,
) -> tuple[
    TestClient,
    FakeLevelSettingsCollection,
    FakeLevelUserCollection,
    FakeUserCollection,
    FakeAuditCollection,
]:
    level_settings = FakeLevelSettingsCollection()
    level_users = FakeLevelUserCollection()
    users = FakeUserCollection()
    audit = FakeAuditCollection()
    application = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
            }
        )
    )
    client = TestClient(application)
    client.__enter__()
    application.state.mongo = FakeMongo(
        level_settings=level_settings,
        level_users=level_users,
        users=users,
        audit_events=audit,
    )
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService()
    application.state.bot = FakeBot()
    return client, level_settings, level_users, users, audit


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_leveling_get_returns_settings_stats_and_leaderboard(tmp_path: Path) -> None:
    client, _, _, _, _ = _client(tmp_path)
    try:
        response = client.get(
            f"/api/guild/{GUILD_ID}/leveling",
            headers=_auth(),
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["settings"]["enabled"] is True
        assert payload["settings"]["messageXpMin"] == 15
        assert payload["stats"] == {
            "membersTracked": 2,
            "totalXp": 700,
            "totalMessages": 70,
            "highestLevel": 2,
        }
        assert payload["leaderboard"][0]["userId"] == "32345678901234567"
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_leveling_settings_write_uses_partial_updates_and_audit(
    tmp_path: Path,
) -> None:
    client, settings_collection, _, _, audit = _client(tmp_path)
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/leveling/settings",
            headers=_auth(),
            json={
                "enabled": False,
                "embedEnabled": True,
                "messageXpMin": 20,
                "messageXpMax": 35,
                "messageCooldownSeconds": 90,
                "title": "Level up, {user}!",
                "color": "#aabbcc",
                "thumbnail": "avatar",
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["settings"]["enabled"] is False
        assert payload["settings"]["embedEnabled"] is True
        assert payload["settings"]["messageXpMin"] == 20
        assert payload["settings"]["messageXpMax"] == 35
        assert payload["settings"]["title"] == "Level up, {user}!"
        assert settings_collection.document is not None
        assert settings_collection.document["guildId"] == GUILD_ID
        assert audit.rows[-1]["action"] == "leveling.update"
        assert audit.rows[-1]["changes"]["enabled"] is False
    finally:
        client.__exit__(None, None, None)


def test_leveling_settings_reject_out_of_range_or_inconsistent_xp(
    tmp_path: Path,
) -> None:
    client, settings_collection, _, _, audit = _client(tmp_path)
    try:
        too_high = client.post(
            f"/api/guild/{GUILD_ID}/leveling/settings",
            headers=_auth(),
            json={"messageXpMax": 101},
        )
        reversed_range = client.post(
            f"/api/guild/{GUILD_ID}/leveling/settings",
            headers=_auth(),
            json={"messageXpMin": 30, "messageXpMax": 20},
        )
        assert too_high.status_code == 400
        assert reversed_range.status_code == 400
        assert settings_collection.updates == []
        assert audit.rows == []
    finally:
        client.__exit__(None, None, None)


def test_leveling_one_sided_xp_update_respects_existing_other_bound(
    tmp_path: Path,
) -> None:
    client, settings_collection, _, _, audit = _client(tmp_path)
    settings_collection.document = {
        "guildId": GUILD_ID,
        "messageXpMin": 50,
        "messageXpMax": 80,
    }
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/leveling/settings",
            headers=_auth(),
            json={"messageXpMax": 40},
        )
        assert response.status_code == 400
        assert settings_collection.updates == []
        assert audit.rows == []
    finally:
        client.__exit__(None, None, None)


def test_economy_get_returns_aggregate_totals_and_leaderboard(
    tmp_path: Path,
) -> None:
    client, _, _, _, _ = _client(tmp_path)
    try:
        response = client.get(
            f"/api/guild/{GUILD_ID}/economy",
            headers=_auth(),
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["stats"] == {
            "membersTracked": 2,
            "totalCredits": 600,
            "totalXp": 700,
            "totalPrestige": 3,
        }
        assert payload["leaderboard"][0]["userId"] == "32345678901234567"
    finally:
        client.__exit__(None, None, None)

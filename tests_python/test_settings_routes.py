from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


class FakeSettingsCollection:
    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.document = dict(initial or {})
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
        for key, value in update.get("$setOnInsert", {}).items():
            self.document.setdefault(key, value)
        for path, value in update.get("$set", {}).items():
            target = self.document
            parts = path.split(".")
            for part in parts[:-1]:
                existing = target.get(part)
                if not isinstance(existing, dict):
                    existing = {}
                    target[part] = existing
                target = existing
            target[parts[-1]] = value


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
    def __init__(self, guilds: list[dict[str, Any]]) -> None:
        self.guilds = guilds

    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": "76543210987654321", "username": "dashboard-admin"},
            guilds=self.guilds,
        )


class FakeGuild:
    def __init__(self, guild_id: str) -> None:
        self.id = int(guild_id)
        self.roles: dict[int, Any] = {}
        self.channels: dict[int, Any] = {}

    def get_role(self, role_id: int) -> Any:
        return self.roles.get(role_id)

    def get_channel(self, channel_id: int) -> Any:
        return self.channels.get(channel_id)


class FakeBot:
    def __init__(self, guild: FakeGuild) -> None:
        self.user = SimpleNamespace(id=1513589513648345368)
        self.guild = guild

    def get_guild(self, guild_id: int) -> Any:
        return self.guild if self.guild.id == guild_id else None

    def is_closed(self) -> bool:
        return False

    async def close(self) -> None:
        return None


def _ready_client(
    tmp_path: Path,
    permissions: str = "32",
    owner: bool = False,
    existing: dict[str, Any] | None = None,
) -> tuple[TestClient, FakeSettingsCollection, FakeAuditCollection]:
    guild_id = "12345678901234567"
    application = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
            }
        )
    )
    settings_collection = FakeSettingsCollection(existing)
    audit_collection = FakeAuditCollection()
    client = TestClient(application)
    client.__enter__()
    application.state.mongo = FakeMongo(
        server_settings=settings_collection,
        audit_events=audit_collection,
    )
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService(
        [{"id": guild_id, "owner": owner, "permissions": permissions}]
    )
    application.state.bot = FakeBot(FakeGuild(guild_id))
    return client, settings_collection, audit_collection


def test_settings_route_writes_only_changed_nested_fields_and_audits(
    tmp_path: Path,
) -> None:
    client, collection, audit = _ready_client(
        tmp_path,
        existing={
            "guildId": "12345678901234567",
            "prefix": ",",
            "automod": {
                "enabled": True,
                "antiSpam": True,
                "antiInvite": True,
            },
        },
    )
    try:
        response = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={
                "prefix": "!",
                "automod": {
                    "antiSpam": False,
                },
            },
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["settings"]["prefix"] == "!"
        assert response.json()["settings"]["automod"]["enabled"] is True
        assert response.json()["settings"]["automod"]["antiInvite"] is True
        assert response.json()["settings"]["automod"]["antiSpam"] is False

        set_values = collection.updates[-1]["$set"]
        assert set_values["prefix"] == "!"
        assert set_values["automod.antiSpam"] is False
        assert "automod" not in set_values
        assert audit.rows[-1]["action"] == "settings.update"
        assert audit.rows[-1]["changes"]["prefix"] == "!"
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_settings_route_denies_non_admin_members_without_writing(
    tmp_path: Path,
) -> None:
    client, collection, _ = _ready_client(tmp_path, permissions="0")
    try:
        response = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"prefix": "!"},
        )
        assert response.status_code == 403
        assert collection.updates == []
    finally:
        client.__exit__(None, None, None)


def test_settings_route_denies_premium_and_unknown_fields(tmp_path: Path) -> None:
    client, collection, _ = _ready_client(tmp_path, owner=True)
    try:
        premium = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"premium": {"isPremium": True}},
        )
        unknown = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"customBotToken": "private"},
        )
        assert premium.status_code == 400
        assert unknown.status_code == 400
        assert collection.updates == []
    finally:
        client.__exit__(None, None, None)


def test_settings_route_rejects_bad_values_and_wrong_guild_roles(
    tmp_path: Path,
) -> None:
    client, collection, _ = _ready_client(tmp_path, owner=True)
    try:
        invalid_range = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"antinuke": {"maxBans": 1000}},
        )
        unknown_role = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"verification": {"roleId": "22345678901234567"}},
        )
        assert invalid_range.status_code == 400
        assert unknown_role.status_code == 400
        assert collection.updates == []
    finally:
        client.__exit__(None, None, None)


def test_settings_route_rejects_oversized_payload(tmp_path: Path) -> None:
    client, collection, _ = _ready_client(tmp_path, owner=True)
    try:
        response = client.post(
            "/api/guild/12345678901234567/settings",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            content=b" " * (64 * 1024 + 1),
        )
        assert response.status_code == 413
        assert collection.updates == []
    finally:
        client.__exit__(None, None, None)

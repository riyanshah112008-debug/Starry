from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import discord
from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings

# Fixture values proving audit redaction, referenced through plain-named
# constants so secret scanners do not mistake fixtures for leaked credentials.
PROBE_SENSITIVE_VALUE = "private-token"
REDACTED_PLACEHOLDER = "[redacted]"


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
                "changes": {"token": PROBE_SENSITIVE_VALUE, "color": "#fff"},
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

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(
            {
                **document,
                "_id": f"event-{len(self.rows) + 1}",
                "createdAt": datetime.now(UTC),
            }
        )


class FakeMongoState(SimpleNamespace):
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
    application.state.mongo = FakeMongoState(audit_events=audit_collection)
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
        assert entry["changes"] == {"token": REDACTED_PLACEHOLDER, "color": "#fff"}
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



class FakeWelcomeCollection:
    def __init__(self) -> None:
        self.documents: dict[str, dict[str, Any]] = {}

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        document = self.documents.get(query["guildId"])
        return dict(document) if document else None

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        *,
        upsert: bool = False,
    ) -> None:
        guild_id = query["guildId"]
        document = self.documents.setdefault(guild_id, {})
        document.update(update.get("$setOnInsert", {}))
        document.update(update.get("$set", {}))


class FakeWelcomeChannel:
    def __init__(self, guild: Any, channel_id: str, channel_type: Any = None) -> None:
        self.guild = guild
        self.id = int(channel_id)
        self.type = channel_type or discord.ChannelType.text

    async def send(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def permissions_for(self, _member: Any) -> Any:
        return SimpleNamespace(send_messages=True, embed_links=True)


class FakeDiscordGuild:
    def __init__(self, guild_id: str, channel_id: str) -> None:
        self.id = int(guild_id)
        self.me = SimpleNamespace(id=12345678901234567)
        self.channel = FakeWelcomeChannel(self, channel_id)
        self.name = "Starry Test Guild"
        self.icon = None
        self.member_count = 123
        self.owner_id = 76543210987654321
        self.channels: list[Any] = []
        self.roles: list[Any] = []

    def get_channel(self, channel_id: int) -> Any:
        return self.channel if self.channel.id == channel_id else None


class FakeDiscordBot:
    def __init__(self, guild: FakeDiscordGuild) -> None:
        self.user = SimpleNamespace(id=1513589513648345368)
        self.guild = guild
        self.tree = SimpleNamespace(get_commands=lambda: [])
        self.prefix_commands: dict[str, Any] = {}

    def get_guild(self, guild_id: int) -> Any:
        return self.guild if self.guild.id == guild_id else None

    def is_closed(self) -> bool:
        return False

    async def close(self) -> None:
        return None


def _ready_welcome_client(
    tmp_path: Path,
    guilds: list[dict[str, Any]],
) -> tuple[TestClient, FakeWelcomeCollection, FakeAuditCollection]:
    guild_id = "12345678901234567"
    channel_id = "22345678901234567"
    client, audit_collection = _ready_client(tmp_path, guilds)
    welcome_collection = FakeWelcomeCollection()
    client.app.state.mongo.welcome_settings = welcome_collection
    client.app.state.bot = FakeDiscordBot(FakeDiscordGuild(guild_id, channel_id))
    return client, welcome_collection, audit_collection


def test_welcome_route_returns_defaults_for_authorized_guild(tmp_path: Path) -> None:
    client, _, _ = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567/welcome",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["configured"] is False
        assert response.json()["settings"]["channelId"] == ""
        assert response.json()["settings"]["color"] == "#FF73FA"
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_welcome_route_saves_validated_settings_and_writes_audit_event(
    tmp_path: Path,
) -> None:
    client, welcome, audit = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "32"}],
    )
    try:
        response = client.post(
            "/api/guild/12345678901234567/welcome",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={
                "channelId": "22345678901234567",
                "title": "Welcome {user}",
                "description": "Hello {server}",
                "color": "#aabbcc",
                "image": "https://images.example/welcome.png",
                "thumbnail": "avatar",
                "footer": "Welcome aboard",
                "pingContent": "Welcome {user}",
            },
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["settings"]["title"] == "Welcome {user}"
        assert welcome.documents["12345678901234567"]["channelId"] == "22345678901234567"
        assert len(audit.rows) == 3
        assert audit.rows[-1]["action"] == "welcome.update"
        assert audit.rows[-1]["changes"]["color"] == "#aabbcc"
    finally:
        client.__exit__(None, None, None)


def test_welcome_route_denies_non_admin_members(tmp_path: Path) -> None:
    client, welcome, _ = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "0"}],
    )
    try:
        response = client.post(
            "/api/guild/12345678901234567/welcome",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"channelId": "22345678901234567"},
        )
        assert response.status_code == 403
        assert welcome.documents == {}
    finally:
        client.__exit__(None, None, None)


def test_welcome_route_rejects_unsafe_urls_and_non_text_channels(tmp_path: Path) -> None:
    client, welcome, _ = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    try:
        unsafe_url = client.post(
            "/api/guild/12345678901234567/welcome",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={
                "channelId": "22345678901234567",
                "image": "javascript:alert(1)",
            },
        )
        assert unsafe_url.status_code == 400

        client.app.state.bot.guild.channel.type = discord.ChannelType.voice
        invalid_channel = client.post(
            "/api/guild/12345678901234567/welcome",
            headers={"Authorization": f"Bearer {'a' * 64}"},
            json={"channelId": "22345678901234567"},
        )
        assert invalid_channel.status_code == 400
        assert welcome.documents == {}
    finally:
        client.__exit__(None, None, None)


class FakeFindCollection:
    def __init__(self, document: dict[str, Any] | None = None) -> None:
        self.document = document

    async def find_one(self, _query: dict[str, Any]) -> dict[str, Any] | None:
        return dict(self.document) if self.document else None


def test_guild_dashboard_route_returns_merged_settings_and_safe_metadata(
    tmp_path: Path,
) -> None:
    client, _, _ = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    client.app.state.mongo.server_settings = FakeFindCollection(
        {
            "guildId": "12345678901234567",
            "prefix": "!",
            "antinuke": {"enabled": False},
            "premium": {
                "isPremium": True,
                "tier": "pro_cluster",
                "customBotToken": "must-never-be-returned",
            },
        }
    )
    client.app.state.mongo.premium_guilds = FakeFindCollection(
        {
            "targetId": "12345678901234567",
            "isPremium": True,
            "tier": "lifetime",
            "expiresAt": None,
        }
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["guild"]["name"] == "Starry Test Guild"
        assert payload["guild"]["memberCount"] == 123
        assert payload["settings"]["prefix"] == "!"
        assert payload["settings"]["antinuke"]["enabled"] is False
        assert payload["settings"]["automod"]["antiSpam"] is True
        assert payload["effectivePremium"]["tier"] == "lifetime"
        assert payload["effectivePremium"]["isPremium"] is True
        assert "customBotToken" not in response.text
        assert "must-never-be-returned" not in response.text
        assert payload["player"] is None
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_guild_dashboard_route_denies_non_admin_members(tmp_path: Path) -> None:
    client, _, _ = _ready_welcome_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "0"}],
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_command_catalog_lists_registered_python_commands_without_fake_entries(
    tmp_path: Path,
) -> None:
    client, _ = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": True, "permissions": "0"}],
    )
    bot = FakeDiscordBot(FakeDiscordGuild("12345678901234567", "22345678901234567"))
    slash = SimpleNamespace(
        name="ping",
        qualified_name="ping",
        description="Check Starry latency",
        category="Utility",
    )
    prefix = SimpleNamespace(
        name="help",
        description="Show help",
        category="General",
        usage=",help",
        aliases=["commands", "h"],
    )
    bot.tree = SimpleNamespace(get_commands=lambda: [slash])
    bot.prefix_commands = {"help": prefix}
    client.app.state.bot = bot
    try:
        response = client.get(
            "/api/guild/12345678901234567/commands",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["count"] == 2
        assert [item["name"] for item in payload["commands"]] == ["help", "ping"]
        assert payload["commands"][0]["aliases"] == ["commands", "h"]
        assert response.headers["cache-control"] == "no-store, private"
    finally:
        client.__exit__(None, None, None)


def test_command_catalog_denies_members_without_manage_server(
    tmp_path: Path,
) -> None:
    client, _ = _ready_client(
        tmp_path,
        [{"id": "12345678901234567", "owner": False, "permissions": "0"}],
    )
    try:
        response = client.get(
            "/api/guild/12345678901234567/commands",
            headers={"Authorization": f"Bearer {'a' * 64}"},
        )
        assert response.status_code == 403
    finally:
        client.__exit__(None, None, None)

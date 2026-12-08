from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from typing import Any

import discord
from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


GUILD_ID = "12345678901234567"
CHANNEL_ID = "22345678901234567"


class FakeAuditCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(document)


class FakeServerSettingsCollection:
    async def find_one(self, _query: dict[str, Any]) -> dict[str, Any]:
        return {
            "guildId": GUILD_ID,
            "embedTheme": {
                "color": "#5865F2",
                "authorName": "Starry",
                "footer": "Starry community",
            },
        }


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


class FakeSessionService:
    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": "76543210987654321", "username": "embed-admin"},
            guilds=[{"id": GUILD_ID, "owner": True, "permissions": "0"}],
        )


class FakeGuild:
    def __init__(self, *, can_send: bool = True) -> None:
        self.id = int(GUILD_ID)
        self.me = SimpleNamespace(id=1513589513648345368)
        self.channel = Mock(spec=discord.TextChannel)
        self.channel.id = int(CHANNEL_ID)
        self.channel.name = "announcements"
        self.channel.guild = SimpleNamespace(id=self.id)
        self.channel.permissions_for.return_value = SimpleNamespace(
            send_messages=can_send,
            embed_links=can_send,
        )
        self.channel.send = AsyncMock()

    def get_channel(self, channel_id: int) -> Any:
        return self.channel if channel_id == self.channel.id else None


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


def _client(
    tmp_path: Path,
    *,
    can_send: bool = True,
) -> tuple[TestClient, FakeGuild, FakeAuditCollection]:
    guild = FakeGuild(can_send=can_send)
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
        server_settings=FakeServerSettingsCollection(),
        audit_events=audit,
    )
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService()
    application.state.bot = FakeBot(guild)
    return client, guild, audit


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_embed_send_validates_sends_and_audits_without_mentions(
    tmp_path: Path,
) -> None:
    client, guild, audit = _client(tmp_path)
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/embed/send",
            headers=_auth(),
            json={
                "channelId": CHANNEL_ID,
                "title": "Welcome to Starry",
                "description": "Hello @everyone",
                "color": "#abc",
                "author": "Community",
                "footer": "See you there",
                "thumbnail": "https://images.example/thumb.png",
            },
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        guild.channel.send.assert_awaited_once()
        kwargs = guild.channel.send.await_args.kwargs
        embed = kwargs["embed"]
        assert embed.title == "Welcome to Starry"
        assert embed.description == "Hello @everyone"
        assert embed.color.value == 0xAABBCC
        assert kwargs["allowed_mentions"].everyone is False
        assert audit.rows[-1]["action"] == "embed.send"
        assert audit.rows[-1]["targetId"] == CHANNEL_ID
    finally:
        client.__exit__(None, None, None)


def test_embed_send_rejects_invalid_color_or_external_channel(
    tmp_path: Path,
) -> None:
    client, guild, _ = _client(tmp_path)
    try:
        invalid_color = client.post(
            f"/api/guild/{GUILD_ID}/embed/send",
            headers=_auth(),
            json={"channelId": CHANNEL_ID, "color": "red"},
        )
        wrong_channel = client.post(
            f"/api/guild/{GUILD_ID}/embed/send",
            headers=_auth(),
            json={"channelId": "32345678901234567", "title": "Hello"},
        )
        assert invalid_color.status_code == 400
        assert wrong_channel.status_code == 400
        guild.channel.send.assert_not_awaited()
    finally:
        client.__exit__(None, None, None)


def test_embed_send_requires_bot_channel_permissions(tmp_path: Path) -> None:
    client, guild, _ = _client(tmp_path, can_send=False)
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/embed/send",
            headers=_auth(),
            json={"channelId": CHANNEL_ID, "title": "Hello"},
        )
        assert response.status_code == 403
        guild.channel.send.assert_not_awaited()
    finally:
        client.__exit__(None, None, None)

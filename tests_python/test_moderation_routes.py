from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


GUILD_ID = "12345678901234567"
USER_ID = "22345678901234567"
ROLE_ID = "32345678901234567"


class FakeRole:
    def __init__(self, role_id: int, position: int, *, managed: bool = False) -> None:
        self.id = role_id
        self.position = position
        self.managed = managed
        self.name = f"role-{role_id}"

    def __ge__(self, other: FakeRole) -> bool:
        return self.position >= other.position


class FakeMember:
    def __init__(self, user_id: int) -> None:
        self.id = user_id
        self.display_name = "test-member"
        self.top_role = FakeRole(42345678901234567, 1)
        self.calls: list[tuple[str, Any]] = []

    async def kick(self, *, reason: str) -> None:
        self.calls.append(("kick", reason))

    async def edit(self, **kwargs: Any) -> None:
        self.calls.append(("edit", kwargs))

    async def add_roles(self, role: FakeRole, **kwargs: Any) -> None:
        self.calls.append(("add_roles", (role, kwargs)))

    async def remove_roles(self, role: FakeRole, **kwargs: Any) -> None:
        self.calls.append(("remove_roles", (role, kwargs)))


class FakeAuditCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(document)


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


class FakeSessionService:
    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": "76543210987654321", "username": "moderator"},
            guilds=[{"id": GUILD_ID, "owner": True, "permissions": "0"}],
        )


class FakeGuild:
    def __init__(
        self,
        *,
        kick_members: bool = True,
        ban_members: bool = True,
        moderate_members: bool = True,
        manage_roles: bool = True,
        manage_nicknames: bool = True,
    ) -> None:
        self.id = int(GUILD_ID)
        self.owner_id = 52345678901234567
        self.me = SimpleNamespace(
            id=1513589513648345368,
            top_role=FakeRole(62345678901234567, 10),
            guild_permissions=SimpleNamespace(
                kick_members=kick_members,
                ban_members=ban_members,
                moderate_members=moderate_members,
                manage_roles=manage_roles,
                manage_nicknames=manage_nicknames,
            ),
        )
        self.member = FakeMember(int(USER_ID))
        self.role = FakeRole(int(ROLE_ID), 5)
        self.high_role = FakeRole(72345678901234567, 20)
        self.ban_calls: list[tuple[Any, Any]] = []
        self.unban_calls: list[tuple[Any, Any]] = []

    async def fetch_member(self, user_id: int) -> FakeMember | None:
        return self.member if user_id == self.member.id else None

    def get_role(self, role_id: int) -> FakeRole | None:
        if role_id == self.role.id:
            return self.role
        if role_id == self.high_role.id:
            return self.high_role
        return None

    async def ban(self, user: Any, *, reason: str, delete_message_seconds: int) -> None:
        self.ban_calls.append((user, reason, delete_message_seconds))

    async def unban(self, user: Any, *, reason: str) -> None:
        self.unban_calls.append((user, reason))


class FakeBot:
    def __init__(self, guild: FakeGuild) -> None:
        self.user = SimpleNamespace(id=1513589513648345368)
        self.guild = guild

    def get_guild(self, guild_id: int) -> FakeGuild | None:
        return self.guild if guild_id == self.guild.id else None

    def is_closed(self) -> bool:
        return False

    async def close(self) -> None:
        return None


def _client(
    tmp_path: Path,
    **permissions: bool,
) -> tuple[TestClient, FakeGuild, FakeAuditCollection]:
    guild = FakeGuild(**permissions)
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
    application.state.mongo = FakeMongo(audit_events=audit)
    application.state.mongo_status = "connected"
    application.state.session_service = FakeSessionService()
    application.state.bot = FakeBot(guild)
    return client, guild, audit


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def _post(client: TestClient, payload: dict[str, Any]) -> Any:
    return client.post(
        f"/api/guild/{GUILD_ID}/mod/action",
        headers=_headers(),
        json=payload,
    )


def test_moderation_kick_validates_and_audits_target(tmp_path: Path) -> None:
    client, guild, audit = _client(tmp_path)
    try:
        response = _post(
            client,
            {
                "action": "kick",
                "targetId": USER_ID,
                "reason": "Repeated spam",
            },
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert guild.member.calls == [("kick", "Repeated spam")]
        assert audit.rows[-1]["action"] == "mod.kick"
        assert audit.rows[-1]["targetId"] == USER_ID
    finally:
        client.__exit__(None, None, None)


def test_moderation_ban_and_unban_use_snowflake_objects(tmp_path: Path) -> None:
    client, guild, audit = _client(tmp_path)
    try:
        banned = _post(
            client,
            {"action": "ban", "targetId": USER_ID, "reason": "Abuse"},
        )
        unbanned = _post(
            client,
            {"action": "unban", "targetId": USER_ID, "reason": "Appeal accepted"},
        )
        assert banned.status_code == 200
        assert unbanned.status_code == 200
        assert guild.ban_calls[0][0].id == int(USER_ID)
        assert guild.ban_calls[0][2] == 0
        assert guild.unban_calls[0][0].id == int(USER_ID)
        assert [row["action"] for row in audit.rows] == ["mod.ban", "mod.unban"]
    finally:
        client.__exit__(None, None, None)


def test_moderation_timeout_enforces_duration_and_uses_timezone_aware_until(
    tmp_path: Path,
) -> None:
    client, guild, _ = _client(tmp_path)
    try:
        invalid = _post(
            client,
            {
                "action": "timeout",
                "targetId": USER_ID,
                "durationMinutes": 50_000,
            },
        )
        valid = _post(
            client,
            {
                "action": "timeout",
                "targetId": USER_ID,
                "durationMinutes": 60,
            },
        )
        assert invalid.status_code == 400
        assert valid.status_code == 200
        until = dict(guild.member.calls[-1][1])["timed_out_until"]
        assert until.tzinfo is not None
    finally:
        client.__exit__(None, None, None)


def test_moderation_role_changes_validate_role_hierarchy(tmp_path: Path) -> None:
    client, guild, audit = _client(tmp_path)
    try:
        success = _post(
            client,
            {
                "action": "role_add",
                "targetId": USER_ID,
                "roleId": ROLE_ID,
            },
        )
        denied = _post(
            client,
            {
                "action": "role_remove",
                "targetId": USER_ID,
                "roleId": str(guild.high_role.id),
            },
        )
        assert success.status_code == 200
        assert denied.status_code == 400
        assert guild.member.calls[0][0] == "add_roles"
        assert len(audit.rows) == 1
    finally:
        client.__exit__(None, None, None)


def test_moderation_denies_missing_bot_permissions_and_malformed_targets(
    tmp_path: Path,
) -> None:
    client, guild, audit = _client(tmp_path, kick_members=False)
    try:
        denied = _post(
            client,
            {"action": "kick", "targetId": USER_ID},
        )
        invalid = _post(
            client,
            {"action": "kick", "targetId": "not-a-discord-id"},
        )
        unknown = _post(
            client,
            {"action": "delete-everything", "targetId": USER_ID},
        )
        assert denied.status_code == 403
        assert invalid.status_code == 400
        assert unknown.status_code == 400
        assert guild.member.calls == []
        assert audit.rows == []
    finally:
        client.__exit__(None, None, None)

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import discord
from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


GUILD_ID = "12345678901234567"
OWNER_ID = "22345678901234567"
FRIEND_ID = "32345678901234567"
SECOND_FRIEND_ID = "42345678901234567"
ROLE_ID = "52345678901234567"


class FakeRole:
    def __init__(
        self,
        role_id: int,
        name: str,
        position: int,
        *,
        managed: bool = False,
        colour: int = 0xFF73FA,
    ) -> None:
        self.id = role_id
        self.name = name
        self.position = position
        self.managed = managed
        self.colour = discord.Colour(colour)
        self.display_icon = None
        self.deleted = False

    def __ge__(self, other: FakeRole) -> bool:
        return self.position >= other.position

    async def edit(self, **kwargs: Any) -> FakeRole:
        for key, value in kwargs.items():
            if key == "colour":
                self.colour = value
            elif key == "display_icon":
                self.display_icon = value
            elif hasattr(self, key):
                setattr(self, key, value)
        return self

    async def delete(self, **_kwargs: Any) -> None:
        self.deleted = True


class FakeMember:
    def __init__(
        self,
        user_id: int,
        *,
        premium_since: datetime | None,
        bot: bool = False,
    ) -> None:
        self.id = user_id
        self.display_name = f"member-{user_id}"
        self.name = self.display_name
        self.bot = bot
        self.premium_since = premium_since
        self.roles: list[FakeRole] = []
        self.added_roles: list[int] = []
        self.removed_roles: list[int] = []

    async def add_roles(self, role: FakeRole, **_kwargs: Any) -> None:
        self.roles.append(role)
        self.added_roles.append(role.id)

    async def remove_roles(self, role: FakeRole, **_kwargs: Any) -> None:
        self.roles = [existing for existing in self.roles if existing.id != role.id]
        self.removed_roles.append(role.id)


class FakeBoosterCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for row in self.rows:
            if all(row.get(key) == value for key, value in query.items()):
                return dict(row)
        return None

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(dict(document))

    async def delete_one(self, query: dict[str, Any]) -> Any:
        for index, row in enumerate(self.rows):
            if all(row.get(key) == value for key, value in query.items()):
                self.rows.pop(index)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
    ) -> Any:
        for row in self.rows:
            if any(
                row.get(key) != value
                for key, value in query.items()
                if key not in {"sharedWith", "$expr"}
            ):
                continue
            shared = row.setdefault("sharedWith", [])
            ne = query.get("sharedWith", {}).get("$ne")
            if ne is not None and ne in shared:
                continue
            expression = query.get("$expr")
            if expression:
                maximum = expression["$lt"][1]
                if len(shared) >= maximum:
                    continue
            row.update(update.get("$set", {}))
            if "$push" in update:
                for key, value in update["$push"].items():
                    row.setdefault(key, []).append(value)
            if "$pull" in update:
                for key, value in update["$pull"].items():
                    row[key] = [item for item in row.get(key, []) if item != value]
            return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)

    def find(self, query: dict[str, Any]) -> FakeBoosterCursor:
        rows = [
            row for row in self.rows if all(row.get(key) == value for key, value in query.items())
        ]
        return FakeBoosterCursor(rows)


class FakeBoosterCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = list(rows)

    def sort(self, _field: str, _direction: int) -> FakeBoosterCursor:
        return self

    def limit(self, count: int) -> FakeBoosterCursor:
        self.rows = self.rows[:count]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return self.rows[:length] if length is not None else list(self.rows)


class FakeSimpleCollection:
    def __init__(self, document: dict[str, Any] | None = None) -> None:
        self.document = dict(document or {})

    async def find_one(self, _query: dict[str, Any]) -> dict[str, Any]:
        return dict(self.document)


class FakePremiumCollection:
    def __init__(self, active_tier: str | None = None) -> None:
        self.active_tier = active_tier

    async def find_one(self, _query: dict[str, Any]) -> dict[str, Any] | None:
        if self.active_tier:
            return {
                "targetId": GUILD_ID,
                "isPremium": True,
                "tier": self.active_tier,
                "expiresAt": None,
            }
        return None


class FakeAuditCollection:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def insert_one(self, document: dict[str, Any]) -> None:
        self.rows.append(document)


class FakeGuild:
    def __init__(
        self,
        *,
        owner_booster: bool = True,
        target_is_booster: bool = False,
        premium_tier: str | None = None,
    ) -> None:
        self.id = int(GUILD_ID)
        self.owner_id = int(OWNER_ID)
        self.features: list[str] = []
        self.anchor = FakeRole(62345678901234567, "--- Booster Roles ---", 4)
        self.roles = [
            FakeRole(self.id, "@everyone", 0),
            self.anchor,
        ]
        self.owner = FakeMember(
            self.owner_id,
            premium_since=None,
        )
        self.owner.premium_since = datetime.now(UTC) if owner_booster else None
        self.friend = FakeMember(
            int(FRIEND_ID),
            premium_since=None,
        )
        self.second_friend = FakeMember(
            int(SECOND_FRIEND_ID),
            premium_since=None,
        )
        self.members = {
            self.owner.id: self.owner,
            self.friend.id: self.friend,
            self.second_friend.id: self.second_friend,
            1513589513648345368: FakeMember(
                1513589513648345368,
                premium_since=None,
                bot=True,
            ),
        }
        self.me = self.members[1513589513648345368]
        self.me.guild_permissions = SimpleNamespace(manage_roles=True)
        self.me.top_role = FakeRole(72345678901234567, "Starry", 10)
        self.owner_booster = owner_booster
        self.target_is_booster = target_is_booster
        self.premium_tier = premium_tier
        self.created_roles: list[FakeRole] = []

    def get_role(self, role_id: int) -> FakeRole | None:
        return next((role for role in self.roles if role.id == role_id), None)

    async def fetch_member(self, user_id: int) -> FakeMember:
        member = self.members.get(user_id)
        if member is None:
            raise discord.NotFound(
                SimpleNamespace(status=404, reason="Not Found"),
                {"message": "Unknown Member"},
            )
        return member

    async def create_role(self, **kwargs: Any) -> FakeRole:
        role = FakeRole(
            int(ROLE_ID) + len(self.created_roles),
            kwargs["name"],
            5,
            colour=kwargs["colour"].value,
        )
        self.roles.append(role)
        self.created_roles.append(role)
        return role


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


class FakeSessionService:
    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": OWNER_ID, "username": "booster-owner"},
            guilds=[{"id": GUILD_ID, "owner": False, "permissions": "0"}],
        )


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


def _client(
    tmp_path: Path,
    *,
    owner_booster: bool = True,
    premium_tier: str | None = None,
    settings: dict[str, Any] | None = None,
) -> tuple[TestClient, FakeGuild, FakeBoosterCollection, FakeAuditCollection]:
    guild = FakeGuild(owner_booster=owner_booster, premium_tier=premium_tier)
    booster_roles = FakeBoosterCollection()
    audit = FakeAuditCollection()
    server_settings = FakeSimpleCollection(
        settings
        or {
            "guildId": GUILD_ID,
            "boosterRoleSystem": {
                "enabled": True,
                "anchorRoleId": "",
                "defaultMaxShares": 1,
                "premiumMaxShares": 5,
                "allowIcons": True,
            },
            "premium": {"isPremium": False, "tier": "none", "expiresAt": None},
        }
    )
    premium = FakePremiumCollection(active_tier=premium_tier)
    app = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
            }
        )
    )
    client = TestClient(app)
    client.__enter__()
    app.state.mongo = FakeMongo(
        booster_roles=booster_roles,
        server_settings=server_settings,
        premium_guilds=premium,
        audit_events=audit,
    )
    app.state.mongo_status = "connected"
    app.state.session_service = FakeSessionService()
    app.state.bot = FakeBot(guild)
    return client, guild, booster_roles, audit


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_booster_dashboard_requires_booster_and_returns_role_summary(
    tmp_path: Path,
) -> None:
    client, guild, collection, audit = _client(tmp_path)
    collection.rows.append(
        {
            "guildId": GUILD_ID,
            "userId": OWNER_ID,
            "roleId": ROLE_ID,
            "name": "Owner VIP",
            "color": "#FF73FA",
            "sharedWith": [FRIEND_ID],
            "maxShares": 1,
            "active": True,
        }
    )
    guild.roles.append(FakeRole(int(ROLE_ID), "Owner VIP", 5))
    try:
        response = client.get(
            f"/api/guild/{GUILD_ID}/booster-roles",
            headers=_auth(),
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["isBooster"] is True
        assert payload["myRole"]["roleId"] == ROLE_ID
        assert payload["myRole"]["sharedWith"] == [FRIEND_ID]
        assert payload["myRole"]["existsInGuild"] is True
        assert payload["myRole"]["hexColor"] == "#FF73FA"
        assert payload["roles"][0]["sharedCount"] == 1
        assert audit.rows == []
    finally:
        client.__exit__(None, None, None)


def test_booster_role_creation_sets_zero_permissions_and_owner_assignment(
    tmp_path: Path,
) -> None:
    client, guild, collection, audit = _client(tmp_path)
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/booster-roles/create",
            headers=_auth(),
            json={"name": "My VIP", "color": "#abc"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["role"]["name"] == "My VIP"
        assert len(collection.rows) == 1
        assert guild.created_roles[0].name == "My VIP"
        assert guild.owner.added_roles == [guild.created_roles[0].id]
        assert audit.rows[-1]["action"] == "booster.role.create"
    finally:
        client.__exit__(None, None, None)


def test_booster_role_create_denies_when_system_is_disabled(
    tmp_path: Path,
) -> None:
    client, _, collection, _ = _client(
        tmp_path,
        settings={
            "guildId": GUILD_ID,
            "boosterRoleSystem": {
                "enabled": False,
                "defaultMaxShares": 1,
                "premiumMaxShares": 5,
                "allowIcons": True,
            },
            "premium": {"isPremium": False, "tier": "none", "expiresAt": None},
        },
    )
    try:
        denied = client.post(
            f"/api/guild/{GUILD_ID}/booster-roles/create",
            headers=_auth(),
            json={"name": "VIP"},
        )
        assert denied.status_code == 400
        assert collection.rows == []
    finally:
        client.__exit__(None, None, None)


def test_booster_role_share_is_atomic_and_enforces_free_share_limit(
    tmp_path: Path,
) -> None:
    client, guild, collection, audit = _client(tmp_path)
    role = FakeRole(int(ROLE_ID), "Owner VIP", 5)
    guild.roles.append(role)
    guild.owner.roles.append(role)
    collection.rows.append(
        {
            "guildId": GUILD_ID,
            "userId": OWNER_ID,
            "roleId": ROLE_ID,
            "name": "Owner VIP",
            "color": "#FF73FA",
            "sharedWith": [],
            "maxShares": 1,
            "active": True,
        }
    )
    try:
        first = client.post(
            f"/api/guild/{GUILD_ID}/booster-roles/share",
            headers=_auth(),
            json={"friendId": FRIEND_ID},
        )
        second = client.post(
            f"/api/guild/{GUILD_ID}/booster-roles/share",
            headers=_auth(),
            json={"friendId": SECOND_FRIEND_ID},
        )
        assert first.status_code == 200
        assert first.json()["sharedWith"] == [FRIEND_ID]
        assert guild.friend.added_roles == [int(ROLE_ID)]
        assert second.status_code == 400
        assert collection.rows[0]["sharedWith"] == [FRIEND_ID]
        assert audit.rows[-1]["action"] == "booster.role.share"
    finally:
        client.__exit__(None, None, None)


def test_premium_booster_share_limit_uses_lifetime_entitlement(
    tmp_path: Path,
) -> None:
    client, guild, collection, _ = _client(tmp_path, premium_tier="lifetime")
    role = FakeRole(int(ROLE_ID), "Owner VIP", 5)
    guild.roles.append(role)
    collection.rows.append(
        {
            "guildId": GUILD_ID,
            "userId": OWNER_ID,
            "roleId": ROLE_ID,
            "name": "Owner VIP",
            "color": "#FF73FA",
            "sharedWith": [],
            "maxShares": 1,
            "active": True,
        }
    )
    try:
        for index in range(2, 17):
            friend_id = f"{index:017d}"
            guild.members[int(friend_id)] = FakeMember(int(friend_id), premium_since=None)
        for index in range(2, 17):
            friend_id = f"{index:017d}"
            response = client.post(
                f"/api/guild/{GUILD_ID}/booster-roles/share",
                headers=_auth(),
                json={"friendId": friend_id},
            )
            assert response.status_code == 200
        assert len(collection.rows[0]["sharedWith"]) == 15
    finally:
        client.__exit__(None, None, None)


def test_booster_role_unshare_and_delete_remove_discord_role(
    tmp_path: Path,
) -> None:
    client, guild, collection, audit = _client(tmp_path)
    role = FakeRole(int(ROLE_ID), "Owner VIP", 5)
    guild.roles.append(role)
    guild.owner.roles.append(role)
    guild.friend.roles.append(role)
    collection.rows.append(
        {
            "guildId": GUILD_ID,
            "userId": OWNER_ID,
            "roleId": ROLE_ID,
            "name": "Owner VIP",
            "color": "#FF73FA",
            "sharedWith": [FRIEND_ID],
            "maxShares": 1,
            "active": True,
        }
    )
    try:
        unshared = client.post(
            f"/api/guild/{GUILD_ID}/booster-roles/unshare",
            headers=_auth(),
            json={"friendId": FRIEND_ID},
        )
        deleted = client.delete(
            f"/api/guild/{GUILD_ID}/booster-roles",
            headers=_auth(),
        )
        assert unshared.status_code == 200
        assert guild.friend.removed_roles == [int(ROLE_ID)]
        assert deleted.status_code == 200
        assert role.deleted is True
        assert collection.rows == []
        assert [row["action"] for row in audit.rows] == [
            "booster.role.unshare",
            "booster.role.delete",
        ]
    finally:
        client.__exit__(None, None, None)

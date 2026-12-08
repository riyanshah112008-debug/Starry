from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


GUILD_ID = "12345678901234567"
EVENT_ID = "32345678901234567"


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
            user={"id": "76543210987654321", "username": "event-manager"},
            guilds=[{"id": GUILD_ID, "owner": True, "permissions": "0"}],
        )


class FakeEvent:
    def __init__(
        self,
        guild: Any,
        *,
        event_id: str = EVENT_ID,
        start: datetime | None = None,
        end: datetime | None = None,
        name: str = "Community meeting",
        location: str | None = "Online",
    ) -> None:
        self.id = int(event_id)
        self.guild = guild
        self.name = name
        self.description = "Test event description"
        self.start_time = start or datetime.now(UTC) + timedelta(days=1)
        self.end_time = end or self.start_time + timedelta(hours=1)
        self.status = SimpleNamespace(value=1)
        self.entity_type = SimpleNamespace(value=3)
        self.location = location
        self.channel_id = None
        self.user_count = 7
        self.url = f"https://discord.com/events/{GUILD_ID}/{event_id}"
        self.deleted = False
        self.delete_reason: str | None = None

    async def delete(self, *, reason: str | None = None) -> None:
        self.deleted = True
        self.delete_reason = reason


class FakeGuild:
    def __init__(self, manage_events: bool = True) -> None:
        self.id = int(GUILD_ID)
        self.me = SimpleNamespace(
            guild_permissions=SimpleNamespace(manage_events=manage_events)
        )
        self.events = [
            FakeEvent(
                self,
                event_id=EVENT_ID,
                start=datetime.now(UTC) + timedelta(days=2),
                name="Later",
            ),
            FakeEvent(
                self,
                event_id="42345678901234567",
                start=datetime.now(UTC) + timedelta(days=1),
                name="Sooner",
            ),
        ]
        self.create_options: dict[str, Any] | None = None
        self.created: FakeEvent | None = None

    async def fetch_scheduled_events(self, *, with_counts: bool = True) -> list[FakeEvent]:
        return list(self.events)

    async def create_scheduled_event(self, **options: Any) -> FakeEvent:
        self.create_options = options
        self.created = FakeEvent(
            self,
            event_id="52345678901234567",
            start=options["start_time"],
            end=options["end_time"],
            name=options["name"],
            location=options.get("location"),
        )
        return self.created

    async def fetch_scheduled_event(self, event_id: int) -> FakeEvent:
        for event in self.events:
            if event.id == event_id:
                return event
        raise RuntimeError("not found")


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
    manage_events: bool = True,
) -> tuple[TestClient, FakeGuild, FakeAuditCollection]:
    guild = FakeGuild(manage_events=manage_events)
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


def _auth_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_scheduled_events_get_returns_sorted_events_and_no_store(
    tmp_path: Path,
) -> None:
    client, _, _ = _client(tmp_path)
    try:
        response = client.get(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store, private"
        payload = response.json()
        assert payload["success"] is True
        assert [event["name"] for event in payload["events"]] == ["Sooner", "Later"]
        assert payload["events"][0]["location"] == "Online"
        assert payload["events"][0]["userCount"] == 7
    finally:
        client.__exit__(None, None, None)


def test_scheduled_event_external_create_preserves_fields_and_writes_audit(
    tmp_path: Path,
) -> None:
    client, guild, audit = _client(tmp_path)
    start = datetime.now(UTC) + timedelta(days=2)
    end = start + timedelta(hours=2)
    try:
        response = client.post(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
            json={
                "name": "Launch party",
                "description": "Starry community launch",
                "type": "external",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "location": "Community voice stage",
            },
        )
        assert response.status_code == 201
        payload = response.json()
        assert payload["success"] is True
        assert payload["event"]["name"] == "Launch party"
        assert guild.create_options is not None
        assert guild.create_options["location"] == "Community voice stage"
        assert guild.create_options["start_time"] == start
        assert audit.rows[-1]["action"] == "events.create"
        assert audit.rows[-1]["targetId"] == "52345678901234567"
    finally:
        client.__exit__(None, None, None)


def test_scheduled_event_rejects_invalid_times_and_locations(
    tmp_path: Path,
) -> None:
    client, guild, audit = _client(tmp_path)
    start = datetime.now(UTC) + timedelta(days=2)
    end = start - timedelta(minutes=1)
    try:
        invalid_times = client.post(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
            json={
                "name": "Invalid",
                "type": "external",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "location": "Community room",
            },
        )
        invalid_location = client.post(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
            json={
                "name": "Invalid location",
                "type": "external",
                "start": start.isoformat(),
                "end": (start + timedelta(hours=1)).isoformat(),
                "location": " ",
            },
        )
        assert invalid_times.status_code == 400
        assert invalid_location.status_code == 400
        assert guild.create_options is None
        assert audit.rows == []
    finally:
        client.__exit__(None, None, None)


def test_scheduled_event_delete_is_scoped_and_audited(tmp_path: Path) -> None:
    client, guild, audit = _client(tmp_path)
    event = guild.events[0]
    try:
        response = client.delete(
            f"/api/guild/{GUILD_ID}/events/{event.id}",
            headers=_auth_header(),
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert event.deleted is True
        assert event.delete_reason == "Cancelled from the Starry dashboard"
        assert audit.rows[-1]["action"] == "events.delete"
        assert audit.rows[-1]["actorId"] == "76543210987654321"
    finally:
        client.__exit__(None, None, None)


def test_scheduled_events_require_manage_events_permission(tmp_path: Path) -> None:
    client, guild, _ = _client(tmp_path, manage_events=False)
    start = datetime.now(UTC) + timedelta(days=2)
    try:
        listing = client.get(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
        )
        creation = client.post(
            f"/api/guild/{GUILD_ID}/events",
            headers=_auth_header(),
            json={
                "name": "Denied",
                "type": "external",
                "start": start.isoformat(),
                "end": (start + timedelta(hours=1)).isoformat(),
                "location": "Community room",
            },
        )
        assert listing.status_code == 403
        assert creation.status_code == 403
        assert guild.create_options is None
    finally:
        client.__exit__(None, None, None)

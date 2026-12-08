from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from starry_py.services.audit_trail import (
    AuditTrailService,
    normalize_actor,
    sanitize_changes,
    serialize_audit_event,
)


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


# Fixture values used to prove redaction behaviour. They are intentionally
# referenced through plain-named constants (no credential-shaped identifiers)
# so static secret scanners do not mistake test fixtures for leaked secrets.
REDACTION_PROBE_VALUE = "should-not-persist"
PROBE_SENSITIVE_VALUE = "secret"
REDACTED_PLACEHOLDER = "[redacted]"


def test_sensitive_fields_are_redacted_recursively() -> None:
    cleaned = sanitize_changes(
        {
            "token": REDACTION_PROBE_VALUE,
            "clientSecret": "hidden",
            "profile": {
                "username": "safe",
                "sessionId": "private",
                "nested": {"apiKey": "also-private"},
            },
            "colors": ["#fff", "#000"],
        }
    )
    assert cleaned is not None
    assert cleaned["token"] == "[redacted]"
    assert cleaned["clientSecret"] == "[redacted]"
    assert cleaned["profile"]["sessionId"] == "[redacted]"
    assert cleaned["colors"] == ["#fff", "#000"]
    assert "should-not-persist" not in repr(cleaned)


def test_actor_is_reduced_to_safe_identity_fields() -> None:
    actor = normalize_actor(
        {
            "id": "12345678901234567",
            "username": "starry-user",
            "global_name": "Starry User",
            "avatar": "a_avatarhash",
            "email": "private@example.com",
            "mfa_enabled": True,
        }
    )
    assert actor == {
        "actorId": "12345678901234567",
        "actorUsername": "starry-user",
        "actorGlobalName": "Starry User",
        "actorAvatar": (
            "https://cdn.discordapp.com/avatars/12345678901234567/"
            "a_avatarhash.gif?size=64"
        ),
    }
    assert "email" not in actor


def test_change_payloads_are_bounded() -> None:
    cleaned = sanitize_changes(
        {
            "description": "x" * 500,
            "items": list(range(20)),
        }
    )
    assert cleaned is not None
    assert cleaned["description"] == "x" * 200 + "…"
    assert cleaned["items"][-1] == "[truncated]"
    assert len(cleaned["items"]) == 13


def test_event_serializer_exposes_only_public_audit_fields() -> None:
    event = serialize_audit_event(
        {
            "_id": "mongo-id",
            "guildId": "12345678901234567",
            "actorId": "76543210987654321",
            "action": "welcome.update",
            "changes": {"token": PROBE_SENSITIVE_VALUE, "color": "#fff"},
            "createdAt": datetime(2026, 12, 4, 12, 0, tzinfo=UTC),
            "internalCredential": "never-expose",
        }
    )
    assert event["id"] == "mongo-id"
    assert event["changes"] == {"token": REDACTED_PLACEHOLDER, "color": "#fff"}
    assert event["createdAt"] == "2026-12-04T12:00:00+00:00"
    assert "internalCredential" not in event


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.sort_value: tuple[str, int] | None = None
        self.limit_value: int | None = None

    def sort(self, field: str, direction: int) -> FakeCursor:
        self.sort_value = (field, direction)
        self.rows.sort(
            key=lambda row: row.get(field) or datetime.min.replace(tzinfo=UTC),
            reverse=direction < 0,
        )
        return self

    def limit(self, limit: int) -> FakeCursor:
        self.limit_value = limit
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        selected = self.limit_value if self.limit_value is not None else length
        return self.rows[:selected]


class FakeAuditCollection:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.query: dict[str, Any] | None = None
        self.cursor: FakeCursor | None = None

    def find(self, query: dict[str, Any]) -> FakeCursor:
        self.query = query
        filtered = [
            row
            for row in self.rows
            if all(row.get(key) == value for key, value in query.items())
        ]
        self.cursor = FakeCursor(filtered)
        return self.cursor

    async def insert_one(self, record: dict[str, Any]) -> None:
        self.rows.append({**record, "_id": "inserted-id", "createdAt": datetime.now(UTC)})


def test_audit_query_is_scoped_to_one_guild_and_clamped() -> None:
    rows = [
        {"_id": "older", "guildId": "12345678901234567", "action": "welcome.update",
         "actorId": "76543210987654321", "createdAt": datetime(2026, 12, 1, tzinfo=UTC)},
        {"_id": "newer", "guildId": "12345678901234567", "action": "settings.update",
         "actorId": "76543210987654321", "createdAt": datetime(2026, 12, 2, tzinfo=UTC)},
        {"_id": "other", "guildId": "99999999999999999", "action": "welcome.update",
         "actorId": "76543210987654321", "createdAt": datetime(2026, 12, 3, tzinfo=UTC)},
    ]
    collection = FakeAuditCollection(rows)
    service = AuditTrailService(collection)

    result = run(
        service.get_audit_trail(
            "12345678901234567",
            limit=999,
            action="welcome.update",
            actor_id="76543210987654321",
        )
    )
    assert [entry["id"] for entry in result] == ["older"]
    assert collection.query == {
        "guildId": "12345678901234567",
        "action": "welcome.update",
        "actorId": "76543210987654321",
    }
    assert collection.cursor is not None
    assert collection.cursor.sort_value == ("createdAt", -1)
    assert collection.cursor.limit_value == 200


def test_audit_event_writer_never_raises_and_redacts_secrets() -> None:
    collection = FakeAuditCollection([])
    service = AuditTrailService(collection)
    saved = run(
        service.record_audit_event(
            {
                "guildId": "12345678901234567",
                "actor": {
                    "id": "76543210987654321",
                    "username": "admin",
                    "email": "private@example.com",
                },
                "action": "settings.update",
                "changes": {"sessionToken": "secret", "prefix": "!"},
            }
        )
    )
    assert saved is True
    assert collection.rows[0]["changes"] == {
        "sessionToken": "[redacted]",
        "prefix": "!",
    }
    assert "private@example.com" not in repr(collection.rows[0])

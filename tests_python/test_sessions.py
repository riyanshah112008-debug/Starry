from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any


from starry_py.security.sessions import (
    SESSION_RENEW_WINDOW,
    SESSION_TTL,
    SessionService,
    hash_session_token,
)

# Fixture encrypted-refresh payloads, referenced through plain-named constants
# so secret scanners do not mistake test fixtures for leaked credentials.
ENCRYPTED_REFRESH_SAMPLE = "encrypted-refresh-token"
OLD_ENCRYPTED_REFRESH_SAMPLE = "old-encrypted-refresh"
NEW_ENCRYPTED_REFRESH_SAMPLE = "new-encrypted-refresh"


class MemorySessionCollection:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, Any]]] = []
        self.find_calls = 0
        self.update_calls = 0
        self.delete_calls = 0

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> None:
        self.indexes.append((keys, kwargs))

    async def insert_one(self, document: Any) -> None:
        self.records.append(dict(document))

    async def find_one(self, query: Any) -> dict[str, Any] | None:
        self.find_calls += 1
        for record in self.records:
            if (
                record["tokenHash"] == query["tokenHash"]
                and record["expiresAt"] > query["expiresAt"]["$gt"]
            ):
                return dict(record)
        return None

    async def update_one(self, query: Any, update: Any) -> Any:
        self.update_calls += 1
        for record in self.records:
            if (
                record["tokenHash"] == query["tokenHash"]
                and record["expiresAt"] > query["expiresAt"]["$gt"]
            ):
                record.update(update["$set"])
                return type("Result", (), {"matched_count": 1})()
        return type("Result", (), {"matched_count": 0})()

    async def delete_one(self, query: Any) -> Any:
        self.delete_calls += 1
        for index, record in enumerate(self.records):
            if record["tokenHash"] == query["tokenHash"]:
                self.records.pop(index)
                return type("Result", (), {"deleted_count": 1})()
        return type("Result", (), {"deleted_count": 0})()


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


def test_session_creation_stores_only_hash_and_sets_thirty_day_expiry() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)

    token = run(
        service.create_session(
            user={"id": "discord-user", "username": "test"},
            guilds=[{"id": "guild-a"}],
            discord_refresh_token_encrypted=ENCRYPTED_REFRESH_SAMPLE,
            now=now,
        )
    )

    assert len(token) == 64
    assert collection.records[0]["tokenHash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in repr(collection.records)
    assert collection.records[0]["expiresAt"] == now + SESSION_TTL
    assert collection.records[0]["user"]["id"] == "discord-user"


def test_session_reads_authoritative_storage_on_every_request() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    token = run(
        service.create_session(
            user={"id": "discord-user"},
            guilds=[{"id": "guild-a"}],
            discord_refresh_token_encrypted=None,
            now=now,
        )
    )

    first = run(service.get_session(token, now=now))
    second = run(service.get_session(token, now=now + timedelta(minutes=1)))
    assert first is not None and second is not None
    assert first.user == {"id": "discord-user"}
    assert second.guilds == [{"id": "guild-a"}]
    assert collection.find_calls == 2


def test_session_loads_from_store_and_renews_inside_seven_day_window() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    token = "a" * 64
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    current_expiry = now + SESSION_TTL - SESSION_RENEW_WINDOW
    collection.records.append(
        {
            "tokenHash": hash_session_token(token),
            "user": {"id": "discord-user"},
            "guilds": [],
            "discordRefreshTokenEncrypted": "encrypted-refresh",
            "expiresAt": current_expiry,
        }
    )

    session = run(service.get_session(token, now=now))
    assert session is not None
    assert session.expires_at == now + SESSION_TTL
    assert collection.records[0]["expiresAt"] == now + SESSION_TTL
    assert collection.update_calls == 1


def test_expired_or_invalid_session_tokens_are_denied() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    collection.records.append(
        {
            "tokenHash": hash_session_token("b" * 64),
            "user": {"id": "discord-user"},
            "guilds": [],
            "expiresAt": now - timedelta(seconds=1),
        }
    )

    assert run(service.get_session("b" * 64, now=now)) is None
    assert run(service.get_session(None, now=now)) is None
    assert run(service.get_session("x" * 4097, now=now)) is None
    assert collection.find_calls == 1


def test_session_logout_deletes_hashed_record_and_cache() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    token = run(
        service.create_session(
            user={"id": "discord-user"},
            guilds=[],
            discord_refresh_token_encrypted=None,
            now=now,
        )
    )

    assert run(service.delete_session(token)) is True
    assert collection.records == []
    assert run(service.get_session(token, now=now)) is None


def test_logout_is_visible_to_a_second_application_instance() -> None:
    collection = MemorySessionCollection()
    first_service = SessionService(collection)
    second_service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    token = run(
        first_service.create_session(
            user={"id": "discord-user"},
            guilds=[],
            discord_refresh_token_encrypted=None,
            now=now,
        )
    )

    assert run(second_service.get_session(token, now=now)) is not None
    assert run(first_service.delete_session(token)) is True
    assert run(second_service.get_session(token, now=now)) is None


def test_session_persists_refreshed_guild_snapshot_and_token_rotation() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    token = run(
        service.create_session(
            user={"id": "discord-user"},
            guilds=[{"id": "old-guild"}],
            discord_refresh_token_encrypted=OLD_ENCRYPTED_REFRESH_SAMPLE,
            now=now,
        )
    )

    updated = run(
        service.update_discord_guilds(
            token,
            [{"id": "new-guild", "name": "Updated"}],
            NEW_ENCRYPTED_REFRESH_SAMPLE,
            now=now + timedelta(minutes=1),
        )
    )
    assert updated is True
    assert collection.records[0]["guilds"] == [
        {"id": "new-guild", "name": "Updated"}
    ]
    assert (
        collection.records[0]["discordRefreshTokenEncrypted"]
        == NEW_ENCRYPTED_REFRESH_SAMPLE
    )
    cached = run(service.get_session(token, now=now + timedelta(minutes=2)))
    assert cached is not None
    assert cached.guilds == [{"id": "new-guild", "name": "Updated"}]
    assert cached.discord_refresh_token_encrypted == NEW_ENCRYPTED_REFRESH_SAMPLE


def test_session_guild_refresh_rejects_missing_or_expired_session() -> None:
    collection = MemorySessionCollection()
    service = SessionService(collection)
    assert run(
        service.update_discord_guilds(
            "missing-session",
            [{"id": "guild"}],
            "encrypted-refresh",
        )
    ) is False

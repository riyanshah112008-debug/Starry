from __future__ import annotations

import asyncio
from typing import Any

import pytest

from starry_py.persistence.mongo import (
    MongoConfigurationError,
    MongoRuntime,
    MongoUnavailableError,
    database_name_from_uri,
    resolve_database_name,
)


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        ("mongodb://user:secret@db.example:27017/starry", "starry"),
        ("mongodb+srv://user:secret@cluster.example/starry-prod?retryWrites=true", "starry-prod"),
        ("mongodb://db.example:27017/", None),
        ("mongodb://db.example:27017", None),
    ],
)
def test_database_name_is_parsed_without_exposing_uri_credentials(
    uri: str, expected: str | None
) -> None:
    assert database_name_from_uri(uri) == expected


@pytest.mark.parametrize(
    "uri",
    [
        "",
        "https://example.com/not-mongo",
        "mongodb://",
        "mongodb://db.example/bad.name",
        "mongodb://db.example/bad%2Fname",
    ],
)
def test_malformed_mongo_uris_are_rejected(uri: str) -> None:
    with pytest.raises(MongoConfigurationError):
        database_name_from_uri(uri)


def test_database_name_resolution_requires_explicit_name_when_uri_has_none() -> None:
    uri = "mongodb+srv://user:secret@cluster.example/?retryWrites=true"
    assert resolve_database_name(uri, "starry-prod") == "starry-prod"
    assert resolve_database_name(
        "mongodb://db.example/starry-prod", "starry-prod"
    ) == "starry-prod"
    with pytest.raises(MongoConfigurationError, match="no database path"):
        resolve_database_name(uri)
    with pytest.raises(MongoConfigurationError, match="conflicts"):
        resolve_database_name("mongodb://db.example/other", "starry-prod")


class FakeAdmin:
    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.calls = 0

    async def command(self, command: str) -> dict[str, int]:
        self.calls += 1
        assert command == "ping"
        if self.should_fail:
            raise RuntimeError("simulated unavailable database")
        return {"ok": 1}


class FakeDatabase(dict):
    def __getitem__(self, name: str) -> object:
        return self.setdefault(name, object())


class FakeClient:
    def __init__(self, uri: str, **options: Any) -> None:
        self.uri = uri
        self.options = options
        self.admin = FakeAdmin()
        self.databases: dict[str, FakeDatabase] = {}
        self.closed = False

    def __getitem__(self, name: str) -> dict[str, str]:
        return self.databases.setdefault(name, FakeDatabase())

    async def close(self) -> None:
        self.closed = True


def test_mongo_runtime_connects_and_exposes_explicit_model_collections() -> None:
    made: list[FakeClient] = []

    def factory(uri: str, **options: Any) -> FakeClient:
        client = FakeClient(uri, **options)
        made.append(client)
        return client

    runtime = run(
        MongoRuntime.connect(
            "mongodb://user:secret@db.example/starry",
            client_factory=factory,
        )
    )

    assert runtime.database_name == "starry"
    assert made[0].admin.calls == 1
    assert made[0].options["serverSelectionTimeoutMS"] == 5000
    assert made[0].options["maxPoolSize"] == 10
    assert runtime.oauth_sessions is runtime.collection("oauthsessions")
    assert runtime.oauth_login_grants is runtime.collection("oauthlogingrants")
    assert runtime.oauth_login_handoffs is runtime.collection("oauthloginhandoffs")
    assert runtime.turnstile_token_receipts is runtime.collection("turnstiletokensreceipts")

    run(runtime.close())
    assert made[0].closed is True


def test_mongo_runtime_fails_closed_and_closes_failed_client() -> None:
    made: list[FakeClient] = []

    def factory(uri: str, **options: Any) -> FakeClient:
        client = FakeClient(uri, **options)
        client.admin.should_fail = True
        made.append(client)
        return client

    with pytest.raises(MongoUnavailableError, match="connection check failed"):
        run(
            MongoRuntime.connect(
                "mongodb://user:secret@db.example/starry",
                client_factory=factory,
            )
        )
    assert made[0].closed is True


def test_mongo_runtime_rejects_invalid_collection_names() -> None:
    runtime = run(
        MongoRuntime.connect(
            "mongodb://db.example/starry",
            client_factory=lambda _uri, **_options: FakeClient(_uri, **_options),
        )
    )
    with pytest.raises(ValueError, match="collection name"):
        runtime.collection("oauthsessions; db.dropDatabase()")
    run(runtime.close())


def test_mongo_runtime_from_env_does_not_require_database_credentials_in_code() -> None:
    made: list[FakeClient] = []

    def factory(uri: str, **options: Any) -> FakeClient:
        client = FakeClient(uri, **options)
        made.append(client)
        return client

    runtime = run(
        MongoRuntime.from_env(
            {"MONGO_URI": "mongodb+srv://user:secret@cluster.example/starry-prod"},
            client_factory=factory,
        )
    )
    assert runtime.database_name == "starry-prod"
    run(runtime.close())

    with pytest.raises(MongoConfigurationError, match="MONGO_URI"):
        run(MongoRuntime.from_env({}, client_factory=factory))

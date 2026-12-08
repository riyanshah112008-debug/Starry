from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from urllib.parse import parse_qs

from starry_py.security.oauth import (
    OAUTH_GRANT_TTL,
    consume_oauth_handoff,
    consume_oauth_login_grant,
    hash_handoff_code,
    hash_oauth_state,
    issue_oauth_handoff,
    issue_oauth_login_grant,
)
from starry_py.security.turnstile import (
    SITEVERIFY_URL,
    claim_turnstile_token,
    is_turnstile_configured,
    verify_turnstile,
)

# Fixture verification values, referenced through plain-named constants so
# secret scanners do not mistake test fixtures for leaked credentials.
SAMPLE_TURNSTILE_CREDENTIAL = "secret"
CHALLENGE_PROBE = "challenge-token"
ECHO_GRANT_PROBE = "token"
ECHO_CREDENTIAL_PROBE = "secret"
EMPTY_GRANT_PROBE = ""
PRIVATE_CLOUDFLARE_CREDENTIAL = "private-secret"


class DuplicateKeyError(Exception):
    code = 11000


class MemoryCollection:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, Any]]] = []

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> None:
        self.indexes.append((keys, kwargs))

    async def insert_one(self, document: Any) -> None:
        unique_keys = [key for key, options in self.indexes if options.get("unique")]
        for keys in unique_keys:
            field = keys[0][0]
            if any(existing.get(field) == document.get(field) for existing in self.records):
                raise DuplicateKeyError("duplicate key")
        self.records.append(dict(document))

    async def find_one_and_delete(self, query: Any) -> dict[str, Any] | None:
        for index, record in enumerate(self.records):
            field = next(key for key in query if key != "expiresAt")
            expected = query[field]
            expires_after = query["expiresAt"]["$gt"]
            if record.get(field) == expected and record["expiresAt"] > expires_after:
                return self.records.pop(index)
        return None


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


def test_oauth_state_hash_is_sha256() -> None:
    value = "a" * 48
    assert hash_oauth_state(value) == hashlib.sha256(value.encode()).hexdigest()
    assert value not in hash_oauth_state(value)


def test_oauth_grant_issues_hashed_state_with_ten_minute_ttl() -> None:
    collection = MemoryCollection()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    state = "a" * 48

    result = run(issue_oauth_login_grant(state, collection=collection, now=now))

    assert result == {"success": True}
    assert collection.records[0]["stateHash"] == hash_oauth_state(state)
    assert collection.records[0]["expiresAt"] == now + OAUTH_GRANT_TTL
    assert state not in repr(collection.records)
    assert ([("stateHash", 1)], {"unique": True}) in collection.indexes
    assert ([("expiresAt", 1)], {"expireAfterSeconds": 0}) in collection.indexes


@pytest.mark.parametrize("invalid", ["", "a" * 47, "g" * 48, "A" * 48, 123, None])
def test_oauth_grant_rejects_invalid_state(invalid: object) -> None:
    collection = MemoryCollection()
    result = run(issue_oauth_login_grant(invalid, collection=collection))
    assert result == {"success": False, "reason": "invalid_state"}
    assert not collection.records


def test_oauth_grant_fails_closed_and_handles_duplicate_state() -> None:
    class FailingCollection:
        async def create_index(self, *_args: Any, **_kwargs: Any) -> None:
            raise RuntimeError("unavailable")

    result = run(issue_oauth_login_grant("a" * 48, collection=FailingCollection()))
    assert result == {"success": False, "reason": "grant_store_unavailable"}

    collection = MemoryCollection()
    state = "b" * 48
    assert run(issue_oauth_login_grant(state, collection=collection)) == {"success": True}
    assert run(issue_oauth_login_grant(state, collection=collection)) == {
        "success": False,
        "reason": "duplicate_state",
    }


def test_oauth_grant_consumes_atomically_and_expires() -> None:
    collection = MemoryCollection()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    state = "c" * 48
    run(issue_oauth_login_grant(state, collection=collection, now=now))

    assert run(consume_oauth_login_grant(state, collection=collection, now=now)) is True
    assert run(consume_oauth_login_grant(state, collection=collection, now=now)) is False

    run(issue_oauth_login_grant(state, collection=collection, now=now))
    assert run(
        consume_oauth_login_grant(
            state, collection=collection, now=now + OAUTH_GRANT_TTL + timedelta(seconds=1)
        )
    ) is False


def test_oauth_handoff_is_hashed_single_use_and_validates_decrypted_token() -> None:
    collection = MemoryCollection()
    code = "d" * 64
    session_token = "e" * 64
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    collection.records.append(
        {
            "tokenHash": hash_handoff_code(code),
            "sessionTokenEncrypted": "ciphertext",
            "expiresAt": now + timedelta(minutes=2),
        }
    )

    decrypted = run(
        consume_oauth_handoff(
            code, collection=collection, decrypt=lambda value: session_token, now=now
        )
    )
    assert decrypted == session_token
    assert run(
        consume_oauth_handoff(
            code, collection=collection, decrypt=lambda value: session_token, now=now
        )
    ) is None


@pytest.mark.parametrize("invalid", [None, 12, "", "g" * 64, "A" * 64, "d" * 63, "d" * 65])
def test_oauth_handoff_rejects_invalid_code_without_storage(invalid: object) -> None:
    collection = MemoryCollection()
    result = run(consume_oauth_handoff(invalid, collection=collection, decrypt=lambda x: x))
    assert result is None
    assert not collection.records


def test_turnstile_configuration_requires_both_keys() -> None:
    assert is_turnstile_configured(
        {"TURNSTILE_SITE_KEY": "site-key", "TURNSTILE_SECRET_KEY": SAMPLE_TURNSTILE_CREDENTIAL}
    )
    assert not is_turnstile_configured({"TURNSTILE_SITE_KEY": "site-key"})
    assert not is_turnstile_configured(
        {"TURNSTILE_SECRET_KEY": SAMPLE_TURNSTILE_CREDENTIAL}
    )
    assert not is_turnstile_configured({})


def test_turnstile_posts_to_cloudflare_and_validates_response() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        parsed_form = parse_qs(request.content.decode())
        captured["form"] = {key: values[0] for key, values in parsed_form.items()}
        return httpx.Response(
            200,
            json={"success": True, "hostname": "login.example.com", "action": "login"},
        )

    async def scenario() -> dict[str, Any]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await verify_turnstile(
                token=CHALLENGE_PROBE,
                secret=PRIVATE_CLOUDFLARE_CREDENTIAL,
                hostname="LOGIN.EXAMPLE.COM",
                remote_ip="203.0.113.10",
                client=client,
            )

    assert run(scenario()) == {"success": True}
    assert captured["url"] == SITEVERIFY_URL
    assert captured["form"]["secret"] == PRIVATE_CLOUDFLARE_CREDENTIAL
    assert captured["form"]["response"] == CHALLENGE_PROBE
    assert captured["form"]["remoteip"] == "203.0.113.10"


@pytest.mark.parametrize(
    ("response_data", "expected_reason"),
    [
        ({"success": False}, "challenge_rejected"),
        ({"success": True, "hostname": "attacker.example", "action": "login"}, "hostname_mismatch"),
        ({"success": True, "hostname": "login.example.com", "action": "signup"}, "action_mismatch"),
    ],
)
def test_turnstile_rejects_invalid_cloudflare_responses(
    response_data: dict[str, Any], expected_reason: str
) -> None:
    async def scenario() -> dict[str, Any]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(200, json=response_data)
            )
        ) as client:
            return await verify_turnstile(
                token=ECHO_GRANT_PROBE,
                secret=ECHO_CREDENTIAL_PROBE,
                hostname="login.example.com",
                client=client,
            )

    assert run(scenario()) == {"success": False, "reason": expected_reason}


def test_turnstile_rejects_bad_input_and_network_errors() -> None:
    async def bad_input() -> None:
        assert await verify_turnstile(
            token=EMPTY_GRANT_PROBE, secret=ECHO_CREDENTIAL_PROBE, hostname="example.com"
        ) == {"success": False, "reason": "invalid_token"}
        assert await verify_turnstile(
            token=ECHO_GRANT_PROBE, secret=ECHO_CREDENTIAL_PROBE, hostname=""
        ) == {"success": False, "reason": "invalid_hostname"}

    run(bad_input())

    def failed_request(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=_request)

    async def unavailable() -> dict[str, Any]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(failed_request)) as client:
            return await verify_turnstile(
                token=ECHO_GRANT_PROBE,
                secret=ECHO_CREDENTIAL_PROBE,
                hostname="example.com",
                client=client,
            )

    assert run(unavailable()) == {"success": False, "reason": "verification_unavailable"}


def test_turnstile_token_claims_are_hashed_and_single_use() -> None:
    collection = MemoryCollection()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)

    first = run(claim_turnstile_token("raw-token", collection=collection, now=now))
    second = run(claim_turnstile_token("raw-token", collection=collection, now=now))

    assert first == {"success": True}
    assert second == {"success": False, "reason": "duplicate_token"}
    assert hashlib.sha256(b"raw-token").hexdigest() == collection.records[0]["tokenHash"]
    assert "raw-token" not in repr(collection.records)



def test_oauth_handoff_issuance_stores_hash_and_sixty_second_expiry() -> None:
    collection = MemoryCollection()
    code = "f" * 64
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)

    result = run(
        issue_oauth_handoff(
            code,
            "v1:encrypted-session",
            collection=collection,
            now=now,
        )
    )

    assert result == {"success": True}
    assert collection.records[0]["tokenHash"] == hash_handoff_code(code)
    assert code not in repr(collection.records)
    assert collection.records[0]["expiresAt"] == now + timedelta(minutes=1)


def test_oauth_handoff_issuance_fails_closed_for_bad_input_and_duplicates() -> None:
    collection = MemoryCollection()
    assert run(
        issue_oauth_handoff("bad-code", "cipher", collection=collection)
    ) == {"success": False, "reason": "invalid_handoff_code"}
    assert run(
        issue_oauth_handoff("a" * 64, None, collection=collection)
    ) == {"success": False, "reason": "invalid_session_token"}

    code = "1" * 64
    assert run(issue_oauth_handoff(code, "cipher", collection=collection)) == {
        "success": True
    }
    assert run(issue_oauth_handoff(code, "cipher", collection=collection)) == {
        "success": False,
        "reason": "duplicate_handoff_code",
    }

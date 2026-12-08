from collections.abc import Mapping

import pytest

from starry_py.policies.discord_snowflake import (
    build_birthday_filter,
    require_discord_snowflake,
)
from starry_py.policies.mentions import with_prefix_reply_policy


def test_snowflake_accepts_valid_discord_id_lengths() -> None:
    assert require_discord_snowflake("12345678901234567") == "12345678901234567"
    assert require_discord_snowflake("12345678901234567890") == "12345678901234567890"


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        12345678901234567,
        {},
        {"$ne": None},
        "",
        "not-a-snowflake",
        "123",
        "１２３４５６７８９０１２３４５６７",
        "123456789012345678901",
    ],
)
def test_snowflake_rejects_noncanonical_values(invalid: object) -> None:
    with pytest.raises(TypeError, match="expected a Discord snowflake"):
        require_discord_snowflake(invalid)


def test_birthday_filter_is_validated_and_immutable() -> None:
    result = build_birthday_filter("12345678901234567", "98765432109876543")
    assert isinstance(result, Mapping)
    assert result == {
        "guildId": "12345678901234567",
        "userId": "98765432109876543",
    }
    with pytest.raises(TypeError):
        result["guildId"] = "not-valid"  # type: ignore[index]


def test_birthday_filter_rejects_operator_injection() -> None:
    with pytest.raises(TypeError, match="guild ID"):
        build_birthday_filter({"$ne": None}, "98765432109876543")


def test_prefix_reply_policy_adds_safe_default() -> None:
    result = with_prefix_reply_policy({"content": "Command completed."})
    assert result == {
        "content": "Command completed.",
        "allowedMentions": {"repliedUser": False},
    }


def test_prefix_reply_policy_preserves_explicit_mention_allowlist() -> None:
    original = {
        "content": "<@123> <@&456>",
        "allowedMentions": {
            "parse": ["users"],
            "users": ["123"],
            "roles": ["456"],
            "repliedUser": True,
        },
    }
    safe = with_prefix_reply_policy(original)

    assert safe["allowedMentions"] == {
        "parse": ["users"],
        "users": ["123"],
        "roles": ["456"],
        "repliedUser": False,
    }
    assert original["allowedMentions"]["repliedUser"] is True
    assert safe is not original
    assert safe["allowedMentions"] is not original["allowedMentions"]


def test_prefix_reply_policy_rejects_invalid_payload_shape() -> None:
    with pytest.raises(TypeError, match="payload must be a mapping"):
        with_prefix_reply_policy([])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="allowedMentions must be a mapping"):
        with_prefix_reply_policy({"allowedMentions": ["unexpected"]})

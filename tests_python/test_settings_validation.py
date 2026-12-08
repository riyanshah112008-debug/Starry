from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from starry_py.domain.settings_validation import (
    SettingsValidationError,
    flatten_settings_updates,
    validate_settings_payload,
)


class FakeGuild:
    def __init__(self) -> None:
        self.id = 12345678901234567
        self.roles: dict[int, Any] = {}
        self.channels: dict[int, Any] = {}

    def get_role(self, role_id: int) -> Any:
        return self.roles.get(role_id)

    def get_channel(self, channel_id: int) -> Any:
        return self.channels.get(channel_id)


def test_partial_settings_payload_is_normalized_without_expanding_defaults() -> None:
    guild = FakeGuild()
    result = validate_settings_payload(
        {
            "prefix": " ! ",
            "antinuke": {
                "enabled": False,
                "maxBans": 6,
            },
            "birthdays": {
                "enabled": False,
                "channelId": "",
            },
        },
        guild,
    )
    assert result == {
        "prefix": "!",
        "antinuke": {
            "enabled": False,
            "maxBans": 6,
        },
        "birthdays": {
            "enabled": False,
            "channelId": "",
        },
    }


def test_settings_payload_rejects_premium_and_unknown_top_level_writes() -> None:
    with pytest.raises(SettingsValidationError, match="premium"):
        validate_settings_payload(
            {"premium": {"isPremium": True, "customBotToken": "private"}},
            FakeGuild(),
        )
    with pytest.raises(SettingsValidationError, match="unknownSection"):
        validate_settings_payload({"unknownSection": True}, FakeGuild())


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"prefix": ""}, "prefix"),
        ({"prefix": 123}, "prefix"),
        ({"antinuke": {"enabled": "false"}}, "enabled"),
        ({"antinuke": {"maxBans": 0}}, "maxBans"),
        ({"automod": {"capsThreshold": 101}}, "capsThreshold"),
        ({"verification": {"ageAction": "delete"}}, "ageAction"),
        ({"music": {"defaultFilter": "not-a-filter"}}, "defaultFilter"),
        ({"birthdays": {"enabled": False}}, "birthdays.channelId"),
        (
            {"verification": {"methods": {
                "button": False,
                "captcha": False,
                "math": False,
                "dm": False,
                "rules": False,
            }}},
            "verification.methods",
        ),
    ],
)
def test_settings_payload_rejects_invalid_values(
    payload: dict[str, Any],
    message: str,
) -> None:
    with pytest.raises(SettingsValidationError, match=message):
        validate_settings_payload(payload, FakeGuild())


def test_role_and_channel_references_must_exist_in_the_target_guild() -> None:
    guild = FakeGuild()
    with pytest.raises(SettingsValidationError, match="whitelistedRoles"):
        validate_settings_payload(
            {"antinuke": {"whitelistedRoles": ["22345678901234567"]}},
            guild,
        )
    with pytest.raises(SettingsValidationError, match="birthdays.channelId"):
        validate_settings_payload(
            {"birthdays": {"channelId": "22345678901234567"}},
            guild,
        )


def test_role_reference_rejects_managed_and_everyone_roles() -> None:
    guild = FakeGuild()
    managed = SimpleNamespace(
        id=22345678901234567,
        managed=True,
    )
    guild.roles[managed.id] = managed
    everyone = SimpleNamespace(
        id=guild.id,
        managed=False,
    )
    guild.roles[everyone.id] = everyone

    with pytest.raises(SettingsValidationError, match="normal role"):
        validate_settings_payload(
            {"verification": {"roleId": str(managed.id)}},
            guild,
        )
    with pytest.raises(SettingsValidationError, match="normal role"):
        validate_settings_payload(
            {"verification": {"roleId": str(everyone.id)}},
            guild,
        )


def test_flatten_settings_updates_creates_dotted_mongo_paths() -> None:
    assert flatten_settings_updates(
        {
            "prefix": "!",
            "birthdays": {
                "enabled": True,
                "timezone": "Asia/Kolkata",
            },
        }
    ) == {
        "prefix": "!",
        "birthdays.enabled": True,
        "birthdays.timezone": "Asia/Kolkata",
    }

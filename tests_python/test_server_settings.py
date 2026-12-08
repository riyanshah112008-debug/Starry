from __future__ import annotations

from datetime import UTC, datetime

from starry_py.domain.server_settings import (
    DEFAULT_SERVER_SETTINGS,
    serialize_server_settings,
)


def test_server_settings_defaults_match_existing_schema() -> None:
    settings = serialize_server_settings("12345678901234567", None)

    assert settings["guildId"] == "12345678901234567"
    assert settings["prefix"] == ","
    assert settings["triggerWord"] == "Starry"
    assert settings["antinuke"]["enabled"] is True
    assert settings["automod"]["antiSpam"] is True
    assert settings["logging"]["aiEnabled"] is False
    assert settings["birthdays"]["timezone"] == "Asia/Kolkata"
    assert settings["premium"]["tier"] == "none"
    assert "customBotToken" not in settings["premium"]


def test_server_settings_merge_preserves_known_values_and_nested_defaults() -> None:
    saved = serialize_server_settings(
        "12345678901234567",
        {
            "prefix": "!",
            "birthdays": {
                "enabled": True,
                "timezone": "Asia/Kolkata",
            },
            "premium": {
                "isPremium": True,
                "tier": "pro_cluster",
                "expiresAt": datetime(2027, 1, 1, tzinfo=UTC),
                "customBotToken": "never-return-this",
            },
        },
    )

    assert saved["prefix"] == "!"
    assert saved["birthdays"]["enabled"] is True
    assert saved["birthdays"]["timezone"] == "Asia/Kolkata"
    assert saved["birthdays"]["roleName"] == DEFAULT_SERVER_SETTINGS["birthdays"]["roleName"]
    assert saved["premium"]["isPremium"] is True
    assert saved["premium"]["tier"] == "pro_cluster"
    assert saved["premium"]["expiresAt"] == "2027-01-01T00:00:00+00:00"
    assert "customBotToken" not in saved["premium"]


def test_server_settings_omit_unknown_and_secret_fields_recursively() -> None:
    saved = serialize_server_settings(
        "12345678901234567",
        {
            "unknownAdminFlag": True,
            "antinuke": {
                "enabled": False,
                "secretOverride": "hidden",
            },
            "mediaPerms": {
                "inviteUrl": "https://discord.gg/public",
                "apiKey": "hidden",
            },
        },
    )

    assert saved["antinuke"]["enabled"] is False
    assert "secretOverride" not in saved["antinuke"]
    assert "apiKey" not in saved["mediaPerms"]
    assert "unknownAdminFlag" not in saved

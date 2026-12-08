from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from starry_py.policies.audio_quality import (
    get_discord_guild_bitrate_cap,
    resolve_audio_quality,
)
from starry_py.policies.command_guard import is_executable_command
from starry_py.policies.dashboard_origins import get_dashboard_origins
from starry_py.policies.payment_order_access import can_access_premium_order


def test_premium_level_three_audio_quality_matches_legacy_contract() -> None:
    assert resolve_audio_quality(
        premium=True,
        guild_tier=3,
        guild_maximum_bitrate=384000,
        channel_bitrate=384000,
    ) == {
        "bitrateKbps": 384,
        "bitrate": 384000,
        "premium": True,
        "label": "384 kbps • Premium",
    }


def test_free_audio_profile_is_capped_at_128_kbps() -> None:
    quality = resolve_audio_quality(
        premium=False, guild_tier=3, guild_maximum_bitrate=384000, channel_bitrate=384000
    )
    assert quality["bitrateKbps"] == 128
    assert quality["label"] == "128 kbps"


@pytest.mark.parametrize(
    ("tier", "channel", "expected"),
    [(2, 384000, 256), (0, 384000, 96), (3, 256000, 256), (3, None, 384)],
)
def test_audio_quality_obeys_discord_tier_and_channel_caps(
    tier: int, channel: int | None, expected: int
) -> None:
    assert resolve_audio_quality(
        premium=True, guild_tier=tier, channel_bitrate=channel
    )["bitrateKbps"] == expected


def test_reported_guild_cap_cannot_exceed_discord_tier_cap() -> None:
    assert get_discord_guild_bitrate_cap(2, 384000) == 256000
    assert get_discord_guild_bitrate_cap(3, 384000) == 384000
    assert get_discord_guild_bitrate_cap(2, 0) == 256000
    assert get_discord_guild_bitrate_cap("invalid", 384000) == 96000


def test_dashboard_origin_allowlist_normalizes_exact_origins() -> None:
    defaults = get_dashboard_origins({})
    assert "https://manager-bot-96c07.web.app" in defaults
    assert "https://manager-bot-96c07.firebaseapp.com" in defaults
    assert "https://starry-il8g.onrender.com" in defaults

    configured = get_dashboard_origins(
        {
            "CORS_ORIGINS": "https://custom.example, https://admin.example/",
            "FRONTEND_URL": "https://frontend.example/",
            "PUBLIC_URL": "https://public.example",
            "RENDER_EXTERNAL_URL": "https://bot.example/",
            "CUSTOM_DOMAIN": "starry.example",
            "PUBLIC_BASE_URL": "https://public-base.example/",
        }
    )
    assert {
        "https://custom.example",
        "https://admin.example",
        "https://frontend.example",
        "https://public.example",
        "https://bot.example",
        "https://starry.example",
        "https://public-base.example",
    }.issubset(configured)
    assert "https://attacker.example" not in configured
    assert not any("custom.example.attacker" in origin for origin in configured)


def make_session(user_id: str, guilds: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"user": {"id": user_id}, "guilds": guilds or []}


def test_payment_order_access_only_allows_order_owner() -> None:
    order = {"userId": "user-a", "guildId": None}
    assert can_access_premium_order(order, make_session("user-a"))
    assert not can_access_premium_order(order, make_session("user-b"))


def test_payment_order_access_checks_guild_owner_and_permission_bits() -> None:
    order = {"userId": None, "guildId": "guild-a"}
    assert can_access_premium_order(
        order, make_session("owner", [{"id": "guild-a", "owner": True}])
    )
    assert can_access_premium_order(
        order, make_session("admin", [{"id": "guild-a", "permissions": "8"}])
    )
    assert can_access_premium_order(
        order, make_session("manager", [{"id": "guild-a", "permissions": "32"}])
    )
    assert not can_access_premium_order(
        order, make_session("member", [{"id": "guild-a", "permissions": "0"}])
    )


def test_payment_order_access_denies_missing_and_malformed_identity() -> None:
    order = {"userId": "user-a", "guildId": None}
    assert not can_access_premium_order(order, None)
    assert not can_access_premium_order(order, {"user": {}, "guilds": []})
    assert not can_access_premium_order(
        {"guildId": "guild-a"},
        make_session("user", [{"id": "guild-a", "permissions": "not-a-number"}]),
    )
    assert not can_access_premium_order(
        {"guildId": "guild-a"},
        make_session("user", [{"id": "guild-a", "permissions": {}}]),
    )


def test_bot_owner_can_audit_orders() -> None:
    order = {"userId": "user-a"}
    assert can_access_premium_order(order, make_session("bot-owner"), ["bot-owner"])


def test_prefix_command_guard_requires_callable_handler() -> None:
    assert not is_executable_command(None)
    assert not is_executable_command({})
    assert not is_executable_command({"execute": "not-callable"})
    assert is_executable_command({"execute": lambda: None})

    @dataclass
    class Command:
        execute: Any

    assert is_executable_command(Command(lambda: None))
    assert not is_executable_command(Command(None))


def test_dashboard_origin_allowlist_rejects_wildcards_insecure_and_path_origins() -> None:
    origins = get_dashboard_origins(
        {
            "CORS_ORIGINS": (
                "*, http://attacker.example, https://trusted.example/path, "
                "https://user:pass@host.example"
            ),
            "FRONTEND_URL": "http://localhost:3000/",
        }
    )
    assert "https://trusted.example" not in origins
    assert "http://attacker.example" not in origins
    assert "http://localhost:3000" in origins
    assert "*" not in origins

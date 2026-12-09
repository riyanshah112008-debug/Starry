"""Regression tests for the birthday engine ported from src/modules/birthdayEngine.js."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from starry_py.services.birthday_engine import (
    DEFAULT_BIRTHDAY_MESSAGE,
    DEFAULT_BIRTHDAY_ROLE_COLOR,
    DEFAULT_BIRTHDAY_ROLE_NAME,
    birthday_announcement_filter,
    birthday_role_color,
    birthday_role_name,
    expired_role_filter,
    render_birthday_message,
    role_ping_prefix,
    today_in_zone,
)


def test_zoned_date_matches_node_date_in_zone() -> None:
    when = datetime(2026, 12, 8, 23, 30, tzinfo=UTC)
    utc = today_in_zone("UTC", when)
    assert (utc.year, utc.month, utc.day) == ("2026", 12, 8)
    assert utc.key == "2026-12-08"

    # Tokyo is already on the next calendar day at 23:30 UTC.
    tokyo = today_in_zone("Asia/Tokyo", when)
    assert (tokyo.year, tokyo.month, tokyo.day) == ("2026", 12, 9)
    assert tokyo.key == "2026-12-09"

    # New York is still on 2026-12-08 (EST, UTC-5).
    new_york = today_in_zone("America/New_York", when)
    assert new_york.key == "2026-12-08"


def test_zoned_date_defaults_to_utc_and_pads_fields() -> None:
    when = datetime(2027, 3, 5, 6, 0, tzinfo=UTC)
    info = today_in_zone(None, when)
    assert info.key == "2027-03-05"
    assert info.month == 3
    assert info.day == 5


def test_zoned_date_rejects_unknown_timezones_like_node_intl() -> None:
    with pytest.raises(ValueError):
        today_in_zone("Not/AZone", datetime.now(tz=UTC))


def test_announcement_filter_matches_the_node_query() -> None:
    today = today_in_zone("UTC", datetime(2026, 12, 8, tzinfo=UTC))
    query = birthday_announcement_filter("12345678901234567", today)
    assert query == {
        "guildId": "12345678901234567",
        "month": 12,
        "day": 8,
        "lastAnnouncedDate": {"$ne": "2026-12-08"},
    }


def test_expired_role_filter_matches_the_node_query() -> None:
    query = expired_role_filter("12345678901234567", "2026-12-08")
    assert query == {
        "guildId": "12345678901234567",
        "birthdayRoleGrantedDate": {"$ne": "", "$lt": "2026-12-08"},
        "birthdayRoleId": {"$ne": ""},
    }


def test_birthday_message_rendering_is_case_insensitive_like_node() -> None:
    rendered = render_birthday_message(
        "Happy birthday {USER}! {username} / {Server} loves you",
        user_mention="<@76543210987654321>",
        display_name="Nova",
        server_name="Starry HQ",
    )
    assert rendered == (
        "Happy birthday <@76543210987654321>! Nova / Starry HQ loves you"
    )


def test_default_birthday_message_and_fallbacks() -> None:
    # No template -> the exact Node default message.
    assert render_birthday_message(
        None, user_mention="<@1>", display_name="A", server_name="S"
    ) == DEFAULT_BIRTHDAY_MESSAGE.replace("{user}", "<@1>").replace(
        "{username}", "A"
    ).replace("{server}", "S")
    assert DEFAULT_BIRTHDAY_MESSAGE.startswith("🎂 Happy birthday {user}!")
    # Empty template falls back too (Node ``raw || default``).
    assert (
        render_birthday_message("", user_mention="<@1>", display_name="A", server_name="S")
        != ""
    )


def test_role_name_settings_match_node() -> None:
    assert birthday_role_name(None) == DEFAULT_BIRTHDAY_ROLE_NAME
    assert birthday_role_name({}) == DEFAULT_BIRTHDAY_ROLE_NAME
    assert birthday_role_name({"roleName": "  Party Role  "}) == "Party Role"
    # Overlong names are truncated to 100 characters like Node slice(0, 100).
    long_name = "x" * 150
    assert birthday_role_name({"roleName": long_name}) == "x" * 100
    # A whitespace-only name falls back to the default.
    assert birthday_role_name({"roleName": "   "}) == DEFAULT_BIRTHDAY_ROLE_NAME


def test_role_color_validation_matches_node() -> None:
    assert birthday_role_color({"roleColor": "#FF00AA"}) == "#FF00AA"
    assert birthday_role_color({"roleColor": "#f0a"}) == "#f0a"
    assert birthday_role_color({}) == DEFAULT_BIRTHDAY_ROLE_COLOR
    assert birthday_role_color({"roleColor": "red"}) == DEFAULT_BIRTHDAY_ROLE_COLOR
    assert birthday_role_color({"roleColor": "#12345"}) == DEFAULT_BIRTHDAY_ROLE_COLOR
    assert birthday_role_color(None) == DEFAULT_BIRTHDAY_ROLE_COLOR


def test_role_ping_prefix_matches_node() -> None:
    assert role_ping_prefix("999") == "<@&999> "
    assert role_ping_prefix("") == ""
    assert role_ping_prefix(None) == ""

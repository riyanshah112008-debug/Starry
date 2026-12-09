"""Parity tests for moderation action rules (Node mod.js + advancedMod.js)."""

from __future__ import annotations

import pytest

from starry_py.services.moderation_actions import (
    BAN_DELETE_DAYS_MAX,
    DEFAULT_MOD_REASON,
    DISCORD_INVITE_PATTERN,
    PURGE_MAX_MESSAGES,
    PURGE_MIN_MESSAGES,
    TIMEOUT_MAX_MINUTES,
    TIMEOUT_MIN_MINUTES,
    can_moderate,
    contains_discord_invite,
    generate_case_id,
    timeout_duration_ms,
    validate_ban_delete_days,
    validate_purge_amount,
    with_moderator_suffix,
)


def test_timeout_duration_bounds() -> None:
    assert TIMEOUT_MIN_MINUTES == 1
    assert TIMEOUT_MAX_MINUTES == 40320  # 28 days, Discord platform maximum


def test_timeout_duration_ms() -> None:
    assert timeout_duration_ms(1) == 60_000
    assert timeout_duration_ms(60) == 3_600_000
    assert timeout_duration_ms(40320) == 2_419_200_000


def test_timeout_duration_rejects_out_of_range() -> None:
    for bad in (0, -1, 40321, None, True, "5", 1.5):
        with pytest.raises(ValueError):
            timeout_duration_ms(bad)  # type: ignore[arg-type]


def test_ban_delete_days_bounds() -> None:
    assert BAN_DELETE_DAYS_MAX == 7
    for days in range(0, 8):
        assert validate_ban_delete_days(days) == days


def test_ban_delete_days_rejects_invalid() -> None:
    for bad in (-1, 8, 100, None, False):
        with pytest.raises(ValueError):
            validate_ban_delete_days(bad)  # type: ignore[arg-type]


def test_purge_amount_bounds() -> None:
    assert PURGE_MIN_MESSAGES == 1
    assert PURGE_MAX_MESSAGES == 100
    for amount in (1, 50, 100):
        assert validate_purge_amount(amount) == amount


def test_purge_amount_rejects_invalid() -> None:
    for bad in (0, 101, -5, None, True):
        with pytest.raises(ValueError):
            validate_purge_amount(bad)  # type: ignore[arg-type]


def test_moderator_suffix_default_reason() -> None:
    # Node: `${reason || 'No reason provided'} | By: ${user.tag}`
    assert (
        with_moderator_suffix(None, "mod#0")
        == f"{DEFAULT_MOD_REASON} | By: mod#0"
    )
    assert with_moderator_suffix("", "mod#0") == f"{DEFAULT_MOD_REASON} | By: mod#0"


def test_moderator_suffix_keeps_reason() -> None:
    assert with_moderator_suffix("spamming", "Starry#4381") == (
        "spamming | By: Starry#4381"
    )


def test_can_moderate_owner_bypass() -> None:
    assert can_moderate(
        is_owner=True,
        target_exists=True,
        target_id="999",
        moderator_id="111",
        moderator_top_position=1,
        target_top_position=100,
    )


def test_can_moderate_missing_target() -> None:
    # Node: if the target member is not in the guild, the action proceeds.
    assert can_moderate(
        is_owner=False,
        target_exists=False,
        target_id="999",
        moderator_id="111",
        moderator_top_position=5,
        target_top_position=None,
    )


def test_can_moderate_self_blocked() -> None:
    assert not can_moderate(
        is_owner=False,
        target_exists=True,
        target_id="111",
        moderator_id="111",
        moderator_top_position=5,
        target_top_position=0,
    )


def test_can_moderate_hierarchy_blocked() -> None:
    # Equal position and higher position are both protected.
    assert not can_moderate(
        is_owner=False,
        target_exists=True,
        target_id="999",
        moderator_id="111",
        moderator_top_position=5,
        target_top_position=5,
    )
    assert not can_moderate(
        is_owner=False,
        target_exists=True,
        target_id="999",
        moderator_id="111",
        moderator_top_position=5,
        target_top_position=10,
    )


def test_can_moderate_lower_position_allowed() -> None:
    assert can_moderate(
        is_owner=False,
        target_exists=True,
        target_id="999",
        moderator_id="111",
        moderator_top_position=10,
        target_top_position=4,
    )


def test_generate_case_id_deterministic() -> None:
    # Node: Math.floor(Math.random() * 90000) + 10000
    assert generate_case_id(lambda: 0.0) == 10000
    assert generate_case_id(lambda: 0.99999) == 99999
    assert generate_case_id(lambda: 0.5) == 55000


def test_generate_case_id_default_in_range() -> None:
    for _ in range(50):
        case_id = generate_case_id()
        assert 10000 <= case_id <= 99999


def test_generate_case_id_accepts_rng_callable() -> None:
    import secrets

    rng = secrets.SystemRandom()
    for _ in range(25):
        case_id = generate_case_id(rng.random)
        assert 10000 <= case_id <= 99999


def test_invite_pattern_matches_node_regex() -> None:
    # src/modules/advancedMod.js invite regex
    assert DISCORD_INVITE_PATTERN.pattern == (
        r"(discord\.gg/|discord\.com/invite/)[a-zA-Z0-9-]+"
    )


def test_contains_discord_invite() -> None:
    assert contains_discord_invite("join https://discord.gg/abc")
    assert contains_discord_invite("go to https://discord.com/invite/x-y")
    assert contains_discord_invite("JOIN HTTPS://DISCORD.GG/ABC")
    assert not contains_discord_invite("check https://example.com/page")
    assert not contains_discord_invite("no links here")
    assert not contains_discord_invite("")
    assert not contains_discord_invite(None)

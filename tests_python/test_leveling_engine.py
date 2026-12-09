"""Regression tests for the leveling engine ported from src/modules/leveling.js."""

from __future__ import annotations

import math

from starry_py.services.leveling_engine import (
    DEFAULT_LEVEL_UP_MESSAGE,
    LEGACY_DEFAULT_LEVEL_UP_MESSAGE,
    calculate_level,
    has_custom_level_up_card,
    is_valid_hex_color,
    replace_level_placeholders,
    xp_for_next_level,
)


def test_calculate_level_matches_the_node_formula() -> None:
    # floor(0.1 * sqrt(xp)): exact Node math for known XP values.
    assert calculate_level(0) == 0
    assert calculate_level(99) == 0
    assert calculate_level(100) == 1
    assert calculate_level(10000) == 10
    assert calculate_level(2500) == 5
    for xp in range(0, 100_000, 997):
        assert calculate_level(xp) == math.floor(0.1 * math.sqrt(xp))


def test_calculate_level_fails_safe_on_missing_or_negative_xp() -> None:
    assert calculate_level(None) == 0
    assert calculate_level(-50) == 0


def test_xp_for_next_level_matches_the_node_formula() -> None:
    # ((level + 1) / 0.1) ** 2 — the XP required to reach the next level.
    assert xp_for_next_level(0) == 100.0
    assert xp_for_next_level(1) == 400.0
    assert xp_for_next_level(9) == 10_000.0
    # Round trip: the XP for the next level always lands on that level.
    for level in range(0, 50):
        assert calculate_level(xp_for_next_level(level)) == level + 1


def test_placeholder_replacement_matches_node_outputs() -> None:
    # Node's default template contains '<@{user}>' while the {user} placeholder
    # expands to '<@id>' — the exact (quirky) Node output is preserved for
    # parity; Discord then shows it as plain text instead of a ping.
    rendered = replace_level_placeholders(
        DEFAULT_LEVEL_UP_MESSAGE,
        user_id="76543210987654321",
        username="star",
        server_name="Starry HQ",
        level=7,
        xp=12_345,
        member_count=4321,
    )
    assert rendered == (
        "✨ Level Up! ✨ <@<@76543210987654321>> just hit **Level 7**!"
    )

    # A template that uses the bare {user} placeholder (the common custom case)
    # produces the well-formed mention.
    custom_ping = replace_level_placeholders(
        "{user} just hit **Level {level}**!", user_id="76543210987654321", level=7
    )
    assert custom_ping == "<@76543210987654321> just hit **Level 7**!"

    custom = replace_level_placeholders(
        "{tag} ({username}) on {server}: level {level}, {xp} xp, {count} members",
        user_id="123",
        username="nova",
        tag="nova#0",
        server_name="Galaxy",
        level=3,
        xp=1500,
        member_count=42,
    )
    assert custom == "nova#0 (nova) on Galaxy: level 3, 1,500 xp, 42 members"


def test_placeholder_edge_cases_match_node() -> None:
    # Empty/undefined input yields an empty string, never 'undefined'.
    assert replace_level_placeholders("", user_id="1") == ""
    assert replace_level_placeholders("undefined", user_id="1") == ""
    assert replace_level_placeholders(None, user_id="1") == ""
    # Missing username/tag/server fall back like Node.
    assert (
        replace_level_placeholders("{username}|{tag}|{server}", user_id="1")
        == "User|User|Server"
    )
    # Placeholders are case-sensitive (unlike birthday messages).
    assert replace_level_placeholders("{USER}", user_id="1") == "{USER}"
    # xp grouping uses commas.
    assert replace_level_placeholders("{xp}", user_id="1", xp=1_000_000) == "1,000,000"


def test_default_level_up_messages_are_preserved() -> None:
    assert DEFAULT_LEVEL_UP_MESSAGE == "✨ Level Up! ✨ <@{user}> just hit **Level {level}**!"
    assert LEGACY_DEFAULT_LEVEL_UP_MESSAGE == "**Level Up:** <@{user}>"


def test_hex_color_validation_matches_node() -> None:
    assert is_valid_hex_color("#5865F2")
    assert is_valid_hex_color("#f472b6")
    assert is_valid_hex_color("#abc")
    assert is_valid_hex_color(" #abc ")
    assert not is_valid_hex_color("5865F2")
    assert not is_valid_hex_color("#12")
    assert not is_valid_hex_color("#12345")
    assert not is_valid_hex_color("#1234567")
    assert not is_valid_hex_color("")
    assert not is_valid_hex_color(None)
    assert not is_valid_hex_color("undefined")


def test_custom_card_detection_matches_node_defaults() -> None:
    defaults = {
        "authorName": "LEVEL UP UNLOCKED",
        "title": "Congratulations {user}!",
        "description": (
            "Your active participation in **{server}** has paid off! "
            "You reached **Level {level}**!"
        ),
        "color": "#5865f2",  # case-insensitive comparison in Node
        "footer": "{server} • Leveling System",
        "thumbnail": "avatar",
    }
    assert has_custom_level_up_card(defaults) is False
    assert has_custom_level_up_card({}) is False
    assert has_custom_level_up_card(None) is False

    assert has_custom_level_up_card({**defaults, "title": "Custom!"}) is True
    assert has_custom_level_up_card({**defaults, "color": "#FF0000"}) is True
    assert has_custom_level_up_card({**defaults, "image": " https://x/y.png "}) is True
    assert has_custom_level_up_card({**defaults, "thumbnail": "custom"}) is True
    assert has_custom_level_up_card({**defaults, "authorName": ""}) is False

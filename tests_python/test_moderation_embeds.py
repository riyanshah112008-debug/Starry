"""Parity tests for Wick-style moderation confirmations (Node mod.js flow)."""

from __future__ import annotations

import pytest

from starry.services.moderation_embeds import (
    CONFIRMATION_TIMEOUT_SECONDS,
    STYLE_DANGER,
    STYLE_SUCCESS,
    WICK_ACTIONS,
    build_confirmation_components,
    build_confirmation_embed,
    build_outcome_embed,
    interaction_allowed,
    parse_confirmation_custom_id,
    moderation_emoji,
)


def field_by_name(payload: dict, name: str) -> dict:
    return next(field for field in payload["fields"] if field["name"] == name)


TARGET = {"id": "123456789012345678", "tag": "spammer#0001", "username": "spammer"}
MODERATOR = {"id": "987654321098765432", "tag": "wiz_1st", "username": "wiz_1st"}


def test_every_supported_action_has_wick_branding() -> None:
    assert set(WICK_ACTIONS) == {"ban", "kick", "timeout"}
    for spec in WICK_ACTIONS.values():
        assert spec["emoji"]
        assert spec["label"]
        assert spec["past_title"]
        assert "color" not in spec


def test_confirmation_embed_matches_wick_layout() -> None:
    payload = build_confirmation_embed(
        action="ban",
        target=TARGET,
        moderator=MODERATOR,
        reason="NSFW user",
        case_id=54321,
    )
    assert payload["author"]["name"] == f"{moderation_emoji('ban')} Member Ban Confirmation"
    assert "color" not in payload
    user_field = field_by_name(payload, f"{moderation_emoji('user')} User")
    assert "<@123456789012345678>" in user_field["value"]
    assert "**ID:** `123456789012345678`" in user_field["value"]
    assert "\n" not in user_field["value"]
    mod_field = field_by_name(payload, f"{moderation_emoji('shield')} Moderator")
    assert "<@987654321098765432>" in mod_field["value"]
    assert "**ID:** `987654321098765432`" in mod_field["value"]
    assert "\n" not in mod_field["value"]
    reason_field = field_by_name(payload, f"{moderation_emoji('reason')} Reason")
    assert reason_field["value"] == ">>> NSFW user"
    assert payload["footer"]["text"] == "Starry Moderation Engine \u2022 Case #54321"
    assert payload["timestamp"]


def test_confirmation_embed_includes_duration_only_when_given() -> None:
    without = build_confirmation_embed(action="ban", target=TARGET, case_id=1)
    duration_name = f"{moderation_emoji('timeout')} Duration"
    assert not any(field["name"] == duration_name for field in without["fields"])
    with_duration = build_confirmation_embed(
        action="timeout", target=TARGET, duration="2 hours", case_id=2
    )
    duration = field_by_name(with_duration, f"{moderation_emoji('timeout')} Duration")
    assert duration["value"] == "`2 hours`"
    assert duration["inline"] is True


def test_confirmation_components_are_save_green_cancel_red() -> None:
    row = build_confirmation_components(54321, "ban")
    assert len(row) == 1 and row[0]["type"] == 1
    save, cancel = row[0]["components"]
    assert save == {
        "type": 2,
        "style": STYLE_SUCCESS,
        "label": "Save",
        "custom_id": "wick_ban_save_54321",
    }
    assert cancel["style"] == STYLE_DANGER
    assert cancel["label"] == "Cancel"
    assert cancel["custom_id"] == "wick_ban_cancel_54321"


def test_parse_confirmation_custom_id_round_trip() -> None:
    parsed = parse_confirmation_custom_id("wick_timeout_save_12345")
    assert parsed == {"action": "timeout", "verdict": "save", "case_id": 12345}
    assert parse_confirmation_custom_id("wick_kick_cancel_999") == {
        "action": "kick",
        "verdict": "cancel",
        "case_id": 999,
    }


def test_parse_confirmation_custom_id_rejects_foreign_ids() -> None:
    assert parse_confirmation_custom_id("mp_ban_123") is None
    assert parse_confirmation_custom_id("wick_ban_execute_5") is None
    assert parse_confirmation_custom_id("wick_ban_save_notanumber") is None
    assert parse_confirmation_custom_id("") is None
    assert parse_confirmation_custom_id(None) is None


def test_only_commanding_may_press_buttons() -> None:
    parsed = parse_confirmation_custom_id("wick_ban_save_1")
    assert interaction_allowed(
        parsed, interaction_user_id="987654321098765432", moderator_id="987654321098765432"
    )
    assert not interaction_allowed(
        parsed, interaction_user_id="111111111111111111", moderator_id="987654321098765432"
    )
    assert not interaction_allowed(None, interaction_user_id="1", moderator_id="1")
    assert not interaction_allowed(parsed, interaction_user_id=None, moderator_id="1")


def test_outcome_embed_save_uses_past_title_green() -> None:
    payload = build_outcome_embed(
        action="ban", verdict="save", target=TARGET, moderator=MODERATOR, case_id=54321
    )
    assert payload["author"]["name"] == f"{moderation_emoji('ban')} Member Banned"
    assert payload["color"] == "#2ECC71"
    user_field = field_by_name(payload, f"{moderation_emoji('user')} User")
    moderator_field = field_by_name(payload, f"{moderation_emoji('shield')} Moderator")
    assert "**ID:** `123456789012345678`" in user_field["value"]
    assert "**ID:** `987654321098765432`" in moderator_field["value"]
    assert "\\n" not in user_field["value"]
    assert "\\n" not in moderator_field["value"]
    assert payload["footer"]["text"] == "Starry Moderation Engine \u2022 Case #54321"


def test_outcome_embed_cancel_and_expired_states() -> None:
    cancelled = build_outcome_embed(action="kick", verdict="cancel", case_id=7)
    assert cancelled["author"]["name"] == f"{moderation_emoji('denied')} Member Kick Cancelled"
    assert cancelled["color"] == "#ED4245"
    expired = build_outcome_embed(action="timeout", verdict="expired", case_id=7)
    assert "Expired" in expired["author"]["name"]
    assert expired["color"] == "#747F8D"
    assert not expired["fields"]


def test_unknown_action_or_verdict_raises() -> None:
    with pytest.raises(ValueError):
        build_confirmation_embed(action="nuke", case_id=1)
    with pytest.raises(ValueError):
        build_outcome_embed(action="ban", verdict="maybe")
    with pytest.raises(ValueError):
        build_confirmation_components(1, "warn")


def test_custom_emoji_id_validation_and_fallbacks() -> None:
    assert moderation_emoji('ban') == '🔨'
    valid_env = {"STARRY_EMOJI_BAN_ID": "123456789012345678"}
    assert moderation_emoji("ban", valid_env) == (
        "<:starry_gavel:123456789012345678>"
    )
    assert moderation_emoji('ban', {'STARRY_EMOJI_BAN_ID': 'bad'}) == '🔨'
    with pytest.raises(ValueError):
        moderation_emoji('not-real')


def test_confirmation_timeout_is_wick_snappy() -> None:
    assert CONFIRMATION_TIMEOUT_SECONDS == 60

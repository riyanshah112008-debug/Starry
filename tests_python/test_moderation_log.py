"""Parity tests for the moderation log payload (Node buildStarryLogEmbed)."""

from __future__ import annotations

from datetime import UTC, datetime

from starry_py.services.moderation_log import (
    DEFAULT_LOG_COLOR,
    build_moderation_log,
    parse_moderator_display,
    safe_icon,
)


def field_names(payload: dict) -> list[str]:
    return [field["name"] for field in payload["fields"]]


def field_by_name(payload: dict, name: str) -> dict:
    return next(field for field in payload["fields"] if field["name"] == name)


def test_safe_icon_allows_http_schemes() -> None:
    assert (
        safe_icon("https://cdn.discordapp.com/embed/avatars/0.png")
        == "https://cdn.discordapp.com/embed/avatars/0.png"
    )
    assert safe_icon("http://example.com/icon.png") == "http://example.com/icon.png"
    assert safe_icon("  https://padded.example.com/i.png  ") == (
        "https://padded.example.com/i.png"
    )


def test_safe_icon_rejects_non_http() -> None:
    # Node: only http(s) is accepted, anything else -> undefined.
    assert safe_icon("javascript:alert(1)") is None
    assert safe_icon("data:image/png;base64,AAAA") is None
    assert safe_icon("ftp://files.example.com/i.png") is None
    assert safe_icon("") is None
    assert safe_icon(None) is None


def test_parse_moderator_display_no_moderator() -> None:
    # Node fallback when the executor could not be resolved.
    assert parse_moderator_display(None, None) == "`Audit Log / Discord UI`"
    assert parse_moderator_display({}, None) == "`Audit Log / Discord UI`"


def test_parse_moderator_display_human() -> None:
    display = parse_moderator_display(
        {"id": "111", "tag": "Mod Person#0001", "bot": False}, None
    )
    assert display == "<@111> (`Mod Person#0001`)"


def test_parse_moderator_display_bot_with_mention_in_reason() -> None:
    display = parse_moderator_display(
        {"id": "999", "tag": "Starry#4381", "bot": True},
        "requested by <@123456789012345678>",
    )
    assert display == "<@123456789012345678> (using <@999>)"


def test_parse_moderator_display_bot_with_bare_id_in_reason() -> None:
    display = parse_moderator_display(
        {"id": "999", "tag": "Starry#4381", "bot": True},
        "mod: 123456789012345678",
    )
    assert display == "<@123456789012345678> (using <@999>)"


def test_parse_moderator_display_bot_ignores_self_id() -> None:
    # If the only id found is the bot's own, it is not attributed to a human.
    display = parse_moderator_display(
        {"id": "999", "tag": "Starry#4381", "bot": True},
        "by <@999>",
    )
    assert display.endswith("[Bot]")


def test_parse_moderator_display_bot_with_username_lookup() -> None:
    def lookup(username_lower: str) -> tuple[str, str] | None:
        if username_lower == "real.mod":
            return ("555000555000555000", "Real Mod#0002")
        return None

    display = parse_moderator_display(
        {"id": "999", "tag": "Starry#4381", "bot": True},
        "responsible mod: Real.Mod",
        member_lookup=lookup,
    )
    assert display == "<@555000555000555000> (`Real Mod#0002`) (using <@999>)"


def test_parse_moderator_display_bot_without_match() -> None:
    display = parse_moderator_display(
        {"id": "999", "tag": "Starry#4381", "bot": True},
        "some unrelated reason",
    )
    assert display == "<@999> (`Starry#4381`) [Bot]"


def test_build_moderation_log_defaults() -> None:
    payload = build_moderation_log(title="User Timed Out", emoji="\u26D4")
    assert payload["color"] == DEFAULT_LOG_COLOR == "#ED4245"
    assert payload["author"]["name"] == "\u26D4 User Timed Out"
    assert payload["author"]["icon_url"] is None
    assert payload["footer"]["text"] == "User ID: N/A \u2022 Starry Security Engine"


def test_build_moderation_log_target_field_chain() -> None:
    # Fallback chain: tag -> user.tag -> username -> 'Unknown User'
    target = {
        "id": "888",
        "user": {"tag": "Wrapped Tag#0003"},
        "avatar": "https://cdn.example.com/a.png",
    }
    payload = build_moderation_log(title="Banned", target=target)
    target_field = field_by_name(payload, "\U0001F464 Target User")
    assert "(`Wrapped Tag#0003`)" in target_field["value"]
    assert "**User ID:** `888`" in target_field["value"]
    assert target_field["inline"] is False
    assert payload["author"]["icon_url"] == "https://cdn.example.com/a.png"
    assert payload["footer"]["text"] == "User ID: 888 \u2022 Starry Security Engine"

    nested = {"id": "777", "user": {"tag": "Only Nested#0004"}}
    payload2 = build_moderation_log(title="Kicked", target=nested)
    assert "(`Only Nested#0004`)" in field_by_name(
        payload2, "\U0001F464 Target User"
    )["value"]

    bare = {"id": "666", "username": "plainname"}
    payload3 = build_moderation_log(title="Kicked", target=bare)
    assert "(`plainname`)" in field_by_name(payload3, "\U0001F464 Target User")["value"]

    payload4 = build_moderation_log(title="Kicked", target={"id": "555"})
    assert "(`Unknown User`)" in field_by_name(
        payload4, "\U0001F464 Target User"
    )["value"]


def test_build_moderation_log_fields_and_inline_flags() -> None:
    expires = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
    payload = build_moderation_log(
        title="Timed Out",
        emoji="\u23F3",
        target={"id": "888", "tag": "Target#0005"},
        moderator={"id": "111", "tag": "Mod#0006", "bot": False},
        reason="spamming in general",
        duration="10m",
        expires_at=expires,
        case_id=12345,
    )
    assert field_names(payload) == [
        "\U0001F464 Target User",
        "\U0001F6E1\uFE0F Moderator",
        "\U0001F3F7\uFE0F Case ID",
        "\u23F3 Duration",
        "\u23F0 Until",
        "\U0001F4DD Reason",
    ]
    case_field = field_by_name(payload, "\U0001F3F7\uFE0F Case ID")
    assert case_field["value"] == "`#12345`"
    assert case_field["inline"] is True
    assert field_by_name(payload, "\u23F3 Duration")["value"] == "`10m`"
    assert field_by_name(payload, "\u23F3 Duration")["inline"] is True
    until_field = field_by_name(payload, "\u23F0 Until")
    stamp = int(expires.timestamp())
    assert until_field["value"] == f"<t:{stamp}:F> (<t:{stamp}:R>)"
    assert until_field["inline"] is True
    reason_field = field_by_name(payload, "\U0001F4DD Reason")
    assert reason_field["value"] == ">>> spamming in general"
    assert reason_field["inline"] is False
    moderator_field = field_by_name(payload, "\U0001F6E1\uFE0F Moderator")
    assert moderator_field["value"] == "<@111> (`Mod#0006`)"
    assert moderator_field["inline"] is False


def test_build_moderation_log_extra_fields_appended() -> None:
    payload = build_moderation_log(
        title="Purged",
        extra_fields=[
            {"name": "\U0001F9F9 Messages", "value": "42", "inline": True},
        ],
    )
    assert field_names(payload)[-1] == "\U0001F9F9 Messages"


def test_build_moderation_log_custom_color_and_footer_icon() -> None:
    payload = build_moderation_log(
        title="Custom",
        color="#5865F2",
        guild_icon_url="https://cdn.example.com/guild.png",
        target={"id": "888"},
    )
    assert payload["color"] == "#5865F2"
    assert payload["footer"]["icon_url"] == "https://cdn.example.com/guild.png"

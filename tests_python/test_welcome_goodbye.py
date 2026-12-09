"""Parity tests for welcome/goodbye templating (Node welcome.js + goodbye.js)."""

from __future__ import annotations

from starry_py.services.welcome_goodbye import (
    GOODBYE_DEFAULT_DESCRIPTION,
    GOODBYE_DEFAULT_TITLE,
    WELCOME_DEFAULT_DESCRIPTION,
    WELCOME_DEFAULT_PING,
    WELCOME_DEFAULT_TITLE,
    clean_invite_code,
    goodbye_display_strings,
    render_goodbye_message,
    render_placeholders,
    render_welcome_message,
    welcome_display_strings,
)


def render_welcome(template: str | None) -> str:
    return render_welcome_message(
        template,
        user_id="420000000000000001",
        username="newbie",
        tag="Newbie#0007",
        server_name="Starry Lounge",
        member_count=1234,
    )


def render_goodbye(template: str | None, **overrides) -> str:
    kwargs = {
        "user_id": "420000000000000001",
        "username": "leaver",
        "tag": "Leaver#0008",
        "server_name": "Starry Lounge",
        "member_count": 1233,
    }
    kwargs.update(overrides)
    return render_goodbye_message(template, **kwargs)


def test_placeholder_replacements() -> None:
    text = "{user} {username} {tag} {server} #{count}"
    assert render_placeholders(
        text,
        user_id="420000000000000001",
        username="fray",
        tag="Fray#0009",
        server_name="Starry Lounge",
        member_count=42,
    ) == "<@420000000000000001> fray Fray#0009 Starry Lounge #42"


def test_placeholders_are_case_sensitive() -> None:
    # Node template literals are case-sensitive; uppercase forms stay intact.
    text = "{USER} {Server} {COUNT} {user}"
    assert render_placeholders(
        text,
        user_id="999000999000999001",
        username="fray",
        tag="Fray#0009",
        server_name="Starry Lounge",
        member_count=7,
    ) == "{USER} {Server} {COUNT} <@999000999000999001>"


def test_welcome_defaults_exact_strings() -> None:
    strings = welcome_display_strings(None)
    assert strings["ping"] == WELCOME_DEFAULT_PING
    assert strings["ping"] == (
        "\U0001F4AB Welcome {user}! Grab a seat and enjoy your stay! \U0001F942"
    )
    assert strings["title"] == "\u2728 WELCOME TO {server} \u2728"
    assert strings["description"] == (
        "\U0001F496 Hello {user}! We are so overjoyed to have you join our family!"
        " \U0001F31F"
    )
    assert strings["footer"] == (
        "\u2728 Enjoy your stellar journey in {server}! \u2728"
    )


def test_goodbye_defaults_exact_strings() -> None:
    strings = goodbye_display_strings(None)
    assert strings["title"] == "\U0001F940 FAREWELL FROM {server} \U0001F940"
    assert strings["description"] == GOODBYE_DEFAULT_DESCRIPTION
    assert strings["description"] == (
        "Goodbye {user}! We are sad to see you leave our community. "
        "We wish you the absolute best on your journey! \u2728"
    )


def test_undefined_string_treated_as_unset() -> None:
    # Node truthiness check: settings.x && settings.x !== 'undefined'
    settings = {"pingContent": "undefined", "title": "", "description": "hey {user}"}
    strings = welcome_display_strings(settings)
    assert strings["ping"] == WELCOME_DEFAULT_PING
    assert strings["title"] == WELCOME_DEFAULT_TITLE
    assert strings["description"] == "hey {user}"

    goodbye = goodbye_display_strings({"title": "undefined", "description": None})
    assert goodbye["title"] == GOODBYE_DEFAULT_TITLE
    assert goodbye["description"] == GOODBYE_DEFAULT_DESCRIPTION


def test_custom_settings_override_defaults() -> None:
    strings = welcome_display_strings(
        {
            "pingContent": "yo {user}",
            "title": "hi {server}",
            "description": "desc {count}",
            "footer": "foot",
        }
    )
    assert strings == {
        "ping": "yo {user}",
        "title": "hi {server}",
        "description": "desc {count}",
        "footer": "foot",
    }


def test_welcome_render_no_username_fallback() -> None:
    # Node welcome.js reads member.user.username directly; no 'User' fallback.
    rendered = render_welcome("{user}|{username}|{tag}")
    assert rendered == "<@420000000000000001>|newbie|Newbie#0007"


def test_goodbye_render_falls_back_to_user() -> None:
    # Node goodbye.js falls back to 'User' when username/tag are missing.
    assert render_goodbye("{user}|{username}|{tag}", username=None, tag=None) == (
        "<@420000000000000001>|User|User"
    )


def test_welcome_vs_goodbye_fallback_asymmetry() -> None:
    # Both use the default template when unset, but only goodbye has the
    # 'User' fallback for missing username fields.
    assert render_welcome(None) == WELCOME_DEFAULT_DESCRIPTION.replace(
        "{user}", "<@420000000000000001>"
    ).replace("{server}", "Starry Lounge")
    assert render_goodbye(None, username=None, tag=None) == (
        GOODBYE_DEFAULT_DESCRIPTION.replace(
            "{user}", "<@420000000000000001>"
        ).replace("{server}", "Starry Lounge")
    )


def test_welcome_render_placeholders_in_template() -> None:
    rendered = render_welcome("Welcome {user} to {server}! You are #{count}")
    assert rendered == (
        "Welcome <@420000000000000001> to Starry Lounge! You are #1234"
    )


def test_clean_invite_code() -> None:
    # Node: str.trim().replace(/[`<>\s]/g, '')
    assert clean_invite_code("  abc123  ") == "abc123"
    assert clean_invite_code("< abc >") == "abc"
    assert clean_invite_code("`star ry`") == "starry"
    assert clean_invite_code("a b\tc") == "abc"
    assert clean_invite_code("") == ""
    assert clean_invite_code(None) == ""

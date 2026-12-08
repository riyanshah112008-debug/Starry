"""Regression tests for the AutoMod rules ported from src/modules/automod.js."""

from __future__ import annotations

from starry_py.policies.automod_rules import (
    ChannelAutomodSettings,
    count_emojis,
    evaluate_message,
    find_links,
    is_allowed_url,
)


def test_find_links_matches_the_node_link_pattern() -> None:
    content = "check https://example.com/a and http://b.co/x, plus text"
    assert find_links(content) == ["https://example.com/a", "http://b.co/x,"]
    assert find_links("no links here") == []
    assert find_links("") == []


def test_safe_domains_are_allowed_exactly_like_node() -> None:
    assert is_allowed_url("https://discord.com/channels/1/2")
    assert is_allowed_url("https://cdn.discordapp.com/attachments/1/2/a.png")
    assert is_allowed_url("https://i.imgur.com/abc.gif")
    # Sub-domains of a safe domain are allowed; look-alike hosts are not.
    assert is_allowed_url("https://media.tenor.com/xyz")
    assert not is_allowed_url("https://notdiscord.com/abc")
    assert not is_allowed_url("https://discord.com.evil.example/abc")


def test_media_extensions_and_safe_paths_are_allowed() -> None:
    assert is_allowed_url("https://random-site.example/clip.gif")
    assert is_allowed_url("https://random-site.example/video.mp4.")
    assert is_allowed_url("https://random-site.example/view/123")
    assert is_allowed_url("https://random-site.example/gallery/9")
    assert not is_allowed_url("https://random-site.example/page")
    # Trailing punctuation is stripped before parsing (Node replace(/[.,!?>)]+$/)).
    assert is_allowed_url("https://i.imgur.com/abc.png)")


def test_invalid_urls_fail_closed() -> None:
    assert not is_allowed_url("not-a-url")
    assert not is_allowed_url("")
    assert not is_allowed_url("https://")


def test_emoji_counting_mirrors_custom_and_unicode_patterns() -> None:
    content = "<:starry:123456789012345678> <a:spin:987654321098765432> \U0001F600 \u2705"
    assert count_emojis(content) == 4
    assert count_emojis("plain text") == 0
    # Four emoji is below the Node spam threshold of five.
    assert count_emojis("\U0001F600" * 4) == 4
    assert count_emojis("\U0001F600" * 5) == 5


def test_link_spam_requires_submodule_and_channel_filter_active() -> None:
    content = "join https://evil.example/now"

    # Defaults: guild on, submodules on, channel filter active -> spam.
    verdict = evaluate_message(content)
    assert verdict.link_spam is True
    assert verdict.unauthorized_links == ("https://evil.example/now",)
    assert verdict.timeout_ms == 10 * 60 * 1000
    assert verdict.reason == "Automod: Unauthorized Link Spam"
    assert verdict.should_delete is True

    # Links submodule disabled -> no action (Node getGuildSubmoduleStatus).
    assert evaluate_message(content, links_enabled=False).link_spam is False

    # Channel allows links (stored links=True) -> no action.
    permissive = ChannelAutomodSettings(channel_id="c1", links=True)
    assert evaluate_message(content, channel=permissive).link_spam is False

    # Allowed-domain links are never spam.
    assert evaluate_message("see https://discord.com/abc").link_spam is False


def test_emoji_spam_threshold_and_media_attachment_bypass() -> None:
    spammy = "\U0001F600" * 5
    assert evaluate_message(spammy).emoji_spam is True
    assert evaluate_message(spammy).timeout_ms == 2 * 60 * 1000
    assert evaluate_message("\U0001F600" * 4).emoji_spam is False

    # A media attachment exempts emoji-heavy messages (Node hasMediaAttachment).
    assert (
        evaluate_message(spammy, has_media_attachment=True).emoji_spam is False
    )

    # Emojis submodule disabled -> no action.
    assert evaluate_message(spammy, emojis_enabled=False).emoji_spam is False

    # Channel allows emojis (stored emojis=True) -> no action.
    permissive = ChannelAutomodSettings(channel_id="c1", emojis=True)
    assert evaluate_message(spammy, channel=permissive).emoji_spam is False


def test_guild_disabled_short_circuits_everything() -> None:
    verdict = evaluate_message(
        "https://evil.example/x \U0001F600\U0001F600\U0001F600\U0001F600\U0001F600",
        guild_enabled=False,
    )
    assert verdict.link_spam is False
    assert verdict.emoji_spam is False
    assert verdict.should_delete is False
    assert verdict.timeout_ms is None
    assert verdict.reason is None


def test_both_violations_prefer_the_link_timeout() -> None:
    content = "https://evil.example/x \U0001F600\U0001F600\U0001F600\U0001F600\U0001F600"
    verdict = evaluate_message(content)
    assert verdict.link_spam is True
    assert verdict.emoji_spam is True
    assert verdict.timeout_ms == 10 * 60 * 1000
    assert verdict.reason == "Automod: Unauthorized Link Spam"

"""Pure AutoMod content rules ported from the Node runtime (src/modules/automod.js).

The Node implementation decides link and emoji spam as:

    link_spam  = links_enabled AND channel_links_block AND unauthorized_links >= 1
    emoji_spam = (emojis_enabled AND no_media_attachment AND channel_emoji_block
                  AND emoji_count >= 5)

and allows a link when its host is on the safe-domain list, its path ends with a
media extension, or its path contains a safe media path segment. Staff, owner
and prefix-command bypasses are handled by the caller before evaluation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

LINK_PATTERN = re.compile(r"https?://\S+")

CUSTOM_EMOJI_PATTERN = re.compile(r"<a?:[a-zA-Z0-9_]+:[0-9]+>")

# Mirrors the Node unicode emoji character-class ranges character for character.
UNICODE_EMOJI_PATTERN = re.compile(
    "[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F\U0001F780-\U0001F7FF\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF\U0001FA00-\U0001FA6F\U0001FA70-\U0001FAFF"
    "\u2600-\u26FF\u2700-\u27BF]"
)

TRAILING_PUNCTUATION_PATTERN = re.compile(r"[.,!?>)]+$")

SAFE_DOMAINS: frozenset[str] = frozenset(
    {
        "discord.com",
        "discordapp.com",
        "discordapp.net",
        "klipy.com",
        "klipy.co",
        "tenor.com",
        "tenor.co",
        "tenor.googleapis.com",
        "giphy.com",
        "gph.is",
        "imgur.com",
        "imgur.io",
        "redd.it",
        "reddit.com",
        "twimg.com",
        "gfycat.com",
        "redgifs.com",
        "ezgif.com",
        "gyazo.com",
        "imgflip.com",
        "coub.com",
        "gifdb.com",
        "gifer.com",
        "makeagif.com",
        "streamable.com",
        "catbox.moe",
        "icegif.com",
        "cliply.co",
        "tumblr.com",
        "pinimg.com",
    }
)

MEDIA_EXTENSIONS: tuple[str, ...] = (
    ".gif",
    ".gifv",
    ".webp",
    ".mp4",
    ".webm",
    ".png",
    ".jpg",
    ".jpeg",
)

SAFE_PATH_SEGMENTS: tuple[str, ...] = (
    "/view/",
    "/gifs/",
    "/watch/",
    "/gif/",
    "/gallery/",
    "/clip/",
    "/sticker/",
)

LINK_TIMEOUT_MS = 10 * 60 * 1000
EMOJI_TIMEOUT_MS = 2 * 60 * 1000
EMOJI_SPAM_THRESHOLD = 5


@dataclass(frozen=True, slots=True)
class ChannelAutomodSettings:
    """Channel-level override state.

    Stored booleans mean "filter disabled / content allowed", exactly like the
    Node MongoDB schema: ``links=True`` allows links, ``links=False`` (the
    default) keeps the filter active.
    """

    channel_id: str = ""
    guild_id: str = ""
    links: bool = False
    emojis: bool = False

    @property
    def links_active(self) -> bool:
        return not self.links

    @property
    def emojis_active(self) -> bool:
        return not self.emojis


@dataclass(frozen=True, slots=True)
class AutomodVerdict:
    """Result of evaluating one message against the AutoMod rules."""

    link_spam: bool
    emoji_spam: bool
    unauthorized_links: tuple[str, ...]
    emoji_count: int

    @property
    def should_delete(self) -> bool:
        return self.link_spam or self.emoji_spam

    @property
    def timeout_ms(self) -> int | None:
        if self.link_spam:
            return LINK_TIMEOUT_MS
        if self.emoji_spam:
            return EMOJI_TIMEOUT_MS
        return None

    @property
    def reason(self) -> str | None:
        if self.link_spam:
            return "Automod: Unauthorized Link Spam"
        if self.emoji_spam:
            return "Automod: Emoji Spam"
        return None


def find_links(content: str) -> list[str]:
    """Return every http(s) URL in the message content."""
    return LINK_PATTERN.findall(content or "")


def is_allowed_url(link: str) -> bool:
    """Mirror Node ``isAllowedUrl``: safe domain, media extension or safe path."""
    cleaned = TRAILING_PUNCTUATION_PATTERN.sub("", link or "")
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return False
    if not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    path = parsed.path.lower()

    if host in SAFE_DOMAINS or any(
        host.endswith("." + domain) for domain in SAFE_DOMAINS
    ):
        return True

    if any(path.endswith(extension) for extension in MEDIA_EXTENSIONS):
        return True

    return any(segment in path for segment in SAFE_PATH_SEGMENTS)


def unauthorized_links(content: str) -> list[str]:
    """Links in the content that AutoMod would act on."""
    return [link for link in find_links(content) if not is_allowed_url(link)]


def count_emojis(content: str) -> int:
    """Custom ``<a?:name:id>`` emojis plus unicode emojis, like the Node module."""
    text = content or ""
    return len(CUSTOM_EMOJI_PATTERN.findall(text)) + len(
        UNICODE_EMOJI_PATTERN.findall(text)
    )


def evaluate_message(
    content: str,
    *,
    guild_enabled: bool = True,
    links_enabled: bool = True,
    emojis_enabled: bool = True,
    channel: ChannelAutomodSettings | None = None,
    has_media_attachment: bool = False,
) -> AutomodVerdict:
    """Apply the exact Node decision tree to one message."""
    channel = channel or ChannelAutomodSettings()
    if not guild_enabled:
        return AutomodVerdict(
            link_spam=False,
            emoji_spam=False,
            unauthorized_links=(),
            emoji_count=0,
        )
    found_unauthorized = unauthorized_links(content)
    emoji_total = count_emojis(content)

    link_spam = bool(
        links_enabled
        and channel.links_active
        and found_unauthorized
    )
    emoji_spam = bool(
        emojis_enabled
        and not has_media_attachment
        and channel.emojis_active
        and emoji_total >= EMOJI_SPAM_THRESHOLD
    )
    return AutomodVerdict(
        link_spam=link_spam,
        emoji_spam=emoji_spam,
        unauthorized_links=tuple(found_unauthorized),
        emoji_count=emoji_total,
    )

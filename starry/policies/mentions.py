"""Discord mention-safety policies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def with_prefix_reply_policy(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Disable implicit reply-author pings without mutating the input payload."""
    if not isinstance(payload, Mapping):
        raise TypeError("payload must be a mapping")

    configured_mentions = payload.get("allowedMentions")
    if configured_mentions is None:
        configured_mentions = {}
    if not isinstance(configured_mentions, Mapping):
        raise TypeError("allowedMentions must be a mapping")

    return {
        **payload,
        "allowedMentions": {
            **configured_mentions,
            "repliedUser": False,
        },
    }

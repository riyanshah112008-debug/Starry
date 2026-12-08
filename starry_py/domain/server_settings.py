"""Safe Python defaults and serialization for the existing ServerSettings model."""

from __future__ import annotations

import re
from collections.abc import Mapping
from copy import deepcopy
from datetime import date, datetime
from typing import Any


SENSITIVE_SETTING_KEY = re.compile(
    r"(token|secret|password|passwd|authorization|cookie|session|credential|api[_-]?key)",
    re.IGNORECASE,
)

DEFAULT_SERVER_SETTINGS: dict[str, Any] = {
    "prefix": ",",
    "triggerWord": "Starry",
    "language": "en",
    "botAvatar": "",
    "antinuke": {
        "enabled": True,
        "maxChannelDeletions": 3,
        "maxRoleDeletions": 3,
        "maxBans": 3,
        "maxKicks": 3,
        "blockUnapprovedBots": True,
        "blockWebhookCreation": True,
        "quarantineRoleId": "",
        "action": "quarantine",
        "whitelistedUsers": [],
        "whitelistedRoles": [],
        "panicLockdown": False,
    },
    "automod": {
        "enabled": True,
        "antiSpam": True,
        "spamThreshold": 5,
        "antiMassPing": True,
        "pingLimit": 5,
        "antiInvite": True,
        "antiLink": False,
        "antiScam": True,
        "antiCaps": False,
        "capsThreshold": 70,
        "antiEmojiSpam": False,
        "emojiLimit": 6,
        "ghostPingDetector": True,
        "ignoredChannels": [],
        "ignoredRoles": [],
        "punishment": "timeout",
    },
    "verification": {
        "enabled": False,
        "roleId": "",
        "unverifiedRoleId": "",
        "channelId": "",
        "logChannelId": "",
        "minAccountAgeDays": 3,
        "ageAction": "reject",
        "requireAvatar": False,
        "requireRules": False,
        "rulesText": "",
        "methods": {
            "button": True,
            "captcha": True,
            "math": True,
            "dm": True,
            "rules": True,
        },
        "autoKickUnverifiedMinutes": 0,
    },
    "autorole": {
        "memberRoles": [],
        "botRoles": [],
        "stickyRoles": True,
    },
    "logging": {
        "enabled": True,
        "aiEnabled": False,
        "moderationEnabled": True,
        "messagesEnabled": True,
        "membersEnabled": True,
        "voiceEnabled": True,
        "serverEnabled": True,
        "aiLogChannel": "",
        "modLogChannel": "",
        "messageLogChannel": "",
        "voiceLogChannel": "",
        "memberLogChannel": "",
        "serverLogChannel": "",
    },
    "music": {
        "defaultVolume": 100,
        "is247": False,
        "voiceChannelId": "",
        "djRoleId": "",
        "defaultFilter": "clear",
    },
    "birthdays": {
        "enabled": False,
        "channelId": "",
        "mentionRoleId": "",
        "autoRoleEnabled": True,
        "roleId": "",
        "roleName": "🎂 Birthday Star",
        "roleColor": "#F472B6",
        "message": (
            "🎂 Happy birthday {user}! We hope your day is full of joy, "
            "laughter and lovely surprises. 💖"
        ),
        "timezone": "Asia/Kolkata",
    },
    "tickets": {
        "enabled": False,
        "categoryId": "",
        "supportRoleId": "",
        "transcriptsChannel": "",
        "panelChannelId": "",
    },
    "premium": {
        "isPremium": False,
        "tier": "none",
        "expiresAt": None,
        "activatedBy": None,
    },
    "embedTheme": {
        "color": "#5865F2",
        "footer": "",
        "footerIcon": "",
        "authorName": "",
        "authorIcon": "",
    },
    "boosterRoleSystem": {
        "enabled": True,
        "anchorRoleId": "",
        "logChannelId": "",
        "defaultMaxShares": 1,
        "premiumMaxShares": 5,
        "allowIcons": True,
        "gracePeriodDays": 3,
    },
    "colorRoleSystem": {
        "enabled": True,
        "mode": "shared",
        "anchorRoleId": "",
        "allowEveryone": True,
        "allowedRoles": [],
    },
    "mediaPerms": {
        "enabled": True,
        "roleId": "",
        "inviteUrl": "",
        "requireOnline": True,
        "allowIdleDnd": False,
        "boosterPerk": True,
        "logChannelId": "",
    },
}


def _merge_known(default: Any, supplied: Any) -> Any:
    if isinstance(default, Mapping):
        merged = deepcopy(dict(default))
        if isinstance(supplied, Mapping):
            for key, value in supplied.items():
                if key in merged:
                    merged[key] = _merge_known(merged[key], value)
        return merged
    if isinstance(default, list):
        return list(supplied) if isinstance(supplied, list) else deepcopy(default)
    if default is None:
        if supplied is None or isinstance(supplied, (str, bool, int, float, datetime, date)):
            return deepcopy(supplied)
        return None
    if supplied is None:
        return deepcopy(default)
    if isinstance(default, bool):
        return supplied if isinstance(supplied, bool) else deepcopy(default)
    if isinstance(default, int) and not isinstance(default, bool):
        valid_integer = isinstance(supplied, int) and not isinstance(supplied, bool)
        return supplied if valid_integer else deepcopy(default)
    if isinstance(default, str):
        return supplied if isinstance(supplied, str) else deepcopy(default)
    return deepcopy(default)


def _safe_value(value: Any, depth: int = 0) -> Any:
    if depth > 8:
        return None
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {
            str(key): _safe_value(nested, depth + 1)
            for key, nested in value.items()
            if not SENSITIVE_SETTING_KEY.search(str(key))
        }
    if isinstance(value, list):
        return [_safe_value(item, depth + 1) for item in value[:500]]
    return None


def serialize_server_settings(
    guild_id: str,
    document: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Build a schema-compatible settings payload while excluding credentials."""
    settings = deepcopy(DEFAULT_SERVER_SETTINGS)
    if isinstance(document, Mapping):
        supplied = _merge_known(settings, document)
        if isinstance(supplied, dict):
            settings = supplied
    settings["guildId"] = guild_id
    return _safe_value(settings)

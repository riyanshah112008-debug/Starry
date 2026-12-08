"""Validation and safe flattening for dashboard ServerSettings updates."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord

from starry_py.domain.server_settings import DEFAULT_SERVER_SETTINGS


SNOWFLAKE_PATTERN = re.compile(r"[0-9]{17,20}")
HEX_COLOR_PATTERN = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)
AUDIO_FILTERS = {
    "clear",
    "flat",
    "empowering",
    "bass",
    "bassboost",
    "8d",
    "nightcore",
    "daycore",
    "vaporwave",
    "lofi",
    "reverb",
    "karaoke",
    "surround",
    "electronic",
    "soft",
    "radio",
    "treble",
    "pop",
}


class SettingsValidationError(ValueError):
    """Raised when a dashboard settings payload violates the schema or guild boundary."""


def _invalid(path: str, reason: str) -> SettingsValidationError:
    return SettingsValidationError(f"{path}: {reason}")


def _validate_snowflake(value: str, path: str) -> None:
    if not SNOWFLAKE_PATTERN.fullmatch(value):
        raise _invalid(path, "must be a valid Discord ID")


def _validate_role(value: str, path: str, guild: Any) -> None:
    if not value:
        return
    _validate_snowflake(value, path)
    role = guild.get_role(int(value))
    if role is None or role.managed or int(role.id) == int(guild.id):
        raise _invalid(path, "must reference a normal role in this server")


def _validate_channel(value: str, path: str, guild: Any) -> None:
    if not value:
        return
    _validate_snowflake(value, path)
    channel = guild.get_channel(int(value))
    if channel is None:
        raise _invalid(path, "must reference a channel in this server")

    lowered = path.lower()
    if "voicechannelid" in lowered:
        valid = isinstance(channel, (discord.VoiceChannel, discord.StageChannel))
    elif lowered.endswith("categoryid"):
        valid = isinstance(channel, discord.CategoryChannel)
    else:
        valid = (
            isinstance(channel, (discord.TextChannel, discord.Thread))
            and callable(getattr(channel, "send", None))
        )
    if not valid:
        raise _invalid(path, "must reference the correct channel type in this server")


def _max_length(path: str) -> int:
    key = path.rsplit(".", 1)[-1]
    limits = {
        "prefix": 3,
        "triggerWord": 32,
        "roleName": 100,
        "message": 1000,
        "rulesText": 1800,
        "footer": 2048,
        "authorName": 256,
        "inviteUrl": 500,
        "timezone": 64,
    }
    if key in limits:
        return limits[key]
    if key in {"footerIcon", "authorIcon"}:
        return 500
    return 200


def _validate_string(value: Any, path: str, guild: Any) -> str:
    if not isinstance(value, str):
        raise _invalid(path, "must be text")
    normalized = value.strip()
    if len(normalized) > _max_length(path):
        raise _invalid(path, f"must be at most {_max_length(path)} characters")

    key = path.rsplit(".", 1)[-1]
    if key.endswith("RoleId") or key in {
        "roleId",
        "anchorRoleId",
        "supportRoleId",
        "djRoleId",
        "quarantineRoleId",
    }:
        _validate_role(normalized, path, guild)
    elif key.endswith("ChannelId") or key.endswith("Channel") or key in {
        "channelId",
        "logChannelId",
        "transcriptsChannel",
        "panelChannelId",
        "categoryId",
    }:
        _validate_channel(normalized, path, guild)
    elif key in {"color", "roleColor"} and normalized:
        if not HEX_COLOR_PATTERN.fullmatch(normalized):
            raise _invalid(path, "must be a 3- or 6-digit hex color")
    elif key == "timezone":
        try:
            ZoneInfo(normalized)
        except (ZoneInfoNotFoundError, ValueError):
            raise _invalid(path, "must be a valid IANA timezone") from None
    elif key in {"footerIcon", "authorIcon"} and normalized:
        try:
            parsed = urlsplit(normalized)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("invalid URL")
        except ValueError:
            raise _invalid(path, "must be a valid HTTP or HTTPS URL") from None
    elif key == "inviteUrl" and normalized:
        try:
            parsed = urlsplit(
                normalized if "://" in normalized else f"https://{normalized}"
            )
            if (
                parsed.scheme != "https"
                or parsed.hostname
                not in {
                    "discord.gg",
                    "www.discord.gg",
                    "discord.com",
                    "www.discord.com",
                }
            ):
                raise ValueError("invalid invite URL")
        except ValueError:
            raise _invalid(path, "must be a valid Discord invite URL") from None
    return normalized


def _validate_number(value: Any, path: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _invalid(path, "must be a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise _invalid(path, "must be finite")
    if not isinstance(value, int) and not value.is_integer():
        raise _invalid(path, "must be a whole number")
    number = int(value)
    key = path.rsplit(".", 1)[-1]
    ranges = {
        "maxChannelDeletions": (1, 50),
        "maxRoleDeletions": (1, 50),
        "maxBans": (1, 50),
        "maxKicks": (1, 50),
        "spamThreshold": (1, 50),
        "pingLimit": (1, 50),
        "capsThreshold": (1, 100),
        "emojiLimit": (1, 50),
        "minAccountAgeDays": (0, 3650),
        "autoKickUnverifiedMinutes": (0, 10080),
        "defaultVolume": (1, 150),
        "defaultMaxShares": (1, 10),
        "premiumMaxShares": (1, 50),
        "gracePeriodDays": (0, 30),
    }
    low, high = ranges.get(key, (0, 1_000_000))
    if not low <= number <= high:
        raise _invalid(path, f"must be between {low} and {high}")
    return number


def _validate_value(default: Any, value: Any, path: str, guild: Any) -> Any:
    if isinstance(default, Mapping):
        if not isinstance(value, Mapping):
            raise _invalid(path, "must be an object")
        unknown = set(value) - set(default)
        if unknown:
            bad_key = sorted(str(key) for key in unknown)[0]
            raise _invalid(path, f"contains unsupported setting {bad_key!r}")
        return {
            key: _validate_value(default[key], nested, f"{path}.{key}", guild)
            for key, nested in value.items()
        }

    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise _invalid(path, "must be true or false")
        return value

    if isinstance(default, int) and not isinstance(default, bool):
        return _validate_number(value, path)

    if isinstance(default, str):
        normalized = _validate_string(value, path, guild)
        key = path.rsplit(".", 1)[-1]
        choices = {
            "ageAction": {"warn", "quarantine", "reject"},
            "action": {"quarantine", "timeout", "kick", "ban"},
            "punishment": {"timeout", "delete", "warn", "kick", "ban"},
            "mode": {"shared", "profile", "personal"},
            "defaultFilter": AUDIO_FILTERS,
        }
        if key in choices and normalized not in choices[key]:
            raise _invalid(path, "must be one of the supported values")
        return normalized

    if isinstance(default, list):
        if not isinstance(value, list) or len(value) > 100:
            raise _invalid(path, "must be a list of at most 100 values")
        key = path.rsplit(".", 1)[-1]
        result: list[str] = []
        for index, item in enumerate(value):
            if not isinstance(item, str):
                raise _invalid(f"{path}[{index}]", "must be text")
            normalized = item.strip()
            _validate_snowflake(normalized, f"{path}[{index}]")
            if key in {
                "memberRoles",
                "botRoles",
                "whitelistedRoles",
                "ignoredRoles",
                "allowedRoles",
            }:
                _validate_role(normalized, f"{path}[{index}]", guild)
            elif key in {"ignoredChannels"}:
                _validate_channel(normalized, f"{path}[{index}]", guild)
            result.append(normalized)
        return result

    raise _invalid(path, "has an unsupported schema type")


def validate_settings_payload(payload: Any, guild: Any) -> dict[str, Any]:
    """Validate supported updates and return only explicitly supplied fields."""
    if not isinstance(payload, Mapping):
        raise SettingsValidationError("Settings payload must be an object")

    allowed_top_level = {
        "prefix",
        "triggerWord",
        "antinuke",
        "automod",
        "verification",
        "autorole",
        "logging",
        "music",
        "birthdays",
        "tickets",
        "embedTheme",
        "boosterRoleSystem",
        "colorRoleSystem",
        "mediaPerms",
    }
    unknown = set(payload) - allowed_top_level
    if unknown:
        bad_key = sorted(str(key) for key in unknown)[0]
        raise SettingsValidationError(f"Unsupported settings section {bad_key!r}")

    normalized: dict[str, Any] = {}
    for key, value in payload.items():
        if key in {"prefix", "triggerWord"}:
            default_value = DEFAULT_SERVER_SETTINGS.get(key)
            normalized[key] = _validate_value(default_value, value, key, guild)
            if not normalized[key]:
                raise _invalid(key, "cannot be empty")
        else:
            default_section = DEFAULT_SERVER_SETTINGS[key]
            normalized[key] = _validate_value(
                default_section,
                value,
                key,
                guild,
            )

    birthdays = normalized.get("birthdays")
    if birthdays and birthdays.get("enabled") and not birthdays.get("channelId"):
        raise _invalid("birthdays.channelId", "is required before birthdays can be enabled")

    verification = normalized.get("verification")
    if verification:
        methods = verification.get("methods")
        if methods and not any(methods.values()):
            raise _invalid("verification.methods", "enable at least one verification method")

    return normalized


def flatten_settings_updates(
    values: Mapping[str, Any],
    *,
    prefix: str = "",
) -> dict[str, Any]:
    """Flatten a validated payload into MongoDB dotted $set fields."""
    flattened: dict[str, Any] = {}
    for key, value in values.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, Mapping):
            flattened.update(flatten_settings_updates(value, prefix=path))
        else:
            flattened[path] = value
    return flattened

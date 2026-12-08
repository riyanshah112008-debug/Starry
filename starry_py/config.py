"""Validated environment configuration for the Python runtime."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class ConfigurationError(ValueError):
    """Raised when a runtime environment value is invalid."""


def _as_bool(value: str | None, *, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(
        "Boolean environment values must be true/false, 1/0, yes/no, or on/off"
    )


@dataclass(frozen=True, slots=True)
class Settings:
    """Non-secret application settings plus private values read from environment."""

    port: int
    bind_host: str
    discord_token: str | None = field(repr=False)
    enable_discord_bot: bool
    enable_mongo: bool
    mongo_uri: str | None = field(repr=False)
    mongo_database: str | None
    command_prefix: str
    discord_members_intent: bool
    discord_message_content_intent: bool
    public_dir: Path
    discord_client_id: str
    discord_client_secret: str | None = field(repr=False)
    discord_redirect_uri: str | None
    public_base_url: str | None
    trust_render_proxy: bool
    turnstile_site_key: str | None
    turnstile_secret_key: str | None = field(repr=False)
    session_encryption_key: str | None = field(repr=False)
    bot_owner_ids: frozenset[str]
    spotify_client_id: str
    spotify_client_secret: str | None = field(repr=False)
    spotify_redirect_uri: str | None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environ is None else environ
        raw_port = env.get("PORT", "10000").strip()
        try:
            port = int(raw_port)
        except (TypeError, ValueError) as exc:
            raise ConfigurationError("PORT must be an integer between 1 and 65535") from exc
        if not 1 <= port <= 65535:
            raise ConfigurationError("PORT must be an integer between 1 and 65535")

        # The HTTP bind address defaults to loopback so a bare local run never
        # exposes the service. Container deployments set HOST=0.0.0.0 in the
        # Dockerfile, which is the only place an all-interfaces bind belongs.
        bind_host = (env.get("HOST") or "").strip() or "127.0.0.1"

        token = (
            env.get("DISCORD_TOKEN")
            or env.get("BOT_TOKEN")
            or env.get("TOKEN")
            or ""
        ).strip()
        prefix = env.get("DEFAULT_PREFIX", ",")
        if not prefix or len(prefix) > 8:
            raise ConfigurationError("DEFAULT_PREFIX must contain between 1 and 8 characters")

        repository_root = Path(__file__).resolve().parents[1]
        public_dir = Path(
            env.get("STARRY_PUBLIC_DIR", str(repository_root / "public"))
        ).resolve()
        custom_domain = (env.get("CUSTOM_DOMAIN") or "").strip()
        if custom_domain and "://" not in custom_domain:
            custom_domain = "https://" + custom_domain
        public_base_url = (
            env.get("RENDER_EXTERNAL_URL")
            or env.get("PUBLIC_BASE_URL")
            or custom_domain
            or ""
        ).strip().rstrip("/") or None

        owner_ids = {
            "1465049039153135639",
            "1257676837249617971",
        }
        for key in ("OWNER_ID", "OWNER_IDS"):
            owner_ids.update(
                item.strip()
                for item in env.get(key, "").split(",")
                if item.strip()
            )

        return cls(
            port=port,
            bind_host=bind_host,
            discord_token=token or None,
            enable_discord_bot=_as_bool(env.get("STARRY_ENABLE_DISCORD_BOT")),
            enable_mongo=_as_bool(env.get("STARRY_ENABLE_MONGO")),
            mongo_uri=(env.get("MONGO_URI") or "").strip() or None,
            mongo_database=(env.get("STARRY_MONGO_DATABASE") or "").strip() or None,
            command_prefix=prefix,
            discord_members_intent=_as_bool(env.get("DISCORD_MEMBERS_INTENT")),
            discord_message_content_intent=_as_bool(
                env.get("DISCORD_MESSAGE_CONTENT_INTENT")
            ),
            public_dir=public_dir,
            discord_client_id=(
                env.get("CLIENT_ID")
                or env.get("APPLICATION_ID")
                or env.get("DISCORD_CLIENT_ID")
                or "1513589513648345368"
            ).strip(),
            discord_client_secret=(
                env.get("CLIENT_SECRET")
                or env.get("DISCORD_CLIENT_SECRET")
                or ""
            ).strip() or None,
            discord_redirect_uri=(env.get("DISCORD_REDIRECT_URI") or "").strip() or None,
            public_base_url=public_base_url,
            trust_render_proxy=_as_bool(env.get("RENDER")),
            turnstile_site_key=(env.get("TURNSTILE_SITE_KEY") or "").strip() or None,
            turnstile_secret_key=(env.get("TURNSTILE_SECRET_KEY") or "").strip() or None,
            session_encryption_key=(env.get("SESSION_ENCRYPTION_KEY") or "").strip() or None,
            bot_owner_ids=frozenset(owner_ids),
            spotify_client_id=(env.get("SPOTIFY_CLIENT_ID") or "").strip(),
            spotify_client_secret=(env.get("SPOTIFY_CLIENT_SECRET") or "").strip() or None,
            spotify_redirect_uri=(env.get("SPOTIFY_REDIRECT_URI") or "").strip() or None,
        )

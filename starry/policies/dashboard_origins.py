"""Trusted dashboard origin policy."""

from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlsplit


# The free clean entry domains are Cloudflare Pages subdomains: Cloudflare
# serves the static website and proxies the live-backend prefixes to Render
# through the same-origin Function. Trusted by default so browser Origin
# checks pass the moment a Pages deployment goes live. See
# docs/FREE_DOMAIN_SETUP.md.
DEFAULT_DASHBOARD_ORIGINS = frozenset(
    {
        "https://manager-bot-96c07.web.app",
        "https://manager-bot-96c07.firebaseapp.com",
        "https://starry-3n9.pages.dev",
        "https://starrybot.pages.dev",
        "https://starry-il8g.onrender.com",
    }
)


def _normalize_origin(value: str) -> str | None:
    """Accept exact HTTPS origins only, plus loopback HTTP for local development."""
    candidate = value.strip().rstrip("/")
    if not candidate or candidate == "*":
        return None
    try:
        parsed = urlsplit(candidate)
        if (
            not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            return None
        is_loopback = parsed.hostname.lower() in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and is_loopback
        ):
            return None
        port = parsed.port
        default_port = 443 if parsed.scheme == "https" else 80
        host = parsed.hostname.lower()
        authority = f"[{host}]" if ":" in host else host
        if port is not None and port != default_port:
            authority = f"{authority}:{port}"
        return f"{parsed.scheme}://{authority}"
    except ValueError:
        return None


def get_dashboard_origins(env: Mapping[str, str] | None = None) -> set[str]:
    """Build a normalized exact-origin allowlist without wildcard or path matching."""
    values = os.environ if env is None else env
    candidates: list[str] = list(DEFAULT_DASHBOARD_ORIGINS)
    origin_keys = (
        "CORS_ORIGINS",
        "FRONTEND_URL",
        "PUBLIC_URL",
        "PUBLIC_BASE_URL",
        "RENDER_EXTERNAL_URL",
        "CUSTOM_DOMAIN",
    )
    for key in origin_keys:
        raw_value = values.get(key, "")
        for candidate in str(raw_value or "").split(","):
            candidate = candidate.strip()
            if key == "CUSTOM_DOMAIN" and candidate and "://" not in candidate:
                candidate = "https://" + candidate
            candidates.append(candidate)

    normalized = {_normalize_origin(candidate) for candidate in candidates}
    return {origin for origin in normalized if origin is not None}

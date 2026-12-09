"""Security response headers, ported from src/utils/securityHeaders.js.

Node behaviour mirrored exactly:

- nosniff, DENY framing, strict referrer policy, locked-down permissions and
  cross-domain policies, DNS prefetch off.
- HSTS is only sent when the request is HTTPS (directly or via the trusted
  proxy's x-forwarded-proto) — Render terminates TLS at its ingress.
- Source maps are 404'd in production so build artifacts never leak.
"""

from __future__ import annotations

import re

SOURCE_MAP_PATTERN = re.compile(r"\.map$", re.IGNORECASE)

BASE_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-Permitted-Cross-Domain-Policies": "none",
    "X-DNS-Prefetch-Control": "off",
}

HSTS_HEADER = ("Strict-Transport-Security", "max-age=31536000")


def is_production(*, node_env: str | None = None, render: str | None = None) -> bool:
    """Node: NODE_ENV === 'production' || RENDER true/1."""
    return node_env == "production" or render in {"true", "1"}


def request_is_secure(*, scheme: str | None, forwarded_proto: str | None) -> bool:
    """Node: req.secure or first x-forwarded-proto hop is https."""
    if (forwarded_proto or "").split(",")[0].strip().lower() == "https":
        return True
    # FastAPI's request.url.scheme is already the bare, lowercased scheme.
    return (scheme or "").strip().lower() == "https"


def response_headers_for(*, scheme: str | None, forwarded_proto: str | None) -> dict[str, str]:
    headers = dict(BASE_HEADERS)
    if request_is_secure(scheme=scheme, forwarded_proto=forwarded_proto):
        headers[HSTS_HEADER[0]] = HSTS_HEADER[1]
    return headers


def is_hidden_source_map(path: str, *, production: bool) -> bool:
    return production and bool(SOURCE_MAP_PATTERN.search(path or ""))

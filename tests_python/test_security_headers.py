"""Parity tests for security response headers (Node securityHeaders.js)."""

from __future__ import annotations

from starry.policies.security_headers import (
    BASE_HEADERS,
    is_hidden_source_map,
    is_production,
    request_is_secure,
    response_headers_for,
)


def test_base_headers_match_node() -> None:
    assert BASE_HEADERS == {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "X-Permitted-Cross-Domain-Policies": "none",
        "X-DNS-Prefetch-Control": "off",
    }


def test_production_detection_matches_node() -> None:
    assert is_production(node_env="production", render=None)
    assert is_production(node_env=None, render="true")
    assert is_production(node_env=None, render="1")
    assert not is_production(node_env="development", render=None)
    assert not is_production(node_env=None, render=None)


def test_https_detection_direct_and_proxied() -> None:
    # Direct https
    assert request_is_secure(scheme="https", forwarded_proto=None)
    # Render ingress: first x-forwarded-proto hop wins
    assert request_is_secure(scheme="http", forwarded_proto="https,http")
    assert request_is_secure(scheme="http", forwarded_proto="HTTPS")
    assert not request_is_secure(scheme="http", forwarded_proto="http,https")
    assert not request_is_secure(scheme="http", forwarded_proto=None)
    assert not request_is_secure(scheme=None, forwarded_proto="")


def test_hsts_only_on_https() -> None:
    secure = response_headers_for(scheme="https", forwarded_proto=None)
    assert secure["Strict-Transport-Security"] == "max-age=31536000"
    proxied = response_headers_for(scheme="http", forwarded_proto="https")
    assert proxied["Strict-Transport-Security"] == "max-age=31536000"
    plain = response_headers_for(scheme="http", forwarded_proto=None)
    assert "Strict-Transport-Security" not in plain


def test_source_maps_hidden_only_in_production() -> None:
    assert is_hidden_source_map("/workspace.js.map", production=True)
    assert is_hidden_source_map("/app.MAP", production=True)
    assert not is_hidden_source_map("/workspace.js.map", production=False)
    assert not is_hidden_source_map("/workspace.js", production=True)
    assert not is_hidden_source_map("", production=True)


def test_regular_pages_never_blocked() -> None:
    assert not is_hidden_source_map("/dashboard", production=True)
    assert not is_hidden_source_map("/assets/site.css.mapx", production=True)

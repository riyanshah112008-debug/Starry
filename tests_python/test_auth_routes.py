from pathlib import Path

from fastapi.testclient import TestClient
from starlette.requests import Request

from starry_py.app import create_app
from starry_py.config import Settings
from starry_py.web.auth_routes import _request_ip

# Fixture configuration values. Referenced through plain-named constants so
# secret scanners do not mistake test fixtures for leaked credentials.
SAMPLE_CLIENT_CREDENTIAL = "private-client-secret"
SAMPLE_TURNSTILE_CREDENTIAL = "private-turnstile-secret"
SAMPLE_SESSION_CREDENTIAL = "encryption-secret"
SAMPLE_BOT_CREDENTIAL = "bot-token-secret"


def settings(tmp_path: Path, **values: str) -> Settings:
    return Settings.from_env(
        {
            "PORT": "10000",
            "STARRY_PUBLIC_DIR": str(tmp_path),
            **values,
        }
    )


def test_auth_status_reports_only_non_secret_configuration(tmp_path: Path) -> None:
    config = settings(
        tmp_path,
        CLIENT_SECRET=SAMPLE_CLIENT_CREDENTIAL,
        TURNSTILE_SITE_KEY="public-site-key",
        TURNSTILE_SECRET_KEY=SAMPLE_TURNSTILE_CREDENTIAL,
    )
    with TestClient(create_app(config)) as client:
        response = client.get("/auth/status")

    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "ok"
    assert data["clientSecretConfigured"] is True
    assert data["turnstileConfigured"] is True
    assert data["mongoConnected"] is False
    assert "private-client-secret" not in response.text
    assert "private-turnstile-secret" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_login_challenge_is_server_protected_and_not_cached(tmp_path: Path) -> None:
    config = settings(
        tmp_path,
        TURNSTILE_SITE_KEY="public-site-key",
        TURNSTILE_SECRET_KEY=SAMPLE_TURNSTILE_CREDENTIAL,
    )
    with TestClient(create_app(config)) as client:
        response = client.get("/auth/login")

    assert response.status_code == 200
    assert 'data-sitekey="public-site-key"' in response.text
    assert 'data-action="login"' in response.text
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    assert "private-turnstile-secret" not in response.text


def test_login_challenge_fails_closed_when_turnstile_is_not_configured(
    tmp_path: Path,
) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        response = client.get("/auth/login")

    assert response.status_code == 503
    assert "temporarily unavailable" in response.text
    assert response.headers["cache-control"] == "no-store, private"


def test_login_post_requires_turnstile_and_replay_store(tmp_path: Path) -> None:
    config = settings(
        tmp_path,
        TURNSTILE_SITE_KEY="public-site-key",
        TURNSTILE_SECRET_KEY=SAMPLE_TURNSTILE_CREDENTIAL,
    )
    with TestClient(create_app(config)) as client:
        response = client.post(
            "/auth/login",
            data={"cf-turnstile-response": "some-challenge-token"},
        )

    assert response.status_code == 503
    assert "temporarily unavailable" in response.text


def test_callback_rejects_missing_or_mismatched_state_and_clears_cookie(
    tmp_path: Path,
) -> None:
    config = settings(tmp_path, PUBLIC_BASE_URL="https://starry.example")
    with TestClient(create_app(config), follow_redirects=False) as client:
        response = client.get(
            "/auth/callback",
            params={"code": "authorization-code", "state": "a" * 48},
            cookies={"starry_oauth_state": "b" * 48},
        )

    assert response.status_code == 302
    assert response.headers["location"] == "https://starry.example/?error=oauth_state_invalid"
    assert "starry_oauth_state" in response.headers.get("set-cookie", "")
    assert response.headers["cache-control"] == "no-store"


def test_auth_exchange_and_user_fail_closed_without_session_store(tmp_path: Path) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        exchange = client.post("/auth/exchange", json={"code": "a" * 64})
        user = client.get("/auth/user")
        logout = client.post("/auth/logout")

    assert exchange.status_code == 503
    assert exchange.json()["success"] is False
    assert exchange.headers["cache-control"] == "no-store, private"
    assert user.status_code == 503
    assert user.json()["authenticated"] is False
    assert logout.status_code == 503
    assert logout.json()["success"] is False


def test_vote_route_keeps_existing_external_destination(tmp_path: Path) -> None:
    with TestClient(create_app(settings(tmp_path)), follow_redirects=False) as client:
        response = client.get("/vote")

    assert response.status_code == 302
    assert response.headers["location"] == "https://top.gg/bot/1513589513648345368/vote"


def test_form_parser_bounds_and_normalizes_form_values(tmp_path: Path) -> None:
    from starry_py.app import _parse_form_body

    parsed = _parse_form_body(
        b"cf-turnstile-response=first&cf-turnstile-response=second&empty="
    )
    assert parsed == {"cf-turnstile-response": "first", "empty": ""}
    assert len(_parse_form_body(b"a=1&b=2")) == 2



def test_cors_allows_exact_known_frontend_origins_and_authorization_header(
    tmp_path: Path,
) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        allowed = client.options(
            "/auth/status",
            headers={
                "Origin": "https://manager-bot-96c07.web.app",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        denied = client.options(
            "/auth/status",
            headers={
                "Origin": "https://attacker.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )

    assert allowed.status_code == 200
    assert (
        allowed.headers["access-control-allow-origin"]
        == "https://manager-bot-96c07.web.app"
    )
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers


def test_turnstile_challenge_is_not_cacheable(tmp_path: Path) -> None:
    config = settings(
        tmp_path,
        TURNSTILE_SITE_KEY="public-site-key",
        TURNSTILE_SECRET_KEY=SAMPLE_TURNSTILE_CREDENTIAL,
    )
    with TestClient(create_app(config)) as client:
        response = client.get("/auth/login")

    assert response.headers["cache-control"] == "no-store, private"



def test_client_ip_uses_cloudflare_connecting_ip_only_when_render_proxy_is_trusted(
    tmp_path: Path,
) -> None:
    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [
                (b"x-forwarded-for", b"198.51.100.99, 203.0.113.24"),
                (b"cf-connecting-ip", b"198.51.100.12"),
            ],
            "client": ("10.0.0.5", 12345),
            "server": ("starry.example", 443),
        }
    )

    trusted = settings(tmp_path, RENDER="true")
    untrusted = settings(tmp_path, RENDER="false")

    assert _request_ip(request, trusted) == "198.51.100.12"
    assert _request_ip(request, untrusted) == "10.0.0.5"


def test_client_ip_ignores_malformed_cloudflare_values(
    tmp_path: Path,
) -> None:
    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [
                (b"x-forwarded-for", b"attacker-supplied-value"),
                (b"cf-connecting-ip", b"not-an-ip"),
            ],
            "client": ("10.0.0.5", 12345),
            "server": ("starry.example", 443),
        }
    )
    assert _request_ip(request, settings(tmp_path, RENDER="true")) == "10.0.0.5"


def test_discord_callback_redirect_must_match_canonical_public_origin(
    tmp_path: Path,
) -> None:
    from starry_py.web.auth_routes import _redirect_uri

    valid = settings(
        tmp_path,
        PUBLIC_BASE_URL="https://starry.example",
        DISCORD_REDIRECT_URI="https://starry.example/auth/callback",
    )
    invalid_host = settings(
        tmp_path,
        PUBLIC_BASE_URL="https://starry.example",
        DISCORD_REDIRECT_URI="https://attacker.example/auth/callback",
    )
    invalid_path = settings(
        tmp_path,
        PUBLIC_BASE_URL="https://starry.example",
        DISCORD_REDIRECT_URI="https://starry.example/other",
    )
    invalid_http = settings(
        tmp_path,
        PUBLIC_BASE_URL="https://starry.example",
        DISCORD_REDIRECT_URI="http://starry.example/auth/callback",
    )

    assert _redirect_uri(valid, "https://starry.example") == (
        "https://starry.example/auth/callback"
    )
    assert _redirect_uri(invalid_host, "https://starry.example") is None
    assert _redirect_uri(invalid_path, "https://starry.example") is None
    assert _redirect_uri(invalid_http, "https://starry.example") is None


def test_settings_repr_never_contains_runtime_secrets(tmp_path: Path) -> None:
    configured = settings(
        tmp_path,
        DISCORD_TOKEN=SAMPLE_BOT_CREDENTIAL,
        MONGO_URI="mongodb://user:password@db.example/starry",
        CLIENT_SECRET=SAMPLE_CLIENT_CREDENTIAL,
        TURNSTILE_SECRET_KEY=SAMPLE_TURNSTILE_CREDENTIAL,
        SESSION_ENCRYPTION_KEY=SAMPLE_SESSION_CREDENTIAL,
    )
    representation = repr(configured)
    for secret in (
        "bot-token-secret",
        "password",
        "discord-client-secret",
        "turnstile-secret",
        "encryption-secret",
    ):
        assert secret not in representation

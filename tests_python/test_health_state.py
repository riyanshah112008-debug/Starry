"""Parity tests for the readiness health state (Node healthState.js)."""

from __future__ import annotations

from starry.policies.health_state import BOOT_GRACE_MS, compute_health_state


def test_boot_grace_matches_node() -> None:
    assert BOOT_GRACE_MS == 5 * 60 * 1000  # 5 minutes


def test_gateway_ready_is_ok() -> None:
    state = compute_health_state(
        gateway_ready=True, booting=False, has_token=True, uptime_ms=999999
    )
    assert (state.http_status, state.status) == (200, "ok")


def test_booting_within_grace_is_ok() -> None:
    state = compute_health_state(
        gateway_ready=False, booting=True, has_token=True, uptime_ms=BOOT_GRACE_MS - 1
    )
    assert (state.http_status, state.status) == (200, "booting")


def test_no_token_waits_even_if_grace_expired() -> None:
    # Node checks `!hasToken` before the stuck-boot branch.
    state = compute_health_state(
        gateway_ready=False, booting=True, has_token=False, uptime_ms=10**9
    )
    assert (state.http_status, state.status) == (200, "waiting_for_token")


def test_stuck_boot_after_grace() -> None:
    state = compute_health_state(
        gateway_ready=False, booting=True, has_token=True, uptime_ms=BOOT_GRACE_MS + 1
    )
    assert (state.http_status, state.status) == (503, "stuck_boot")


def test_bootstrap_error_is_503() -> None:
    state = compute_health_state(
        gateway_ready=False,
        booting=False,
        has_token=True,
        last_error="token rejected",
        uptime_ms=1000,
    )
    assert (state.http_status, state.status) == (503, "error")


def test_stuck_start_when_ready_never_arrives() -> None:
    # Logged in (token, not booting) but READY never arrived after grace.
    state = compute_health_state(
        gateway_ready=False, booting=False, has_token=True, uptime_ms=BOOT_GRACE_MS + 1
    )
    assert (state.http_status, state.status) == (503, "stuck_start")


def test_starting_within_grace_is_ok() -> None:
    state = compute_health_state(
        gateway_ready=False, booting=False, has_token=True, uptime_ms=1000
    )
    assert (state.http_status, state.status) == (200, "starting")


def test_error_wins_over_grace_but_not_stuck_boot() -> None:
    # Node order: stuck_boot (booting+grace) is checked before lastError.
    state = compute_health_state(
        gateway_ready=False,
        booting=True,
        has_token=True,
        last_error="boom",
        uptime_ms=BOOT_GRACE_MS + 1,
    )
    assert (state.http_status, state.status) == (503, "stuck_boot")

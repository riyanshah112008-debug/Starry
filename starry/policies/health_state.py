"""Readiness-aware health state, ported from src/utils/healthState.js.

Node behaviour mirrored exactly:

- Render's health check must reflect bot readiness, not just process
  liveness: a container whose HTTP server is up but whose Discord gateway
  never reached READY used to report healthy forever, so Render never
  restarted it.
- Gateway READY -> 200 ok; still booting (short grace) -> 200 booting;
  booting far too long -> 503 stuck_boot; no token -> 200 waiting_for_token;
  token present but bootstrap failed -> 503 error; logged in but READY never
  arrived after the grace window -> 503 stuck_start.
"""

from __future__ import annotations

from dataclasses import dataclass

BOOT_GRACE_MS = 5 * 60 * 1000


@dataclass(frozen=True)
class HealthState:
    http_status: int
    status: str


def compute_health_state(
    *,
    gateway_ready: bool,
    booting: bool,
    has_token: bool,
    last_error: str | None = None,
    uptime_ms: float = 0,
) -> HealthState:
    grace_expired = (uptime_ms or 0) > BOOT_GRACE_MS

    if gateway_ready:
        return HealthState(200, "ok")
    if booting and not grace_expired:
        return HealthState(200, "booting")
    if not has_token:
        return HealthState(200, "waiting_for_token")
    if booting and grace_expired:
        return HealthState(503, "stuck_boot")
    if last_error:
        return HealthState(503, "error")
    if grace_expired:
        # Logged in but READY never arrived within the grace window.
        return HealthState(503, "stuck_start")
    return HealthState(200, "starting")

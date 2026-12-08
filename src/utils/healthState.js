'use strict';

// Pure health-state computation shared by the /health and /ping endpoints.
//
// Render's health check must reflect bot readiness, not just process liveness:
// a container whose Express server is up but whose Discord gateway never
// reached READY used to report healthy forever, so Render never restarted it.
//
// Rules:
// - Gateway READY                     -> 200 ok
// - Still booting (short grace)       -> 200 booting
// - Booting far too long (stuck)      -> 503 stuck_boot (Render restarts us)
// - No token configured (setup mode)  -> 200 waiting_for_token
// - Token present but bootstrap failed-> 503 error (Render restarts us)
// - Logged in, READY never arrived    -> 503 stuck_start after grace window
const BOOT_GRACE_MS = 5 * 60 * 1000;

function computeHealthState(options) {
    const opts = options || {};
    const gatewayReady = Boolean(opts.gatewayReady);
    const booting = Boolean(opts.booting);
    const hasToken = Boolean(opts.hasToken);
    const lastError = opts.lastError || null;
    const uptimeMs = Number(opts.uptimeMs) || 0;
    const graceExpired = uptimeMs > BOOT_GRACE_MS;

    if (gatewayReady) {
        return { httpStatus: 200, status: 'ok' };
    }
    if (booting && !graceExpired) {
        return { httpStatus: 200, status: 'booting' };
    }
    if (!hasToken) {
        return { httpStatus: 200, status: 'waiting_for_token' };
    }
    if (booting && graceExpired) {
        return { httpStatus: 503, status: 'stuck_boot' };
    }
    if (lastError) {
        return { httpStatus: 503, status: 'error' };
    }
    if (graceExpired) {
        // Logged in but READY never arrived within the grace window.
        return { httpStatus: 503, status: 'stuck_start' };
    }
    return { httpStatus: 200, status: 'starting' };
}

module.exports = { computeHealthState, BOOT_GRACE_MS };

'use strict';

const DEFAULT_DASHBOARD_ORIGINS = Object.freeze([
    'https://starry-il8g.onrender.com'
]);

function getDashboardOrigins(env = process.env) {
    return new Set([
        ...DEFAULT_DASHBOARD_ORIGINS,
        env.RENDER_EXTERNAL_URL,
        env.CUSTOM_DOMAIN
    ]
        .flatMap(value => String(value || '').split(','))
        .map(value => value.trim().replace(/\/+$/, ''))
        .filter(Boolean));
}

// Only ever redirect back to an allowlisted dashboard origin. Prevents
// host-header/open-redirect abuse when RENDER_EXTERNAL_URL is unset and the
// callback would otherwise trust the request's Host header verbatim.
function resolveSafeRedirectBase(candidate, env = process.env) {
    const origins = getDashboardOrigins(env);
    const clean = String(candidate || '').trim().replace(/\/+$/, '');
    if (clean && origins.has(clean)) return clean;
    const first = origins.values().next();
    return first.done ? '' : first.value;
}

module.exports = { DEFAULT_DASHBOARD_ORIGINS, getDashboardOrigins, resolveSafeRedirectBase };

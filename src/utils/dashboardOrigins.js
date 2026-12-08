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

module.exports = { DEFAULT_DASHBOARD_ORIGINS, getDashboardOrigins };

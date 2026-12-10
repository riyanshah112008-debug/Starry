'use strict';

// starrybot.is-a.dev is the free clean domain (registered via the is-a.dev
// community registry, CNAME -> Render, automatic Cloudflare TLS). It is
// trusted by default so the origin works the moment DNS goes live; the Render
// origin stays as fallback. See docs/FREE_DOMAIN_SETUP.md.
const DEFAULT_DASHBOARD_ORIGINS = Object.freeze([
    'https://starrybot.is-a.dev',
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

'use strict';

// starrybot.pages.dev is the free clean entry domain: Cloudflare Pages
// mirrors the Render app through a same-origin proxy (functions/[[path]].js).
// It is trusted by default so browser Origin checks pass the moment the Pages
// deployment goes live; the Render origin stays as fallback. See
// docs/FREE_DOMAIN_SETUP.md.
const DEFAULT_DASHBOARD_ORIGINS = Object.freeze([
    'https://starrybot.pages.dev',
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

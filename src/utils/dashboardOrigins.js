'use strict';

// The free clean entry domains are Cloudflare Pages subdomains: Cloudflare
// serves the static website and proxies the live-backend prefixes to Render
// through the same-origin Function (functions/[[path]].js). They are trusted
// by default so browser Origin checks pass the moment a Pages deployment goes
// live; the Render origin stays as fallback. See docs/FREE_DOMAIN_SETUP.md.
const DEFAULT_DASHBOARD_ORIGINS = Object.freeze([
    'https://starry-3n9.pages.dev',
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

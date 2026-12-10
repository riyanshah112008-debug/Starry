'use strict';

const assert = require('node:assert/strict');
const { DEFAULT_DASHBOARD_ORIGINS, getDashboardOrigins } = require('../src/utils/dashboardOrigins');

const defaults = getDashboardOrigins({});
assert.deepEqual(DEFAULT_DASHBOARD_ORIGINS, [
    'https://starry-3n9.pages.dev',
    'https://starrybot.pages.dev',
    'https://starry-il8g.onrender.com'
]);
assert(defaults.has('https://starry-3n9.pages.dev'), 'live free entry domain must be trusted by default');
assert(defaults.has('https://starrybot.pages.dev'), 'free clean domain must be trusted by default');
assert(defaults.has('https://starry-il8g.onrender.com'));
assert(!defaults.has('https://manager-bot-96c07.web.app'));
assert(!defaults.has('https://manager-bot-96c07.firebaseapp.com'));

const configured = getDashboardOrigins({
    RENDER_EXTERNAL_URL: 'https://starry-service.onrender.com/',
    CUSTOM_DOMAIN: 'https://control.starry.example/'
});
for (const origin of [
    'https://starry-il8g.onrender.com',
    'https://starry-service.onrender.com',
    'https://control.starry.example'
]) assert(configured.has(origin), 'Expected canonical origin: ' + origin);

// Old preview and Firebase variables must not silently widen the cookie origin policy.
const legacy = getDashboardOrigins({
    CORS_ORIGINS: 'https://untrusted-preview.example',
    FRONTEND_URL: 'https://temporary-preview.example',
    PUBLIC_URL: 'https://old-website.example'
});
assert(!legacy.has('https://untrusted-preview.example'));
assert(!legacy.has('https://temporary-preview.example'));
assert(!legacy.has('https://old-website.example'));

console.log('Dashboard origin policy tests passed.');

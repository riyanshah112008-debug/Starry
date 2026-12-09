'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// Codacy's non-literal-fs-filename rule requires bare string-literal fs
// arguments, so reads use repo-root-relative literals. The guard makes that
// independent of the test runner's working directory.
const REPO_ROOT = path.resolve(__dirname, '..');
if (path.resolve() !== REPO_ROOT) {
    process.chdir(REPO_ROOT);
}
const PUBLIC_DIR = path.join(REPO_ROOT, 'public');

test('theme switcher applies the persisted theme before first paint', () => {
    const theme = fs.readFileSync('public/theme.js', 'utf8');
    assert.ok(theme.includes('localStorage'), 'theme choice must persist in localStorage');
    assert.ok(theme.includes('starry-theme'), 'the storage key must be starry-theme');
    assert.ok(theme.includes('prefers-color-scheme'), 'first visit honours prefers-color-scheme');
    assert.ok(theme.includes('data-theme'), 'the theme is applied via data-theme on <html>');
    assert.ok(theme.includes('theme-color'), 'meta theme-color follows the active theme');
});

test('the landing page wires the theme toggle and live status', () => {
    const index = fs.readFileSync('public/index.html', 'utf8');
    assert.ok(index.includes('/theme.js'), 'landing must load theme.js');
    assert.ok(index.includes('data-theme-toggle'), 'landing exposes a theme toggle control');
    assert.ok(index.includes('starry-live-status'), 'landing shows the live status line');
    // The toggle must load before stylesheets so the theme applies pre-paint.
    const themeIndex = index.indexOf('/theme.js');
    const cssIndex = index.indexOf('rel="stylesheet"');
    assert.ok(themeIndex !== -1 && cssIndex !== -1 && themeIndex < cssIndex,
        'theme.js must load before the stylesheets');
});

test('design system defines both gradient identities from tokens', () => {
    const design = fs.readFileSync('public/starry-design.css', 'utf8');
    // Dark identity: deep blue base, light-blue accent gradient.
    assert.ok(design.includes('--bg: #060a18'), 'dark theme base is deep dark blue');
    assert.ok(design.includes('--accent-gradient: linear-gradient(135deg, #1c4fd8 0%, #4da3ff 55%, #7fd0ff 100%)'),
        'dark accent gradient is dark blue to light blue');
    // Light identity: white base, orange gradient.
    assert.ok(design.includes('html[data-theme="light"]'), 'light theme is scoped to data-theme=light');
    assert.ok(design.includes('--accent-gradient: linear-gradient(135deg, #ff9a3d 0%, #f07f1f 55%, #ffbe7a 100%)'),
        'light accent gradient is white-page orange');
    assert.ok(design.includes('--hero-gradient'), 'hero gradient is tokenized');
});

test('landing styles consume tokens instead of hardcoded hues', () => {
    const landing = fs.readFileSync('public/landing.css', 'utf8');
    const tokenLayer = landing.slice(landing.indexOf('Theme layer v2'));
    assert.ok(tokenLayer.includes('var(--accent-gradient)'), 'landing uses the shared accent gradient');
    assert.ok(tokenLayer.includes('var(--hero-gradient)'), 'landing uses the shared hero gradient');
    assert.ok(!/#8d98ff|#6674e8|#9b63e5/.test(tokenLayer), 'theme layer must not reintroduce old hardcoded hues');
});

test('landing live status writes textContent only', () => {
    const landing = fs.readFileSync('public/landing.js', 'utf8');
    const statusBlock = landing.slice(landing.indexOf('loadPublicStatus'));
    assert.ok(statusBlock.includes('textContent'), 'status updates use textContent');
    assert.doesNotMatch(statusBlock, /innerHTML|insertAdjacentHTML|document\.write/,
        'status must never use DOM injection sinks');
    assert.ok(statusBlock.includes('Status updates unavailable'),
        'fetch failures degrade to an honest unavailable state');
});

test('existing landing contracts survive the redesign', () => {
    const index = fs.readFileSync('public/index.html', 'utf8');
    for (const required of [
        'id="landing-login"', 'id="landing-profile"', 'id="landing-avatar"',
        'id="landing-username"', 'id="landing-logout"', 'id="landing-auth-message"',
        'class="menu-toggle"', 'id="primary-nav"', 'id="current-year"',
        'class="faq-question"', 'href="/auth/login"', 'starry-design.css', 'landing.js',
    ]) {
        assert.ok(index.includes(required), `landing keeps contract: ${required}`);
    }
    assert.doesNotMatch(index, /ambient-3d|starry-ambient/, 'no retired ambient references');
});

test('the API bridge is same-origin with an explicit canonical-origin override', () => {
    const bridge = fs.readFileSync('public/firebase-bridge.js', 'utf8');
    // Same-origin identity: on the site's own domain, API calls never touch
    // the Render origin.
    assert.match(bridge, /parsed\.origin !== location\.origin/, 'API calls are same-origin');
    // The legacy-host redirect target can be pinned to the clean domain.
    assert.match(bridge, /window\.STARRY_CANONICAL_ORIGIN/, 'canonical origin is overridable');
    assert.match(bridge, /\|\| "https:\/\/starry-il8g\.onrender\.com"/,
        'Render origin remains only the last-resort legacy redirect target');
    assert.doesNotMatch(bridge, /Authorization|localStorage\.setItem/, 'no credential storage');
});

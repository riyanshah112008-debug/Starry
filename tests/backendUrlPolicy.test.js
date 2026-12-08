'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');

const REPO_ROOT = path.resolve(__dirname, '..');
// Assembled from fragments so this policy file never contains the suspended
// host as one literal string and cannot match itself during the repo scan.
const OLD_RENDER_HOST = ['manager-bot-1-6167', '.onrender', '.com'].join('');
const NEW_RENDER_ORIGIN = 'https://starry-il8g.onrender.com';
const SERVER_JS = 'src/modules/dashboardServer.js';
const BRIDGE_JS = 'public/firebase-bridge.js';
const WORKSPACE_JS = 'public/workspace.js';

function grepRepo(args) {
    try {
        return execFileSync('git', ['grep', '-I', ...args], { cwd: REPO_ROOT, encoding: 'utf8' });
    } catch (error) {
        if (error.status === 1) return '';
        throw error;
    }
}

test('no suspended Render service URL remains in the repository', () => {
    const matches = grepRepo(['-F', OLD_RENDER_HOST]);
    assert.equal(matches, '', 'Stale Render URL found:\n' + matches);
});

test('the website bridge uses same-origin cookies and never stores session tokens', () => {
    const bridge = fs.readFileSync(BRIDGE_JS, 'utf8');
    assert.match(bridge, /credentials:\s*"same-origin"/);
    assert.match(bridge, /X-CSRF-Token/);
    assert.doesNotMatch(bridge, /Authorization/);
    assert.doesNotMatch(bridge, /localStorage\.(getItem|setItem)\(["']starry_dashboard_session/);
    assert.doesNotMatch(bridge, /sessionStorage\.(getItem|setItem)\(["']starry_dashboard_session/);
    assert.match(bridge, /__Host-starry_csrf/);
});

test('Spotify account linking requires auth and a one-time state instead of a caller-supplied user ID', () => {
    const dashboard = fs.readFileSync(SERVER_JS, 'utf8');
    const spotifyManager = fs.readFileSync('src/modules/spotifyManager.js', 'utf8');
    assert.match(dashboard, /app\.post\('\/api\/spotify\/login', actionLimiter, requireAuth/);
    assert.match(dashboard, /consumeSpotifyOAuthState\(state/);
    assert.doesNotMatch(dashboard, /req\.query\.userId/);
    assert.doesNotMatch(dashboard, /app\.get\('\/api\/spotify\/login'/);
    assert.match(spotifyManager, /state,/);
    assert.doesNotMatch(spotifyManager, /state:\s*userId/);
});

test('Control Center startup trusts the HttpOnly server session rather than LocalStorage', () => {
    const workspace = fs.readFileSync(WORKSPACE_JS, 'utf8');
    assert.match(workspace, /async function init\(\)\{shell\(\);try\{const u=await request\("\/auth\/user"\)/);
    assert.doesNotMatch(workspace, /storageGet\("starry_dashboard_session"\)/);
    assert.doesNotMatch(workspace, /Authorization/);
});

test('trusted dashboard origins include the new Render website origin', () => {
    const { DEFAULT_DASHBOARD_ORIGINS, getDashboardOrigins } = require('../src/utils/dashboardOrigins');
    assert.ok(DEFAULT_DASHBOARD_ORIGINS.includes(NEW_RENDER_ORIGIN));
    assert.ok(getDashboardOrigins({}).has(NEW_RENDER_ORIGIN));
});

test('OAuth login and callback build URLs from the same backend origin', () => {
    assert.ok(
        grepRepo(['-F', 'const redirectUri = process.env.DISCORD_REDIRECT_URI || `${publicBase}/auth/callback`;', '--', SERVER_JS]),
        'Login must derive the Discord redirect_uri from the same publicBase used by the callback.'
    );
    assert.equal(
        grepRepo(['-E', 'res\\.redirect\\([^)]*`', '--', SERVER_JS]),
        '',
        'Every res.redirect in dashboardServer.js must use a string literal target: relative same-origin redirects can never become open redirects.'
    );
    assert.ok(
        grepRepo(['-F', "res.redirect(303, '/dashboard.html')", '--', SERVER_JS]),
        'The OAuth callback must land the user on the same-origin dashboard.'
    );
    assert.equal(
        grepRepo(['-F', ".type('html').send(", '--', SERVER_JS]),
        '',
        'dashboardServer.js must not assemble HTML responses (XSS sink class): redirect to a same-origin /?error= target and let the website render the message.'
    );
    assert.equal(
        grepRepo(['-F', "|| 'https://manager-bot-96c07.web.app'", '--', SERVER_JS]),
        '',
        'The OAuth callback must not fall back to a hardcoded Firebase origin.'
    );
    assert.ok(
        grepRepo(['-F', 'redirectUriMismatch', '--', SERVER_JS]),
        '/auth/status must report a stale DISCORD_REDIRECT_URI host mismatch.'
    );
});

test('dashboard server never touches the filesystem from request input', () => {
    assert.equal(
        grepRepo(['-E', "require\\('(node:)?fs'\\)", '--', SERVER_JS]),
        '',
        'dashboardServer.js must not import fs.'
    );
    assert.equal(
        grepRepo(['-E', '\\bfs\\.[a-zA-Z]+\\(', '--', SERVER_JS]),
        '',
        'dashboardServer.js must not call fs APIs with dynamically built paths.'
    );
    assert.equal(
        grepRepo(['-E', '\\bpath\\.(join|resolve)\\([^)]*(req\\.|params\\.|query\\.|body\\.)', '--', SERVER_JS]),
        '',
        'dashboardServer.js must never build paths from request input.'
    );
});

test('path traversal payloads stay opaque data in the audit trail', async () => {
    const AuditEvent = require('../src/models/AuditEvent');
    const { getAuditTrail } = require('../src/utils/auditTrail');
    const captured = [];
    const originalFind = AuditEvent.find;
    AuditEvent.find = (query) => {
        captured.push(query);
        return {
            sort: () => ({
                limit: () => ({
                    lean: async () => []
                })
            })
        };
    };
    try {
        assert.deepEqual(await getAuditTrail('../../etc/passwd'), []);
        assert.deepEqual(await getAuditTrail('..%2F..'), []);
        assert.deepEqual(captured, [{ guildId: '../../etc/passwd' }, { guildId: '..%2F..' }]);
    } finally {
        AuditEvent.find = originalFind;
    }
});

test('dashboard renderers touched by this PR never assign raw HTML', () => {
    assert.equal(
        grepRepo(['-E', 'function (loadAudit|renderAuthError|renderPage)\\(.*innerHTML', '--', WORKSPACE_JS]),
        '',
        'Audit log, auth error and page renderers must not write innerHTML; use textContent or the inert DOMParser mount.'
    );
    assert.ok(
        grepRepo(['-F', 'host.replaceChildren(...Array.from(parsed.body.childNodes))', '--', WORKSPACE_JS]),
        'Markup must be mounted through the inert DOMParser helper.'
    );
});

test('feedback and status messages render through textContent, not HTML', () => {
    assert.equal(
        grepRepo(['-F', '.innerHTML=status(', '--', WORKSPACE_JS]),
        '',
        'Status/feedback messages must use writeStatus/prependStatus/appendStatus (textContent), never innerHTML.'
    );
    assert.equal(
        grepRepo(['-F', 'insertAdjacentHTML', '--', WORKSPACE_JS]),
        '',
        'Status/feedback messages must not be injected via insertAdjacentHTML.'
    );
});

test('dynamic URLs in the dashboard shell are scheme-validated', () => {
    assert.ok(
        grepRepo(['-F', 'httpsUrl, discordInviteUrl } = window.StarrySecurity', '--', WORKSPACE_JS]),
        'The dashboard shell must take URL validators from the shared security module.'
    );
    assert.ok(
        grepRepo(['-F', 'httpsUrl(t.artwork,', '--', WORKSPACE_JS]),
        'Remote artwork must pass the https validator before reaching src attributes.'
    );
    assert.ok(
        grepRepo(['-F', 'httpsUrl(user.avatar,', '--', WORKSPACE_JS]),
        'Discord avatars must pass the https validator before reaching src attributes.'
    );
    assert.ok(
        grepRepo(['-F', 'const invite=discordInviteUrl(server.inviteUrl);', '--', WORKSPACE_JS]),
        'Invite links must pass the strict Discord allowlist before reaching href attributes.'
    );
    assert.equal(
        grepRepo(['-E', "href=\"'\\\\\\+esc\\(invite\\)", '--', WORKSPACE_JS]),
        '',
        'Unvalidated invite URLs must never be interpolated into href attributes.'
    );
});


test('OAuth callback issues HttpOnly cookies without a JavaScript handoff', () => {
    assert.equal(grepRepo(['-F', 'req.query.session', '--', SERVER_JS]), '');
    assert.equal(grepRepo(['-F', 'dashboard.html#handoff=', '--', SERVER_JS]), '');
    assert.equal(grepRepo(['-F', "app.post('/auth/exchange'", '--', SERVER_JS]), '');
    assert.ok(grepRepo(['-F', 'setBrowserSessionCookies(req, res, sessionToken', '--', SERVER_JS]));
    assert.ok(grepRepo(['-F', 'getSessionTokenFromRequest(req)', '--', SERVER_JS]));
    const browserSession = fs.readFileSync('src/utils/browserSession.js', 'utf8');
    assert.match(browserSession, /HttpOnly/);
    assert.match(browserSession, /__Host-/);
    assert.match(browserSession, /isValidBrowserCsrfRequest/);
});


test('OAuth callback requires and consumes a Turnstile-issued grant before token exchange', () => {
    const dashboardServer = fs.readFileSync(SERVER_JS, 'utf8');
    const grantCheck = dashboardServer.indexOf('await consumeOAuthLoginGrant(returnedState');
    const tokenExchange = dashboardServer.indexOf("fetch('https://discord.com/api/oauth2/token'");
    assert.ok(grantCheck >= 0, 'OAuth callback must consume a server-side login grant.');
    assert.ok(tokenExchange > grantCheck, 'The login grant must be consumed before exchanging the Discord authorization code.');
    assert.ok(
        grepRepo(['-F', 'issueOAuthLoginGrant(state, { model: loginGrantModel })', '--', 'src/modules/turnstileLogin.js']),
        'Only the Turnstile-success route may issue the callback login grant.'
    );
});

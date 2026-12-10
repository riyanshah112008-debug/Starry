'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {
    getBrowserCookieNames, getBrowserSessionToken, getSessionTokenFromRequest,
    setBrowserSessionCookies, clearBrowserSessionCookies, isValidBrowserCsrfRequest,
    effectiveHost
} = require('../src/utils/browserSession');

const sessionToken = 'a'.repeat(64);
function responseRecorder() {
    const headers = [];
    return { headers, append(name, value) { assert.equal(name, 'Set-Cookie'); headers.push(value); } };
}

test('secure Render sessions use host-only HttpOnly cookies', () => {
    const req = { secure: true, headers: { host: 'starry.example', cookie: '' } };
    const res = responseRecorder();
    const csrf = setBrowserSessionCookies(req, res, sessionToken);
    assert.equal(res.headers.length, 2);
    assert.match(res.headers[0], /^__Host-starry_session=/);
    assert.match(res.headers[0], /HttpOnly/);
    assert.match(res.headers[0], /Secure/);
    assert.match(res.headers[0], /SameSite=Lax/);
    assert.match(res.headers[0], /Path=\//);
    assert.doesNotMatch(res.headers[0], /Domain=/i);
    assert.match(res.headers[1], /^__Host-starry_csrf=/);
    assert.doesNotMatch(res.headers[1], /HttpOnly/);
    assert.match(csrf, /^[a-f0-9]{64}$/);
});

test('local development sessions omit the Secure prefix only on HTTP', () => {
    const req = { secure: false, headers: { host: '127.0.0.1:3000' } };
    const res = responseRecorder();
    setBrowserSessionCookies(req, res, sessionToken);
    assert.match(res.headers[0], /^starry_session=/);
    assert.doesNotMatch(res.headers[0], /__Host-/);
    assert.doesNotMatch(res.headers[0], /Secure/);
});

test('browser session cookie is preferred and malformed tokens are rejected', () => {
    const req = { secure: true, headers: {
        authorization: 'Bearer ' + 'b'.repeat(64),
        cookie: '__Host-starry_session=' + sessionToken
    } };
    assert.equal(getBrowserCookieNames(req).session, '__Host-starry_session');
    assert.equal(getBrowserSessionToken(req), sessionToken);
    assert.equal(getSessionTokenFromRequest(req), sessionToken);
    req.headers.cookie = '__Host-starry_session=not-a-session-token';
    assert.equal(getBrowserSessionToken(req), '');
    assert.equal(getSessionTokenFromRequest(req), 'b'.repeat(64));
});

test('bearer authentication remains available to non-browser API clients', () => {
    assert.equal(getSessionTokenFromRequest({ headers: { authorization: 'Bearer ' + sessionToken } }), sessionToken);
});

test('browser CSRF check requires a matching double-submit token and same origin', () => {
    const csrf = 'c'.repeat(64);
    const req = { secure: true, headers: {
        host: 'starry.example', origin: 'https://starry.example', 'sec-fetch-site': 'same-origin',
        cookie: '__Host-starry_session=' + sessionToken + '; __Host-starry_csrf=' + csrf,
        'x-csrf-token': csrf
    } };
    assert.equal(isValidBrowserCsrfRequest(req), true);
    req.headers.origin = 'https://attacker.example';
    assert.equal(isValidBrowserCsrfRequest(req), false);
    req.headers.origin = 'https://starry.example';
    req.headers['sec-fetch-site'] = 'cross-site';
    assert.equal(isValidBrowserCsrfRequest(req), false);
    req.headers['sec-fetch-site'] = 'same-origin';
    req.headers['x-csrf-token'] = 'd'.repeat(64);
    assert.equal(isValidBrowserCsrfRequest(req), false);
});

test('effectiveHost prefers the first X-Forwarded-Host hop behind the Pages proxy', () => {
    assert.equal(effectiveHost({ headers: { host: 'starry-il8g.onrender.com', 'x-forwarded-host': 'starry-3n9.pages.dev' } }), 'starry-3n9.pages.dev');
    // Only the first hop counts: the rest is untrusted client input.
    assert.equal(effectiveHost({ headers: { host: 'starry-il8g.onrender.com', 'x-forwarded-host': 'starry-3n9.pages.dev, evil.example' } }), 'starry-3n9.pages.dev');
    // Without a forwarded header the raw Host header wins (direct Render traffic).
    assert.equal(effectiveHost({ headers: { host: 'starry-il8g.onrender.com' } }), 'starry-il8g.onrender.com');
    // An empty forwarded header falls back to the raw Host header.
    assert.equal(effectiveHost({ headers: { host: 'starry-il8g.onrender.com', 'x-forwarded-host': '  ' } }), 'starry-il8g.onrender.com');
    assert.equal(effectiveHost({ headers: {} }), '');
    assert.equal(effectiveHost(undefined), '');
});

test('same-origin check honors X-Forwarded-Host behind the Pages proxy', () => {
    const csrf = 'e'.repeat(64);
    // Browser talks to starrybot.pages.dev; the Pages proxy forwards the
    // request to Render, where the raw Host header is the Render origin but
    // X-Forwarded-Host carries the host the visitor actually uses.
    const req = { secure: true, headers: {
        host: 'starry-il8g.onrender.com',
        'x-forwarded-host': 'starrybot.pages.dev',
        origin: 'https://starrybot.pages.dev',
        'sec-fetch-site': 'same-origin',
        cookie: '__Host-starry_session=' + sessionToken + '; __Host-starry_csrf=' + csrf,
        'x-csrf-token': csrf
    } };
    assert.equal(isValidBrowserCsrfRequest(req), true);
    // A forwarded host that does not match the browser origin must fail.
    req.headers['x-forwarded-host'] = 'evil.example';
    assert.equal(isValidBrowserCsrfRequest(req), false);
    // Only the first forwarded hop counts.
    req.headers['x-forwarded-host'] = 'starrybot.pages.dev, evil.example';
    assert.equal(isValidBrowserCsrfRequest(req), true);
});

test('clearing a browser session expires both authentication and CSRF cookies', () => {
    const req = { secure: true, headers: { host: 'starry.example' } };
    const res = responseRecorder();
    clearBrowserSessionCookies(req, res);
    assert.equal(res.headers.length, 2);
    assert.match(res.headers[0], /^__Host-starry_session=/);
    assert.match(res.headers[0], /Max-Age=0/);
    assert.match(res.headers[0], /HttpOnly/);
    assert.match(res.headers[1], /^__Host-starry_csrf=/);
    assert.match(res.headers[1], /Max-Age=0/);
});

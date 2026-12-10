'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const { setupTurnstileLoginRoutes } = require('../src/modules/turnstileLogin');

async function withServer(app, callback) {
    const server = await new Promise((resolve, reject) => {
        const instance = app.listen(0, '127.0.0.1', () => resolve(instance));
        instance.once('error', reject);
    });
    try {
        const address = server.address();
        await callback('http://127.0.0.1:' + address.port);
    } finally {
        await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
    }
}

function setTurnstileEnvironment(siteKey, secretKey) {
    const previous = {
        siteKey: process.env.TURNSTILE_SITE_KEY,
        secretKey: process.env.TURNSTILE_SECRET_KEY
    };
    if (siteKey === undefined) delete process.env.TURNSTILE_SITE_KEY;
    else process.env.TURNSTILE_SITE_KEY = siteKey;
    if (secretKey === undefined) delete process.env.TURNSTILE_SECRET_KEY;
    else process.env.TURNSTILE_SECRET_KEY = secretKey;
    return () => {
        if (previous.siteKey === undefined) delete process.env.TURNSTILE_SITE_KEY;
        else process.env.TURNSTILE_SITE_KEY = previous.siteKey;
        if (previous.secretKey === undefined) delete process.env.TURNSTILE_SECRET_KEY;
        else process.env.TURNSTILE_SECRET_KEY = previous.secretKey;
    };
}

test('OAuth login route fails closed when Turnstile is not configured', async () => {
    const restore = setTurnstileEnvironment(undefined, undefined);
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {});
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login');
            const html = await response.text();
            assert.equal(response.status, 503);
            assert.match(html, /TURNSTILE_SITE_KEY/);
            assert.match(html, /TURNSTILE_SECRET_KEY/);
        });
    } finally {
        restore();
    }
});

test('OAuth login renders the public widget key but never the private secret', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {});
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login');
            const html = await response.text();
            assert.equal(response.status, 200);
            assert.match(html, /data-sitekey="public-widget-key"/);
            assert.match(html, /data-action="login"/);
            // Invisible-mode readiness: the button waits for the token callbacks.
            assert.match(html, /data-callback="starryTurnstileReady"/);
            assert.match(html, /data-expired-callback="starryTurnstileExpired"/);
            assert.match(html, /<script nonce="[A-Za-z0-9+/=]+">/);
            assert.match(html, /b\.disabled=true/);
            assert.doesNotMatch(html, /private-server-secret/);
            const csp = response.headers.get('content-security-policy');
            assert.match(csp, /challenges\.cloudflare\.com/);
            assert.match(csp, /form-action 'self' https:\/\/discord\.com/);
            // The inline script's nonce must be the exact one allowed by the CSP.
            const htmlNonce = html.match(/<script nonce="([A-Za-z0-9+/=]+)">/)[1];
            const cspNonce = csp.match(/script-src 'nonce-([A-Za-z0-9+/=]+)'/)[1];
            assert.equal(htmlNonce, cspNonce);
            assert.equal(response.headers.get('cache-control'), 'no-store, private');
        });
    } finally {
        restore();
    }
});

test('OAuth login rejects a missing Turnstile response before redirecting to Discord', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {});
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response='
            });
            const html = await response.text();
            assert.equal(response.status, 403);
            assert.match(html, /security check did not pass/i);
            assert.equal(response.headers.get('location'), null);
        });
    } finally {
        restore();
    }
});


test('OAuth login redirects to Discord only after successful server-side verification', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    const previousClientId = process.env.CLIENT_ID;
    const previousRedirectUri = process.env.DISCORD_REDIRECT_URI;
    process.env.CLIENT_ID = '123456789012345678';
    process.env.DISCORD_REDIRECT_URI = 'https://backend.example.com/auth/callback';
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            receiptModel: { create: async () => ({}) },
            loginGrantModel: { create: async record => {
                assert.match(record.stateHash, /^[a-f0-9]{64}$/);
                assert.ok(record.expiresAt instanceof Date);
            } },
            verifier: async input => {
                assert.equal(input.token, 'verified-response-token');
                assert.equal(input.secret, 'private-server-secret');
                assert.equal(input.hostname, '127.0.0.1');
                return { success: true };
            }
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=verified-response-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 303);
            const destination = new URL(response.headers.get('location'));
            assert.equal(destination.origin, 'https://discord.com');
            assert.equal(destination.pathname, '/oauth2/authorize');
            assert.equal(destination.searchParams.get('client_id'), '123456789012345678');
            assert.equal(destination.searchParams.get('redirect_uri'), 'https://backend.example.com/auth/callback');
            assert.equal(destination.searchParams.get('response_type'), 'code');
            assert.ok(destination.searchParams.get('state'));
            const cookie = response.headers.get('set-cookie') || '';
            assert.match(cookie, /starry_oauth_state=/);
            assert.match(cookie, /HttpOnly/);
            assert.match(cookie, /SameSite=Lax/);
            assert.match(response.headers.get('cache-control'), /no-store/);
        });
    } finally {
        if (previousClientId === undefined) delete process.env.CLIENT_ID;
        else process.env.CLIENT_ID = previousClientId;
        if (previousRedirectUri === undefined) delete process.env.DISCORD_REDIRECT_URI;
        else process.env.DISCORD_REDIRECT_URI = previousRedirectUri;
        restore();
    }
});


test('OAuth login rejects a duplicate token after Cloudflare verification', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    let verificationCalls = 0;
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            receiptModel: {
                create: async () => {
                    const error = new Error('duplicate key');
                    error.code = 11000;
                    throw error;
                }
            },
            verifier: async () => {
                verificationCalls += 1;
                return { success: true };
            }
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=previously-used-token'
            });
            assert.equal(response.status, 403);
            assert.match(await response.text(), /already been used/i);
            assert.equal(response.headers.get('location'), null);
            assert.equal(verificationCalls, 1);
        });
    } finally {
        restore();
    }
});



test('OAuth login does not consume a token receipt when Cloudflare rejects the challenge', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    let receiptWrites = 0;
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            receiptModel: { create: async () => { receiptWrites += 1; return {}; } },
            verifier: async () => ({ success: false, reason: 'challenge_rejected' })
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=rejected-response-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 403);
            assert.equal(response.headers.get('location'), null);
            assert.equal(receiptWrites, 0);
        });
    } finally {
        restore();
    }
});


test('OAuth login fails closed when a server-side login grant cannot be stored', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            receiptModel: { create: async () => ({}) },
            loginGrantModel: {
                create: async () => { throw new Error('grant database unavailable'); }
            },
            verifier: async () => ({ success: true })
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=verified-response-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 503);
            assert.match(await response.text(), /could not complete the security check/i);
            assert.equal(response.headers.get('location'), null);
        });
    } finally {
        restore();
    }
});


test('OAuth login catches an unexpected Cloudflare verifier exception without leaking tokens', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    const previousError = console.error;
    const logged = [];
    console.error = (...args) => logged.push(args);
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            verifier: async () => { throw new Error('simulated verifier outage'); }
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=do-not-log-this-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 503);
            assert.match(await response.text(), /could not complete the security check/i);
            assert.equal(response.headers.get('location'), null);
            assert.doesNotMatch(JSON.stringify(logged), /do-not-log-this-token|private-server-secret/);
            assert.match(JSON.stringify(logged), /cloudflare-siteverify/);
        });
    } finally {
        console.error = previousError;
        restore();
    }
});

test('OAuth login fails closed when replay-store readiness throws', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => { throw new Error('database readiness failed'); },
            verifier: async () => ({ success: true })
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=verified-response-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 503);
            assert.equal(response.headers.get('location'), null);
            assert.match(await response.text(), /could not complete the security check/i);
        });
    } finally {
        restore();
    }
});

test('OAuth login returns 503 when the replay-token store is unavailable', async () => {
    const restore = setTurnstileEnvironment('public-widget-key', 'private-server-secret');
    try {
        const app = express();
        app.use(express.urlencoded({ extended: false }));
        setupTurnstileLoginRoutes(app, {}, {
            isReplayStoreReady: () => true,
            receiptModel: { createIndexes: async () => { throw new Error('database write failed'); } },
            verifier: async () => ({ success: true })
        });
        await withServer(app, async baseUrl => {
            const response = await fetch(baseUrl + '/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                body: 'cf-turnstile-response=verified-response-token',
                redirect: 'manual'
            });
            assert.equal(response.status, 503);
            assert.equal(response.headers.get('location'), null);
            assert.match(await response.text(), /sign-in protection is temporarily unavailable/i);
        });
    } finally {
        restore();
    }
});

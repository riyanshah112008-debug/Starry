'use strict';

const crypto = require('node:crypto');
const mongoose = require('mongoose');
const TurnstileTokenReceipt = require('../models/TurnstileTokenReceipt');
const OAuthLoginGrant = require('../models/OAuthLoginGrant');
const rateLimit = require('express-rate-limit');
const { getPublicUrl } = require('../utils/tunnelManager');
const { escapeHtml } = require('../utils/htmlSecurity');
const { isTurnstileConfigured, claimTurnstileToken, verifyTurnstile } = require('../utils/turnstile');
const { issueOAuthLoginGrant } = require('../utils/oauthLoginGrant');

const DISCORD_CLIENT_ID_FALLBACK = '1513589513648345368';

function challengeHeaders(res, scriptNonce) {
    res.set({
        'Cache-Control': 'no-store, private',
        'Pragma': 'no-cache',
        'Referrer-Policy': 'no-referrer',
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Content-Security-Policy': [
            "default-src 'none'",
            "base-uri 'none'",
            "form-action 'self' https://discord.com",
            "style-src 'unsafe-inline'",
            // The nonce is the only inline-script allowance; it gates the sign-in
            // button on the invisible Turnstile token without weakening the CSP.
            `script-src 'nonce-${scriptNonce}' https://challenges.cloudflare.com`,
            "frame-src https://challenges.cloudflare.com",
            "connect-src https://challenges.cloudflare.com"
        ].join('; ')
    });
}

function renderChallenge(res, status = 200, message = '') {
    // Random per-response nonce: only this response's inline script may run.
    const scriptNonce = crypto.randomBytes(16).toString('base64');
    challengeHeaders(res, scriptNonce);
    const configured = isTurnstileConfigured();
    if (!configured) {
        return res.status(status === 200 ? 503 : status).type('html').send(
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
            '<title>Starry sign-in unavailable</title><body style="font:16px system-ui;max-width:560px;margin:12vh auto;padding:24px;color:#20242c">' +
            '<h1>Sign-in is temporarily unavailable</h1><p>Starry sign-in protection is not configured. The site owner must set TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY in the Render environment, then restart the service.</p>' +
            '</body></html>'
        );
    }

    const siteKey = escapeHtml(process.env.TURNSTILE_SITE_KEY.trim());
    const safeMessage = message ? '<p role="alert">' + escapeHtml(message) + '</p>' : '';
    return res.status(status).type('html').send(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
        '<meta name="referrer" content="no-referrer"><title>Verify to continue · Starry</title>' +
        '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>' +
        '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#101522;color:#f4f6fb;font:16px system-ui,sans-serif;padding:24px;box-sizing:border-box}.card{width:min(100%,440px);padding:32px;border:1px solid #343d50;border-radius:18px;background:#1a2232;box-shadow:0 24px 80px #0006}h1{margin:0 0 10px;font-size:26px}p{color:#b9c3d3;line-height:1.55}.cf-turnstile{margin:22px 0}.button{width:100%;border:0;border-radius:10px;padding:13px 18px;background:#7b72f5;color:white;font-weight:700;font-size:15px;cursor:pointer}.button:disabled{opacity:.6;cursor:wait}.brand{font-weight:800;letter-spacing:.08em;color:#a8a3ff;margin-bottom:22px;font-size:13px}</style>' +
        '</head><body><main class="card"><div class="brand">STARRY</div><h1>Verify to continue</h1><p>Complete the security check before continuing to Discord sign-in.</p>' +
        safeMessage +
        '<form method="post" action="/auth/login"><div class="cf-turnstile" data-sitekey="' + siteKey + '" data-action="login" data-theme="dark" data-callback="starryTurnstileReady" data-expired-callback="starryTurnstileExpired"></div>' +
        '<button class="button" type="submit">Continue with Discord</button></form><p><a href="/privacy.html" rel="noopener">Privacy notice</a></p></main>' +
        '<script nonce="' + scriptNonce + '">' +
        '(function(){var b=document.querySelector(".button");if(!b)return;' +
        'b.disabled=true;' +
        'window.starryTurnstileReady=function(){b.disabled=false;};' +
        'window.starryTurnstileExpired=function(){b.disabled=true;};' +
        // Fallback: if the widget never signals (blocked network), let the user
        // try anyway instead of a permanently dead button; the server still
        // rejects a missing token with a clear message.
        'setTimeout(function(){b.disabled=false;},10000);})();' +
        '</script></body></html>'
    );
}

async function createDiscordAuthorizeUrl(req, res, loginGrantModel) {
    const clientId = process.env.CLIENT_ID || process.env.APPLICATION_ID || req.app.locals.discordClient?.user?.id || DISCORD_CLIENT_ID_FALLBACK;
    const host = req.get('host');
    const proto = req.secure || req.headers['x-forwarded-proto'] === 'https' ? 'https' : 'http';
    const publicBase = (process.env.RENDER_EXTERNAL_URL || getPublicUrl() || proto + '://' + host).replace(/\/+$/, '');
    const redirectUri = process.env.DISCORD_REDIRECT_URI || publicBase + '/auth/callback';
    const state = crypto.randomBytes(24).toString('hex');
    const grant = await issueOAuthLoginGrant(state, { model: loginGrantModel });
    if (!grant.success) throw new Error('Could not issue a server-side OAuth login grant.');
    const secureCookie = proto === 'https' ? '; Secure' : '';

    res.set('Set-Cookie', 'starry_oauth_state=' + state + '; Max-Age=600; Path=/auth/callback; HttpOnly; SameSite=Lax' + secureCookie);
    res.set('Cache-Control', 'no-store');

    const authUrl = new URL('https://discord.com/oauth2/authorize');
    authUrl.searchParams.set('client_id', clientId);
    authUrl.searchParams.set('redirect_uri', redirectUri);
    authUrl.searchParams.set('response_type', 'code');
    // Request only the identity and server list needed by the control center.
    authUrl.searchParams.set('scope', 'identify guilds');
    authUrl.searchParams.set('state', state);
    return authUrl.toString();
}

function setupTurnstileLoginRoutes(app, client, {
    verifier = verifyTurnstile,
    receiptModel = TurnstileTokenReceipt,
    loginGrantModel = OAuthLoginGrant,
    isReplayStoreReady = () => mongoose.connection.readyState === 1
} = {}) {
    app.locals.discordClient = client;

    const loginLimiter = rateLimit({
        windowMs: 10 * 60 * 1000,
        limit: 15,
        standardHeaders: true,
        legacyHeaders: false,
        handler: (_req, res) => renderChallenge(res, 429, 'Too many sign-in attempts. Please wait before trying again.')
    });

    // This is the sole user-login entry point; the dashboard server retains
    // only the OAuth callback and has no alternate authorization redirect.
    app.get('/auth/login', loginLimiter, (req, res) => renderChallenge(res));

    app.post('/auth/login', loginLimiter, async (req, res) => {
        let stage = 'configuration';
        try {
            if (!isTurnstileConfigured()) return renderChallenge(res, 503);

            stage = 'request-validation';
            const token = typeof req.body?.['cf-turnstile-response'] === 'string'
                ? req.body['cf-turnstile-response']
                : '';
            if (!token.trim() || token.length > 2048) {
                return renderChallenge(res, 403, 'The security check did not pass or has expired. Please complete it again.');
            }
            if (!isReplayStoreReady()) {
                return renderChallenge(res, 503, 'Starry sign-in protection is temporarily unavailable. Please retry.');
            }

            stage = 'cloudflare-siteverify';
            const verification = await verifier({
                token,
                secret: process.env.TURNSTILE_SECRET_KEY,
                hostname: req.hostname,
                remoteIp: req.ip
            });
            if (!verification?.success) {
                return renderChallenge(
                    res,
                    verification?.reason === 'verification_unavailable' ? 503 : 403,
                    verification?.reason === 'verification_unavailable'
                        ? 'The security verification service is temporarily unavailable. Please retry.'
                        : 'The security check did not pass or has expired. Please complete it again.'
                );
            }

            stage = 'replay-protection';
            const claim = await claimTurnstileToken(token, { model: receiptModel });
            if (!claim?.success) {
                return renderChallenge(
                    res,
                    claim?.reason === 'duplicate_token' ? 403 : 503,
                    claim?.reason === 'duplicate_token'
                        ? 'This security check has already been used. Please complete a new check.'
                        : 'Starry sign-in protection is temporarily unavailable. Please retry.'
                );
            }

            stage = 'discord-oauth-grant';
            const authorizationUrl = await createDiscordAuthorizeUrl(req, res, loginGrantModel);
            return res.redirect(303, authorizationUrl);
        } catch (error) {
            // Never log the submitted Turnstile token, site secret, or OAuth state.
            console.error('[Auth] Turnstile login flow failed:', {
                stage,
                errorName: error?.name || 'Error',
                errorCode: typeof error?.code === 'string' ? error.code.slice(0, 40) : undefined
            });
            return renderChallenge(res, 503, 'Starry could not complete the security check. Please retry. If it continues, contact support.');
        }
    });
}

module.exports = { setupTurnstileLoginRoutes };

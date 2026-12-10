'use strict';

const crypto = require('node:crypto');

const TOKEN_PATTERN = /^[a-f0-9]{64}$/i;
const DEFAULT_SESSION_MAX_AGE_SECONDS = 30 * 24 * 60 * 60;

function usesSecureCookies(req) {
    const forwardedProto = String(req?.headers?.['x-forwarded-proto'] || '').split(',')[0].trim().toLowerCase();
    return req?.secure === true || forwardedProto === 'https' ||
        process.env.RENDER === 'true' || process.env.RENDER === '1';
}

function getBrowserCookieNames(req) {
    const prefix = usesSecureCookies(req) ? '__Host-' : '';
    return { session: prefix + 'starry_session', csrf: prefix + 'starry_csrf' };
}

function readCookie(req, name) {
    const header = typeof req?.headers?.cookie === 'string' ? req.headers.cookie : '';
    for (const part of header.split(';')) {
        const separator = part.indexOf('=');
        if (separator < 0 || part.slice(0, separator).trim() !== name) continue;
        try { return decodeURIComponent(part.slice(separator + 1).trim()); } catch (_) { return ''; }
    }
    return '';
}

function serializeCookie(name, value, {
    maxAgeSeconds = DEFAULT_SESSION_MAX_AGE_SECONDS,
    httpOnly = false,
    secure = false,
    sameSite = 'Lax',
    path = '/'
} = {}) {
    const safeName = /^[!#$%&'*+.^_\x60|~0-9A-Za-z-]+$/.test(name);
    const safeValue = String(value ?? '');
    if (!safeName || /[;\r\n]/.test(safeValue) || !['Lax', 'Strict', 'None'].includes(sameSite)) {
        throw new TypeError('Invalid cookie attributes.');
    }
    const attributes = [
        name + '=' + encodeURIComponent(safeValue),
        'Path=' + path,
        'Max-Age=' + Math.max(0, Math.floor(Number(maxAgeSeconds) || 0)),
        'SameSite=' + sameSite
    ];
    if (httpOnly) attributes.push('HttpOnly');
    if (secure) attributes.push('Secure');
    return attributes.join('; ');
}

function appendCookie(res, cookie) {
    if (typeof res.append === 'function') res.append('Set-Cookie', cookie);
    else res.setHeader('Set-Cookie', cookie);
}

function setBrowserSessionCookies(req, res, sessionToken, {
    maxAgeSeconds = DEFAULT_SESSION_MAX_AGE_SECONDS
} = {}) {
    if (typeof sessionToken !== 'string' || !TOKEN_PATTERN.test(sessionToken)) {
        throw new TypeError('A 64-character random session token is required.');
    }
    const secure = usesSecureCookies(req);
    const names = getBrowserCookieNames(req);
    const csrfToken = crypto.randomBytes(32).toString('hex');
    appendCookie(res, serializeCookie(names.session, sessionToken, {
        maxAgeSeconds, httpOnly: true, secure, sameSite: 'Lax', path: '/'
    }));
    appendCookie(res, serializeCookie(names.csrf, csrfToken, {
        maxAgeSeconds, httpOnly: false, secure, sameSite: 'Lax', path: '/'
    }));
    return csrfToken;
}

function clearBrowserSessionCookies(req, res) {
    const secure = usesSecureCookies(req);
    const names = getBrowserCookieNames(req);
    appendCookie(res, serializeCookie(names.session, '', {
        maxAgeSeconds: 0, httpOnly: true, secure, sameSite: 'Lax', path: '/'
    }));
    appendCookie(res, serializeCookie(names.csrf, '', {
        maxAgeSeconds: 0, httpOnly: false, secure, sameSite: 'Lax', path: '/'
    }));
}

function getBrowserSessionToken(req) {
    const value = readCookie(req, getBrowserCookieNames(req).session);
    return TOKEN_PATTERN.test(value) ? value : '';
}

function getSessionTokenFromRequest(req) {
    const browserToken = getBrowserSessionToken(req);
    if (browserToken) return browserToken;
    const authorization = typeof req?.headers?.authorization === 'string' ? req.headers.authorization : '';
    if (!authorization.startsWith('Bearer ')) return '';
    const bearer = authorization.slice(7).trim();
    return TOKEN_PATTERN.test(bearer) ? bearer : '';
}

function hasBrowserSessionCookie(req) {
    return Boolean(getBrowserSessionToken(req));
}

// The host the browser actually talks to. Behind the Cloudflare Pages entry
// domain the proxy forwards it in X-Forwarded-Host (first hop only); the raw
// Host header is the Render target. Browsers cannot set this header on
// cross-site requests in any way that helps an attacker: Sec-Fetch-Site (a
// forbidden, browser-controlled header) already rejects cross-site mutations,
// and the double-submit CSRF token remains unreadable to other origins.
function effectiveHost(req) {
    const forwardedHost = String(req?.headers?.['x-forwarded-host'] || '').split(',')[0].trim();
    if (forwardedHost) return forwardedHost;
    return typeof req?.headers?.host === 'string' ? req.headers.host : '';
}

function isSameOriginRequest(req) {
    const origin = typeof req?.headers?.origin === 'string' ? req.headers.origin : '';
    const fetchSite = String(req?.headers?.['sec-fetch-site'] || '').toLowerCase();
    if (fetchSite && fetchSite !== 'same-origin') return false;
    // Cookie-authenticated mutations must identify their origin. Browsers send
    // Origin for these unsafe requests; absence is treated as suspicious.
    if (!origin) return false;
    const protocol = usesSecureCookies(req) ? 'https' : 'http';
    const host = effectiveHost(req);
    if (!host) return false;
    try { return new URL(origin).origin === new URL(protocol + '://' + host).origin; } catch (_) { return false; }
}

function isValidBrowserCsrfRequest(req) {
    const names = getBrowserCookieNames(req);
    const cookieToken = readCookie(req, names.csrf);
    const headerToken = typeof req?.headers?.['x-csrf-token'] === 'string' ? req.headers['x-csrf-token'] : '';
    if (!TOKEN_PATTERN.test(cookieToken) || !TOKEN_PATTERN.test(headerToken) || !isSameOriginRequest(req)) return false;
    const expected = Buffer.from(cookieToken, 'hex');
    const supplied = Buffer.from(headerToken, 'hex');
    return expected.length === supplied.length && crypto.timingSafeEqual(expected, supplied);
}

module.exports = {
    DEFAULT_SESSION_MAX_AGE_SECONDS, usesSecureCookies, getBrowserCookieNames, readCookie, effectiveHost,
    serializeCookie, setBrowserSessionCookies, clearBrowserSessionCookies,
    getBrowserSessionToken, getSessionTokenFromRequest, hasBrowserSessionCookie,
    isSameOriginRequest, isValidBrowserCsrfRequest
};

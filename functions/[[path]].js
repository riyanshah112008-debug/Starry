'use strict';
/**
 * Cloudflare Pages advanced-mode Function: the pages.dev entry domain.
 *
 * Routing is explicit and split so BOTH halves of Starry are served correctly:
 *   - the static website (public/ landing, dashboard pages, css, js) is served
 *     straight from Pages assets — the landing page must never be swallowed by
 *     the backend's login redirect;
 *   - only live-backend prefixes (/auth, /api, /verify, /vote, /setup,
 *     /health, /ping) are proxied to the Render application, which owns the
 *     Discord OAuth, HttpOnly session cookies and dashboard APIs.
 *
 * Security invariants (pinned by tests/pagesProxy.test.js):
 *   - the backend target is HARDCODED (never derived from the request), so
 *     this cannot be abused as an open proxy;
 *   - the original browser host/proto are forwarded via X-Forwarded-Host /
 *     X-Forwarded-Proto so the backend's same-origin CSRF check, the OAuth
 *     redirect-host diagnostics and cookie flags see the origin the browser
 *     actually talks to;
 *   - hop-by-hop headers are stripped in both directions and proxied
 *     responses are never cached at the edge.
 */

const BACKEND_ORIGIN = 'https://starry-il8g.onrender.com';

// Only live-application prefixes may reach the backend. Everything else falls
// through to the Pages asset serving. Keep this list in sync with the backend
// paths the frontend fetches (see public/firebase-bridge.js backendPath()).
const PROXY_PREFIXES = [
    '/auth/',
    '/api/',
    '/verify/',
    '/vote',
    '/setup',
    '/health',
    '/ping'
];

function shouldProxy(pathname) {
    return PROXY_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(prefix));
}

const HOP_BY_HOP_HEADERS = new Set([
    'connection',
    'keep-alive',
    'proxy-authenticate',
    'proxy-authorization',
    'te',
    'trailer',
    'transfer-encoding',
    'upgrade'
]);

function buildUpstreamHeaders(request) {
    const headers = new Headers();
    for (const [name, value] of request.headers.entries()) {
        if (HOP_BY_HOP_HEADERS.has(name.toLowerCase()) || name.toLowerCase() === 'host') continue;
        headers.set(name, value);
    }
    headers.set('X-Forwarded-Host', request.headers.get('host') || new URL(request.url).hostname);
    headers.set('X-Forwarded-Proto', 'https');
    return headers;
}

export const onRequest = async ({ request, env }) => {
    const incoming = new URL(request.url);

    if (!shouldProxy(incoming.pathname)) {
        // Static website: served from the Pages asset store, never the backend.
        return env.ASSETS.fetch(request);
    }

    const target = BACKEND_ORIGIN + incoming.pathname + incoming.search;

    const upstream = new Request(target, {
        method: request.method,
        headers: buildUpstreamHeaders(request),
        body: ['GET', 'HEAD'].includes(request.method) ? undefined : request.body,
        redirect: 'manual'
    });

    const response = await fetch(upstream);

    const responseHeaders = new Headers();
    for (const [name, value] of response.headers.entries()) {
        if (HOP_BY_HOP_HEADERS.has(name.toLowerCase())) continue;
        responseHeaders.set(name, value);
    }
    // Pages/static caching must never cache authenticated app responses.
    responseHeaders.set('Cache-Control', 'no-store');

    return new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers: responseHeaders
    });
};

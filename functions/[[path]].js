'use strict';
/**
 * Cloudflare Pages advanced-mode proxy: the pages.dev entry domain -> Render.
 *
 * Cloudflare Pages can only serve static files, but Starry's dashboard is a
 * live application (Discord OAuth, HttpOnly session cookies, dashboard APIs)
 * running on Render. This function mirrors the whole Render app through the
 * pages.dev origin so visitors keep a clean URL while all logic, sessions and
 * secrets stay on Render:
 *   - every request path/query/method/header/body is forwarded unchanged;
 *   - the backend target is HARDCODED (never derived from the request), so
 *     this cannot be abused as an open proxy;
 *   - the original browser host/proto are forwarded via X-Forwarded-Host /
 *     X-Forwarded-Proto so the backend's same-origin CSRF check and cookie
 *     flags see the origin the browser actually talks to.
 */

const BACKEND_ORIGIN = 'https://starry-il8g.onrender.com';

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

export const onRequest = async ({ request }) => {
    const incoming = new URL(request.url);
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

'use strict';

// Render is Starry's only public application host. Do not spawn localtunnel
// or create a second public origin from production or local startup.
function normalizeUrl(value) {
    return typeof value === 'string' ? value.trim().replace(/\/+$/, '') : '';
}

function getRenderUrl() {
    const externalUrl = normalizeUrl(process.env.RENDER_EXTERNAL_URL);
    if (externalUrl) return externalUrl;

    const hostname = normalizeUrl(process.env.RENDER_EXTERNAL_HOSTNAME);
    return hostname ? `https://${hostname}` : null;
}

async function startTunnel() {
    const renderUrl = getRenderUrl();
    if (renderUrl) {
        global.PUBLIC_WEB_URL = renderUrl;
        process.env.PUBLIC_WEB_URL = renderUrl;
        console.log(`🌐 [Starry Public URL] Using canonical Render URL: ${renderUrl}`);
        return renderUrl;
    }

    const configuredUrl = normalizeUrl(process.env.CUSTOM_DOMAIN || process.env.PUBLIC_WEB_URL);
    if (configuredUrl) {
        global.PUBLIC_WEB_URL = configuredUrl;
        return configuredUrl;
    }

    console.warn('ℹ️ [Starry Public URL] No public host configured. Starry will not create a second local tunnel.');
    return null;
}

function getPublicUrl() {
    const candidates = [
        normalizeUrl(process.env.VERIFY_URL),
        normalizeUrl(process.env.PUBLIC_VERIFY_URL),
        normalizeUrl(process.env.CUSTOM_DOMAIN)
    ];
    for (const value of candidates) {
        if (value) return value;
    }

    const renderUrl = getRenderUrl();
    if (renderUrl) return renderUrl;

    const globalUrl = normalizeUrl(global.PUBLIC_WEB_URL);
    if (globalUrl && !/localhost|127\.0\.0\.1/i.test(globalUrl)) return globalUrl;

    const publicUrl = normalizeUrl(process.env.PUBLIC_WEB_URL);
    if (publicUrl && !/localhost|127\.0\.0\.1/i.test(publicUrl)) return publicUrl;

    return null;
}

module.exports = { startTunnel, getPublicUrl };

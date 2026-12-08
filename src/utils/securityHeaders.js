'use strict';

function isProduction(env = process.env) {
    return env.NODE_ENV === 'production' || env.RENDER === 'true' || env.RENDER === '1';
}

function securityHeaders(req, res, next) {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('X-Frame-Options', 'DENY');
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    res.setHeader('Permissions-Policy', 'camera=(), microphone=(), geolocation=()');
    res.setHeader('X-Permitted-Cross-Domain-Policies', 'none');
    res.setHeader('X-DNS-Prefetch-Control', 'off');

    const forwardedProto = String(req?.headers?.['x-forwarded-proto'] || '').split(',')[0].trim().toLowerCase();
    if (req?.secure === true || forwardedProto === 'https') {
        res.setHeader('Strict-Transport-Security', 'max-age=31536000');
    }

    const path = typeof req?.path === 'string'
        ? req.path
        : String(req?.url || '').split('?')[0];
    if (isProduction() && /\.map$/i.test(path)) {
        return res.status(404).end();
    }
    return next();
}

module.exports = { isProduction, securityHeaders };

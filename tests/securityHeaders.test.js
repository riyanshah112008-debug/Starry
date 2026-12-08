'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { securityHeaders, isProduction } = require('../src/utils/securityHeaders');

function responseRecorder() {
    const headers = {};
    return {
        headers,
        statusCode: null,
        ended: false,
        setHeader(name, value) { headers[name.toLowerCase()] = value; },
        status(code) { this.statusCode = code; return this; },
        end() { this.ended = true; }
    };
}

test('website responses receive baseline browser security headers', () => {
    const req = { secure: true, headers: { 'x-forwarded-proto': 'https' }, path: '/' };
    const res = responseRecorder();
    let nextCalls = 0;
    securityHeaders(req, res, () => { nextCalls += 1; });
    assert.equal(nextCalls, 1);
    assert.equal(res.headers['x-content-type-options'], 'nosniff');
    assert.equal(res.headers['x-frame-options'], 'DENY');
    assert.equal(res.headers['referrer-policy'], 'strict-origin-when-cross-origin');
    assert.equal(res.headers['permissions-policy'], 'camera=(), microphone=(), geolocation=()');
    assert.equal(res.headers['strict-transport-security'], 'max-age=31536000');
});

test('production source maps are denied before static file serving', () => {
    const original = process.env.NODE_ENV;
    process.env.NODE_ENV = 'production';
    try {
        const res = responseRecorder();
        let nextCalls = 0;
        securityHeaders({ path: '/assets/app.js.map', headers: {} }, res, () => { nextCalls += 1; });
        assert.equal(res.statusCode, 404);
        assert.equal(res.ended, true);
        assert.equal(nextCalls, 0);
    } finally {
        if (original === undefined) delete process.env.NODE_ENV;
        else process.env.NODE_ENV = original;
    }
});

test('ordinary production JavaScript assets remain available', () => {
    const original = process.env.NODE_ENV;
    process.env.NODE_ENV = 'production';
    try {
        const res = responseRecorder();
        let nextCalls = 0;
        securityHeaders({ path: '/assets/app.js', headers: {} }, res, () => { nextCalls += 1; });
        assert.equal(res.statusCode, null);
        assert.equal(nextCalls, 1);
    } finally {
        if (original === undefined) delete process.env.NODE_ENV;
        else process.env.NODE_ENV = original;
    }
});

test('production mode recognizes Render environment', () => {
    assert.equal(isProduction({ NODE_ENV: 'development', RENDER: 'true' }), true);
    assert.equal(isProduction({ NODE_ENV: 'production' }), true);
    assert.equal(isProduction({ NODE_ENV: 'development', RENDER: 'false' }), false);
});

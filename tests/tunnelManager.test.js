'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { startTunnel, getPublicUrl } = require('../src/utils/tunnelManager');

const managedKeys = ['RENDER', 'RENDER_EXTERNAL_URL', 'RENDER_EXTERNAL_HOSTNAME', 'PUBLIC_WEB_URL', 'VERIFY_URL', 'PUBLIC_VERIFY_URL', 'CUSTOM_DOMAIN'];
function captureEnvironment() {
    const values = Object.fromEntries(managedKeys.map(key => [key, process.env[key]]));
    const originalGlobal = global.PUBLIC_WEB_URL;
    return () => {
        for (const key of managedKeys) {
            if (values[key] === undefined) delete process.env[key];
            else process.env[key] = values[key];
        }
        if (originalGlobal === undefined) delete global.PUBLIC_WEB_URL;
        else global.PUBLIC_WEB_URL = originalGlobal;
    };
}

test('Render is the canonical public URL and prevents secondary tunnel creation', async () => {
    const restore = captureEnvironment();
    const oldLog = console.log;
    const messages = [];
    console.log = message => messages.push(message);
    try {
        process.env.RENDER = 'true';
        process.env.RENDER_EXTERNAL_URL = 'https://starry-il8g.onrender.com/';
        process.env.PUBLIC_WEB_URL = 'https://old-preview.example';
        const url = await startTunnel();
        assert.equal(url, 'https://starry-il8g.onrender.com');
        assert.equal(global.PUBLIC_WEB_URL, 'https://starry-il8g.onrender.com');
        assert.equal(getPublicUrl(), 'https://starry-il8g.onrender.com');
        assert.match(messages.join('\n'), /canonical Render URL/);
    } finally {
        console.log = oldLog;
        restore();
    }
});

test('Local development does not create a second public tunnel implicitly', async () => {
    const restore = captureEnvironment();
    const oldWarn = console.warn;
    const messages = [];
    console.warn = message => messages.push(message);
    try {
        for (const key of managedKeys) delete process.env[key];
        delete global.PUBLIC_WEB_URL;
        assert.equal(await startTunnel(), null);
        assert.equal(getPublicUrl(), null);
        assert.match(messages.join('\n'), /will not create a second local tunnel/);
    } finally {
        console.warn = oldWarn;
        restore();
    }
});

test('an explicitly configured custom domain remains usable without a tunnel', async () => {
    const restore = captureEnvironment();
    try {
        for (const key of managedKeys) delete process.env[key];
        delete global.PUBLIC_WEB_URL;
        process.env.CUSTOM_DOMAIN = 'https://control.example/';
        assert.equal(await startTunnel(), 'https://control.example');
        assert.equal(getPublicUrl(), 'https://control.example');
    } finally {
        restore();
    }
});

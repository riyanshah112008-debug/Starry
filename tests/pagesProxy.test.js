'use strict';

const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const path = require('node:path');

const REPO_ROOT = path.resolve(__dirname, '..');
const proxySource = execFileSync('cat', ['functions/[[path]].js'], { cwd: REPO_ROOT, encoding: 'utf8' });

// The Pages entry domain must mirror exactly one hardcoded backend: the
// canonical Render origin. Anything else would turn the proxy into an open
// relay.
assert.deepEqual(
    (proxySource.match(/https:\/\/[a-z0-9.-]+/g) || []).filter((origin, index, all) =>
        all.indexOf(origin) === index).sort(),
    ['https://starry-il8g.onrender.com'],
    'the Pages proxy must target only the canonical Render origin'
);

// The target must never be derived from user-controlled request data.
assert.ok(!/BACKEND_ORIGIN\s*=.*request/i.test(proxySource), 'backend target must be a constant');
assert.ok(proxySource.includes('incoming.pathname + incoming.search'), 'proxy must forward path and query');
assert.ok(!/incoming\.hostname|incoming\.origin|url\.host\s*\+/.test(proxySource), 'proxy must never build the target from the request host');

// The original browser host/proto must be forwarded so the backend's
// same-origin CSRF check sees the origin the visitor actually uses.
assert.ok(proxySource.includes("X-Forwarded-Host"), 'proxy must forward the original host');
assert.ok(proxySource.includes("X-Forwarded-Proto"), 'proxy must forward the original proto');

// Hop-by-hop headers must be stripped in both directions.
assert.ok(proxySource.includes('HOP_BY_HOP_HEADERS'), 'hop-by-hop headers must be stripped');
assert.ok(proxySource.includes("redirect: 'manual'"), 'redirects must be passed through, not followed');

// Authenticated responses must never be cacheable by the Pages edge.
assert.ok(proxySource.includes("'no-store'"), 'proxy must disable edge caching');

console.log('Pages proxy policy tests passed.');

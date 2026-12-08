'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { computeHealthState } = require('../src/utils/healthState');

test('health reports ok only when the gateway is ready', () => {
    const state = computeHealthState({ gatewayReady: true, hasToken: true });
    assert.equal(state.httpStatus, 200);
    assert.equal(state.status, 'ok');
});

test('health stays 200 during the boot grace window', () => {
    const state = computeHealthState({ booting: true, hasToken: true, uptimeMs: 30_000 });
    assert.equal(state.httpStatus, 200);
    assert.equal(state.status, 'booting');
});

test('health reports 503 when boot is stuck past the grace window', () => {
    const state = computeHealthState({ booting: true, hasToken: true, uptimeMs: 10 * 60 * 1000 });
    assert.equal(state.httpStatus, 503);
    assert.equal(state.status, 'stuck_boot');
});

test('health reports 503 when the bootstrap failed with a token present', () => {
    const state = computeHealthState({ hasToken: true, lastError: 'Discord REST API rejected token', uptimeMs: 1000 });
    assert.equal(state.httpStatus, 503);
    assert.equal(state.status, 'error');
});

test('health reports 503 when READY never arrives after login past grace', () => {
    const state = computeHealthState({ hasToken: true, uptimeMs: 10 * 60 * 1000 });
    assert.equal(state.httpStatus, 503);
    assert.equal(state.status, 'stuck_start');
});

test('health stays 200 in setup mode without a token', () => {
    const state = computeHealthState({ hasToken: false, uptimeMs: 10 * 60 * 1000 });
    assert.equal(state.httpStatus, 200);
    assert.equal(state.status, 'waiting_for_token');
});

test('package.json prestart no longer aborts container startup on sync failure', () => {
    const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'package.json'), 'utf8'));
    assert.match(
        pkg.scripts.prestart,
        /\|\|/,
        'prestart must tolerate a transient deploy failure instead of crashing the container.'
    );
    assert.ok(pkg.scripts.start.startsWith('node src/index.js'));
});

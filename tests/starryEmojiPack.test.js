'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { PACK_ICON_NAMES, loadCustomEmojiPngs } = require('../src/utils/starryEmojiPack');

test('Starry icon pack declares the full 40-name registry', () => {
    assert.equal(PACK_ICON_NAMES.length, 40);
    assert.equal(new Set(PACK_ICON_NAMES).size, 40);
    assert.ok(PACK_ICON_NAMES.includes('warn-user'));
    assert.ok(PACK_ICON_NAMES.includes('user-info'));
});

test('missing custom archive safely falls back to the existing icon set', () => {
    assert.equal(loadCustomEmojiPngs(null).size, 0);
});

test('ZIP parser rejects non-buffer input', () => {
    assert.throws(() => loadCustomEmojiPngs('starry_emojis_ultra.zip'), {
        name: 'TypeError',
        message: 'Starry emoji ZIP input must be a Buffer'
    });
});

test('ZIP parser rejects malformed archive buffers', () => {
    assert.throws(() => loadCustomEmojiPngs(Buffer.alloc(0)), /end-of-central-directory/);
});

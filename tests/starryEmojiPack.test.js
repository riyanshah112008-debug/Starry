'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { PACK_ICON_NAMES, loadCustomEmojiPngs } = require('../src/utils/starryEmojiPack');

const packPath = path.join(__dirname, '..', 'assets', 'icons', 'custom-png', 'starry_emojis_ultra.zip');
const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);

test('Starry icon pack declares the full 40-name registry', () => {
    assert.equal(PACK_ICON_NAMES.length, 40);
    assert.equal(new Set(PACK_ICON_NAMES).size, 40);
    assert.ok(PACK_ICON_NAMES.includes('warn-user'));
    assert.ok(PACK_ICON_NAMES.includes('user-info'));
});

test('missing custom archive safely falls back to the existing icon set', () => {
    const missingPath = path.join(__dirname, 'missing-starry-emojis.zip');
    assert.equal(loadCustomEmojiPngs(missingPath).size, 0);
});

test('custom archive contains and extracts all 40 transparent 128px PNGs', {
    skip: !fs.existsSync(packPath) ? 'Add starry_emojis_ultra.zip to assets/icons/custom-png to enable this integration test.' : false
}, () => {
    const icons = loadCustomEmojiPngs(packPath);
    assert.equal(icons.size, 40);
    for (const name of PACK_ICON_NAMES) {
        const png = icons.get(name);
        assert.ok(Buffer.isBuffer(png), `Missing image buffer for ${name}`);
        assert.ok(png.subarray(0, 8).equals(PNG_SIGNATURE), `Bad PNG signature for ${name}`);
        assert.equal(png.readUInt32BE(16), 128, `Wrong width for ${name}`);
        assert.equal(png.readUInt32BE(20), 128, `Wrong height for ${name}`);
        assert.equal(png[25], 6, `PNG has no RGBA alpha channel: ${name}`);
    }
});

'use strict';

const assert = require('node:assert/strict');
const {
    EMOJI_SPECS,
    ensureModerationEmojis,
    emojiToken,
    formatEmojiLabel
} = require('../src/utils/moderationEmojis');

(async () => {
    const fakeEmojiId = index => `1000000000000000${String(index).padStart(2, '0')}`;
    const entries = EMOJI_SPECS.map((spec, index) => {
        const id = fakeEmojiId(index);
        return [id, { id, name: spec.name }];
    });
    let createCalls = 0;
    let fetchCalls = 0;
    const guild = {
        id: 'guild-test',
        emojis: {
            cache: new Map(entries),
            async fetch() {
                fetchCalls += 1;
                return new Map(entries);
            },
            async create() {
                createCalls += 1;
                throw new Error('Starry must never upload emojis automatically');
            }
        }
    };

    const emojis = await ensureModerationEmojis(guild);
    assert.equal(fetchCalls, 1);
    assert.equal(createCalls, 0);
    assert.equal(emojis.user, '<:starry_user_info:100000000000000033>');
    assert.equal(emojis.moderator, '<:starry_security:100000000000000017>');
    assert.equal(emojis.reason, '<:starry_edit:100000000000000015>');
    assert.equal(emojiToken(emojis, 'ban'), '<:starry_ban:100000000000000000>');
    assert.equal(formatEmojiLabel(emojis, 'user', 'User'), '<:starry_user_info:100000000000000033> User');
    assert.equal(new Set(EMOJI_SPECS.filter(spec => spec.name.startsWith('starry_')).map(spec => spec.name)).size, 40);
    assert.equal(emojiToken(emojis, 'magic'), '<:starry_magic:100000000000000039>');
    assert.equal(emojiToken(emojis, 'preview'), '<:preview:100000000000000040>');

    const missing = await ensureModerationEmojis({
        id: 'guild-missing',
        emojis: { cache: new Map(), async fetch() { return new Map(); } }
    });
    assert.equal(emojiToken(missing, 'user'), '');
    assert.equal(formatEmojiLabel(missing, 'user', 'User'), 'User');
    assert.equal(createCalls, 0);

    console.log('Server-only moderation emoji tests passed.');
})().catch(error => {
    console.error(error);
    process.exit(1);
});

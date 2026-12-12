'use strict';

// Regression tests for the Starry audit-log embeds:
//   1. The bulk-delete handler must register the REAL discord.js event.
//      discord.js 14.27 renamed the enum: Events.MessageBulkDelete ===
//      'messageDeleteBulk' while the old Events.MessageDeleteBulk is
//      undefined, so client.on(Events.MessageDeleteBulk, ...) silently
//      registered nothing.
//   2. Embed field names and action titles must come from the Starry custom
//      emoji registry, falling back to the exact previous Unicode text while
//      no custom emoji ID is configured.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { Events } = require('discord.js');
const logsSource = fs.readFileSync(path.join(__dirname, '..', 'src', 'modules', 'logs.js'), 'utf-8');

test('bulk-delete uses the actual discord.js event enum', () => {
    assert.equal(Events.MessageBulkDelete, 'messageDeleteBulk', 'the real event name in discord.js 14.x');
    assert.equal(Events.MessageDeleteBulk, undefined, 'the old enum name does not exist');
});

test('logs.js registers Events.MessageBulkDelete and never the undefined legacy name', () => {
    assert.match(logsSource, /client\.on\(Events\.MessageBulkDelete,/);
    assert.doesNotMatch(logsSource, /Events\.MessageDeleteBulk/);
});

test('bulk-delete handler is registered under the gateway event name', () => {
    const registrations = [];
    const stubClient = {
        on: (event, handler) => registrations.push({ event, handler }),
        commands: new Map()
    };
    const registerLogs = require('../src/modules/logs.js');
    registerLogs(stubClient);

    const bulk = registrations.filter((r) => r.event === 'messageDeleteBulk');
    assert.equal(bulk.length, 1, 'exactly one bulk-delete listener');
    assert.equal(typeof bulk[0].handler, 'function');
    assert.ok(registrations.length > 1, 'other audit-log listeners still registered');
});

test('starry emoji registry falls back to the exact previous field names', () => {
    const { starryEmoji, embedFieldName, EMOJI_NAMES } = require('../src/utils/starryEmojis.js');

    for (const name of EMOJI_NAMES) {
        assert.match(starryEmoji(name), /^\p{Extended_Pictographic}/u, `${name} fallback is a Unicode emoji`);
    }
    assert.equal(embedFieldName('user', 'Target User'), '👤 Target User');
    assert.equal(embedFieldName('moderator', 'Moderator'), '🛡️ Moderator');
    assert.equal(embedFieldName('reason', 'Reason'), '📝 Reason');
    assert.equal(embedFieldName('duration', 'Duration'), '⏳ Duration');
    assert.equal(embedFieldName('case', 'Case ID'), '🏷️ Case ID');
});

test('configured custom emoji IDs render <:name:id> markup', () => {
    const { starryEmoji, STARRY_EMOJI_IDS, EMOJI_ID_PATTERN } = require('../src/utils/starryEmojis.js');

    assert.equal(starryEmoji('user'), '👤');
    STARRY_EMOJI_IDS.user = '123456789012345678';
    try {
        assert.equal(starryEmoji('user'), '<:user:123456789012345678>');
        assert.equal(starryEmoji('moderator'), '🛡️', 'unconfigured names still fall back');
    } finally {
        STARRY_EMOJI_IDS.user = '';
    }
    assert.equal(starryEmoji('user'), '👤');
    assert.doesNotThrow(() => EMOJI_ID_PATTERN.test('12345678901234567'));
    assert.equal(EMOJI_ID_PATTERN.test('too-short'), false, 'malformed IDs never reach Discord markup');
});

test('moderation embed builders keep identity values on one line with emoji field names', () => {
    const mod = require('../src/commands/moderation/mod.js');
    const target = { id: '123456789012345678', tag: 'spammer#0001', displayAvatarURL: () => null };
    const embed = mod.buildStarryLogEmbed({
        title: 'Member Banned',
        color: '#2ECC71',
        target,
        moderator: { id: '987654321098765432', tag: 'wiz_1st' },
        reason: 'spam',
        caseId: 42424,
        duration: '3 day(s)'
    }).toJSON();

    const userField = embed.fields.find((f) => f.name.endsWith('Target User'));
    const modField = embed.fields.find((f) => f.name.endsWith('Moderator'));
    const reasonField = embed.fields.find((f) => f.name.endsWith('Reason'));
    const durationField = embed.fields.find((f) => f.name.endsWith('Duration'));
    const caseField = embed.fields.find((f) => f.name.endsWith('Case ID'));

    assert.ok(userField, 'user field present');
    assert.ok(modField, 'moderator field present');
    assert.ok(reasonField, 'reason field present');
    assert.ok(durationField, 'duration field present');
    assert.ok(caseField, 'case id field present');
    assert.match(userField.value, /<@123456789012345678> \(`spammer#0001`\)\n\*\*User ID:\*\* `123456789012345678`/, 'tag and ID share the first line');
    assert.equal(userField.name, '👤 Target User', 'fallback emoji prefixes the label');
    assert.ok(embed.author, 'author present');
    assert.match(embed.author.icon_url || embed.author.iconURL || '', /^attachment:\/\/.+\.png$/, 'action icon attached as author icon');
    assert.ok(Array.isArray(embed.iconFiles) || embed.iconFiles === undefined);
});

test('successful ban embeds are never red', () => {
    const mod = require('../src/commands/moderation/mod.js');
    const passed = mod.buildWickOutcomeEmbed({
        action: 'ban',
        verdict: 'save',
        target: { id: '123456789012345678', tag: 'spammer#0001' },
        caseId: 1
    }).toJSON();
    assert.equal(passed.color, 0x2ECC71, 'passed ban outcome is green');

    const confirm = mod.buildWickConfirmEmbed({
        action: 'ban',
        target: { id: '123456789012345678', tag: 'spammer#0001' },
        caseId: 2
    }).toJSON();
    assert.equal(confirm.color, undefined, 'confirm embed carries no red accent');
});

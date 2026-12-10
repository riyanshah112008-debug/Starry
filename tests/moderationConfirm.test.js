'use strict';

// Parity tests for the Wick-style moderation confirmation flow in
// src/commands/moderation/mod.js: destructive punishments (ban / kick /
// timeout) must post a Save/Cancel confirmation panel gated to the
// commanding moderator before anything is applied.

const test = require('node:test');
const assert = require('node:assert/strict');

const mod = require('../src/commands/moderation/mod');
const { moderationEmoji } = require('../src/utils/moderationEmojis');

const TARGET = { id: '123456789012345678', tag: 'spammer#0001', username: 'spammer' };
const MODERATOR = { id: '987654321098765432', tag: 'wiz_1st', username: 'wiz_1st' };

test('wick actions carry per-action branding', () => {
    assert.deepEqual(Object.keys(mod.WICK_ACTIONS).sort(), ['ban', 'kick', 'timeout']);
    for (const spec of Object.values(mod.WICK_ACTIONS)) {
        assert.ok(spec.emoji, 'emoji required');
        assert.ok(spec.label, 'label required');
        assert.ok(spec.pastTitle, 'past title required');
        assert.equal(spec.color, undefined, 'confirmation actions must not define an embed accent color');
    }
});

test('confirmation embed mirrors the Wick layout', () => {
    const embed = mod.buildWickConfirmEmbed({
        action: 'ban',
        target: TARGET,
        moderator: MODERATOR,
        reason: 'NSFW user',
        caseId: 54321
    }).toJSON();

    assert.equal(embed.author.name, `${moderationEmoji('ban')} Member Ban Confirmation`);
    assert.equal(embed.color, undefined, 'pending confirmation must not show an embed accent strip');
    const names = embed.fields.map(f => f.name);
    assert.ok(names.includes(`${moderationEmoji('user')} User`));
    assert.ok(names.includes(`${moderationEmoji('shield')} Moderator`));
    assert.ok(names.includes(`${moderationEmoji('reason')} Reason`));
    const userField = embed.fields.find(f => f.name === `${moderationEmoji('user')} User`);
    assert.ok(userField.value.includes('<@123456789012345678>'));
    assert.ok(userField.value.includes('**ID:** `123456789012345678`'));
    assert.ok(!userField.value.includes('\n'), 'username and ID must stay on one line');
    const moderatorField = embed.fields.find(f => f.name === `${moderationEmoji('shield')} Moderator`);
    assert.ok(moderatorField.value.includes('wiz_1st'));
    assert.ok(moderatorField.value.includes('**ID:** `987654321098765432`'));
    assert.ok(!moderatorField.value.includes('\n'), 'moderator and ID must stay on one line');
    const reasonField = embed.fields.find(f => f.name === `${moderationEmoji('reason')} Reason`);
    assert.equal(reasonField.value, '>>> NSFW user');
    assert.equal(embed.footer.text, 'Starry Moderation Engine • Case #54321');
});

test('completed ban log uses Starry indigo and compact actor details', () => {
    const embed = mod.buildStarryLogEmbed({
        title: 'Member Banned',
        emoji: moderationEmoji('ban'),
        color: '#5865F2',
        target: TARGET,
        moderator: MODERATOR,
        reason: 'NSFW user',
        caseId: 54321
    }).toJSON();

    assert.equal(embed.color, 0x5865F2, 'a completed ban must not use the red danger accent');
    const targetField = embed.fields.find(f => f.name === `${moderationEmoji('user')} Target User`);
    const moderatorField = embed.fields.find(f => f.name === `${moderationEmoji('shield')} Moderator`);
    assert.ok(targetField.value.includes('spammer#0001'));
    assert.ok(targetField.value.includes('**ID:** `123456789012345678`'));
    assert.ok(!targetField.value.includes('\n'));
    assert.ok(moderatorField.value.includes('wiz_1st'));
    assert.ok(moderatorField.value.includes('**ID:** `987654321098765432`'));
    assert.ok(!moderatorField.value.includes('\n'));
});

test('confirmation embed shows duration only when provided', () => {
    const without = mod.buildWickConfirmEmbed({ action: 'ban', target: TARGET, caseId: 1 }).toJSON();
    assert.ok(!without.fields.some(f => f.name === `${moderationEmoji('timeout')} Duration`));
    const withDuration = mod.buildWickConfirmEmbed({
        action: 'timeout',
        target: TARGET,
        duration: mod.formatWickDuration(120),
        caseId: 2
    }).toJSON();
    const durationField = withDuration.fields.find(f => f.name === `${moderationEmoji('timeout')} Duration`);
    assert.equal(durationField.value, '`2 hour(s)`');
});

test('confirm components are Save (green) and Cancel (red) with parseable ids', () => {
    const row = mod.buildWickConfirmComponents(54321, 'ban').toJSON();
    assert.equal(row.type, 1);
    const [save, cancel] = row.components;
    assert.equal(save.label, 'Save');
    assert.equal(save.style, 3); // ButtonStyle.Success
    assert.equal(save.custom_id, 'wick_ban_save_54321');
    assert.equal(cancel.label, 'Cancel');
    assert.equal(cancel.style, 4); // ButtonStyle.Danger
    assert.equal(cancel.custom_id, 'wick_ban_cancel_54321');
});

test('custom ids round-trip through parseWickCustomId', () => {
    assert.deepEqual(mod.parseWickCustomId('wick_timeout_save_12345'), {
        action: 'timeout',
        verdict: 'save',
        caseId: 12345
    });
    assert.deepEqual(mod.parseWickCustomId('wick_kick_cancel_999'), {
        action: 'kick',
        verdict: 'cancel',
        caseId: 999
    });
});

test('foreign custom ids are rejected', () => {
    assert.equal(mod.parseWickCustomId('mp_ban_123'), null);
    assert.equal(mod.parseWickCustomId('wick_ban_execute_5'), null);
    assert.equal(mod.parseWickCustomId('wick_ban_save_notanumber'), null);
    assert.equal(mod.parseWickCustomId(''), null);
    assert.equal(mod.parseWickCustomId(undefined), null);
});

test('only the commanding moderator may press the buttons', () => {
    const parsed = mod.parseWickCustomId('wick_ban_save_1');
    assert.ok(mod.wickInteractionAllowed(parsed, '987654321098765432', '987654321098765432'));
    assert.ok(!mod.wickInteractionAllowed(parsed, '111111111111111111', '987654321098765432'));
    assert.ok(!mod.wickInteractionAllowed(null, '1', '1'));
    assert.ok(!mod.wickInteractionAllowed(parsed, undefined, '1'));
});

test('outcome embeds: save is green past-tense, cancel red, expired grey', () => {
    const saved = mod.buildWickOutcomeEmbed({ action: 'ban', verdict: 'save', target: TARGET, caseId: 54321 }).toJSON();
    assert.equal(saved.author.name, `${moderationEmoji('ban')} Member Banned`);
    const savedUser = saved.fields.find(f => f.name === `${moderationEmoji('user')} User`);
    assert.ok(savedUser);
    assert.ok(savedUser.value.includes('**ID:** `123456789012345678`'));
    assert.ok(!savedUser.value.includes('\n'));

    const cancelled = mod.buildWickOutcomeEmbed({ action: 'kick', verdict: 'cancel', caseId: 7 }).toJSON();
    assert.equal(cancelled.author.name, `${moderationEmoji('denied')} Member Kick Cancelled`);

    const expired = mod.buildWickOutcomeEmbed({ action: 'timeout', verdict: 'expired', caseId: 7 }).toJSON();
    assert.ok(expired.author.name.includes('Expired'));
    assert.ok(!expired.fields || expired.fields.length === 0, 'expired panels carry no fields');
});

test('unknown actions and verdicts throw instead of silently misbehaving', () => {
    assert.throws(() => mod.buildWickConfirmEmbed({ action: 'nuke', caseId: 1 }), /Unknown moderation action/);
    assert.throws(() => mod.buildWickConfirmComponents(1, 'warn'), /Unknown moderation action/);
    assert.throws(() => mod.buildWickOutcomeEmbed({ action: 'ban', verdict: 'maybe' }), /Unknown confirmation verdict/);
});

test('Starry custom emoji IDs are validated and have safe fallbacks', () => {
    assert.equal(moderationEmoji('shield'), '🛡️');
    assert.equal(moderationEmoji('ban', { STARRY_EMOJI_BAN_ID: '123456789012345678' }), '<:starry_gavel:123456789012345678>');
    assert.equal(moderationEmoji('ban', { STARRY_EMOJI_BAN_ID: 'not-an-id' }), '🔨');
    assert.throws(() => moderationEmoji('unknown'), /Unknown Starry moderation emoji/);
});

test('durations format as wick-style human strings', () => {
    assert.equal(mod.formatWickDuration(30), '30 minute(s)');
    assert.equal(mod.formatWickDuration(120), '2 hour(s)');
    assert.equal(mod.formatWickDuration(4320), '3 day(s)');
});

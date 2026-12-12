'use strict';

// Parity tests for the Wick-style moderation confirmation flow in
// src/commands/moderation/mod.js: destructive punishments (ban / kick /
// timeout) must post a Save/Cancel confirmation panel gated to the
// commanding moderator before anything is applied.

const test = require('node:test');
const assert = require('node:assert/strict');

const mod = require('../src/commands/moderation/mod');

const TARGET = { id: '123456789012345678', tag: 'spammer#0001', username: 'spammer' };
const MODERATOR = { id: '987654321098765432', tag: 'wiz_1st', username: 'wiz_1st' };

test('wick actions carry per-action branding', () => {
    assert.deepEqual(Object.keys(mod.WICK_ACTIONS).sort(), ['ban', 'kick', 'timeout']);
    for (const spec of Object.values(mod.WICK_ACTIONS)) {
        assert.ok(spec.icon, 'custom icon required');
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

    assert.equal(embed.author.name, 'Member Ban Confirmation');
    assert.equal(embed.color, Number.parseInt('F28C28', 16), 'pending confirmation uses the Starry orange accent');
    assert.equal(embed.thumbnail, undefined, 'confirmation should not display a large action image');
    const names = embed.fields.map(f => f.name);
    assert.ok(names.includes('User'));
    assert.ok(names.includes('Moderator'));
    assert.ok(names.includes('Reason'));
    const userField = embed.fields.find(f => f.name === 'User');
    assert.ok(userField.value.includes('<@123456789012345678>'));
    assert.ok(userField.value.includes('• **ID:** `123456789012345678`'));
    const reasonField = embed.fields.find(f => f.name === 'Reason');
    assert.equal(reasonField.value, '>>> NSFW user');
    assert.equal(embed.footer.text, 'Starry Moderation Engine • Case #54321');
});

test('moderation headers never expose custom emoji IDs and target IDs sit beside usernames', () => {
    const emojis = { ban: '<:starry_ban:123456789012345678>', user: '<:starry_user_info:123456789012345679>' };
    const confirm = mod.buildWickConfirmEmbed({ action: 'ban', target: TARGET, caseId: 1, emojis }).toJSON();
    assert.equal(confirm.author.name, 'Member Ban Confirmation');
    assert.ok(!confirm.author.name.includes('<:'));
    const userField = confirm.fields.find(field => field.name.includes('User'));
    assert.ok(userField.value.includes('**ID:** `123456789012345678`'));
    const outcome = mod.buildWickOutcomeEmbed({ action: 'ban', verdict: 'save', target: TARGET, caseId: 1, emojis }).toJSON();
    assert.equal(outcome.author.name, 'Member Banned');
    assert.ok(outcome.fields.find(field => field.name.includes('User')).value.includes('**ID:** `123456789012345678`'));
  });

test('confirmation embed shows duration only when provided', () => {
    const without = mod.buildWickConfirmEmbed({ action: 'ban', target: TARGET, caseId: 1 }).toJSON();
    assert.ok(!without.fields.some(f => f.name === 'Duration'));
    const withDuration = mod.buildWickConfirmEmbed({
        action: 'timeout',
        target: TARGET,
        duration: mod.formatWickDuration(120),
        caseId: 2
    }).toJSON();
    const durationField = withDuration.fields.find(f => f.name === 'Duration');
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
    assert.equal(saved.author.name, 'Member Banned');
    assert.ok(!saved.fields.some(f => /[👤🛡️📝⏱️]/u.test(f.name)));
    assert.ok(saved.fields.some(f => f.name === 'User'));
    assert.equal(saved.thumbnail, undefined);

    const cancelled = mod.buildWickOutcomeEmbed({ action: 'kick', verdict: 'cancel', caseId: 7 }).toJSON();
    assert.equal(cancelled.author.name, 'Member Kick Cancelled');

    const expired = mod.buildWickOutcomeEmbed({ action: 'timeout', verdict: 'expired', caseId: 7 }).toJSON();
    assert.ok(expired.author.name.includes('Expired'));
    assert.deepEqual(expired.fields.map(field => field.name), ['Case ID'], 'expired panels only retain their case reference');
});

test('unknown actions and verdicts throw instead of silently misbehaving', () => {
    assert.throws(() => mod.buildWickConfirmEmbed({ action: 'nuke', caseId: 1 }), /Unknown moderation action/);
    assert.throws(() => mod.buildWickConfirmComponents(1, 'warn'), /Unknown moderation action/);
    assert.throws(() => mod.buildWickOutcomeEmbed({ action: 'ban', verdict: 'maybe' }), /Unknown confirmation verdict/);
});

test('durations format as wick-style human strings', () => {
    assert.equal(mod.formatWickDuration(30), '30 minute(s)');
    assert.equal(mod.formatWickDuration(120), '2 hour(s)');
    assert.equal(mod.formatWickDuration(4320), '3 day(s)');
});

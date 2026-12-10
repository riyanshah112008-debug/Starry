'use strict';

// Tests for the Moderation Control Panel buttons (mp_*): previously created
// by /mod panel but never handled anywhere. The handlers now reuse the
// Wick-style confirmation builders with the same permission and hierarchy
// rules as the /mod command.

const test = require('node:test');
const assert = require('node:assert/strict');

const panel = require('../src/modules/modPanelActions');
const { moderationEmoji } = require('../src/utils/moderationEmojis');
const mod = require('../src/commands/moderation/mod');

test('panel button ids parse for every supported action', () => {
    assert.deepEqual(panel.parsePanelButtonId('mp_warn_123456789012345678'), {
        action: 'warn',
        targetId: '123456789012345678'
    });
    assert.deepEqual(panel.parsePanelButtonId('mp_timeout_111111111111111111'), {
        action: 'timeout',
        targetId: '111111111111111111'
    });
    assert.deepEqual(panel.parsePanelButtonId('mp_kick_222222222222222222'), {
        action: 'kick',
        targetId: '222222222222222222'
    });
    assert.deepEqual(panel.parsePanelButtonId('mp_ban_333333333333333333'), {
        action: 'ban',
        targetId: '333333333333333333'
    });
});

test('foreign or malformed button ids are rejected', () => {
    assert.equal(panel.parsePanelButtonId('wick_ban_save_54321'), null);
    assert.equal(panel.parsePanelButtonId('mp_nuke_123456789012345678'), null);
    assert.equal(panel.parsePanelButtonId('mp_ban_notanumber'), null);
    assert.equal(panel.parsePanelButtonId('mp_ban_'), null);
    assert.equal(panel.parsePanelButtonId(''), null);
    assert.equal(panel.parsePanelButtonId(undefined), null);
});

test('only warn executes immediately; destructive actions confirm first', () => {
    assert.equal(panel.PANEL_ACTIONS.warn.confirm, false);
    assert.equal(panel.PANEL_ACTIONS.timeout.confirm, true);
    assert.equal(panel.PANEL_ACTIONS.kick.confirm, true);
    assert.equal(panel.PANEL_ACTIONS.ban.confirm, true);
});

test('panel permissions match the /mod subcommand requirements', () => {
    assert.equal(panel.PANEL_ACTIONS.warn.permission, 'ModerateMembers');
    assert.equal(panel.PANEL_ACTIONS.timeout.permission, 'ModerateMembers');
    assert.equal(panel.PANEL_ACTIONS.kick.permission, 'KickMembers');
    assert.equal(panel.PANEL_ACTIONS.ban.permission, 'BanMembers');
});

test('panel confirmations reuse the Wick button grammar and gate to the presser', () => {
    const caseId = 54321;
    const row = mod.buildWickConfirmComponents(caseId, 'kick').toJSON();
    const parsedSave = mod.parseWickCustomId(row.components[0].custom_id);
    assert.equal(parsedSave.action, 'kick');
    assert.equal(parsedSave.verdict, 'save');
    assert.equal(parsedSave.caseId, caseId);
    assert.ok(mod.wickInteractionAllowed(parsedSave, '987654321098765432', '987654321098765432'));
    assert.ok(!mod.wickInteractionAllowed(parsedSave, '111111111111111111', '987654321098765432'));
});

test('panel confirmation embed carries the Wick layout for panel requests', () => {
    const embed = mod.buildWickConfirmEmbed({
        action: 'ban',
        target: { id: '123456789012345678', tag: 'spammer#0001' },
        moderator: { id: '987654321098765432', tag: 'wiz_1st' },
        reason: 'No reason provided (via Moderation Panel)',
        caseId: 54321
    }).toJSON();
    assert.equal(embed.author.name, `${moderationEmoji('ban')} Member Ban Confirmation`);
    assert.ok(embed.fields.some(f => f.name === `${moderationEmoji('reason')} Reason`));
    const userField = embed.fields.find(f => f.name === `${moderationEmoji('user')} User`);
    const moderatorField = embed.fields.find(f => f.name === `${moderationEmoji('shield')} Moderator`);
    assert.ok(userField.value.includes('**ID:** `123456789012345678`'));
    assert.ok(moderatorField.value.includes('**ID:** `987654321098765432`'));
    assert.ok(!userField.value.includes('\\n') && !moderatorField.value.includes('\\n'));
    assert.equal(embed.footer.text, 'Starry Moderation Engine • Case #54321');
});

test('panel deny embeds are compact and red', () => {
    const embed = panel.buildPanelDenyEmbed('❌ Permission denied.').toJSON();
    assert.equal(embed.author.name, '🛡️ Moderation Panel');
    assert.equal(embed.description, '❌ Permission denied.');
});

test('panel confirm timeout matches the Wick 60s window', () => {
    assert.equal(panel.PANEL_CONFIRM_TIMEOUT_MS, 60000);
});

test('mod.js shared builders remain available to the panel module', () => {
    assert.equal(typeof mod.buildStarryLogEmbed, 'function');
    assert.equal(typeof mod.buildWickConfirmEmbed, 'function');
    assert.equal(typeof mod.buildWickOutcomeEmbed, 'function');
    assert.ok(Array.isArray(mod.BOT_OWNERS));
});

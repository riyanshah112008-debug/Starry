'use strict';

const assert = require('node:assert/strict');
const { moderationEmoji } = require('../src/utils/moderationEmojis');
const {
    buildConfirmEmbed,
    buildConfirmComponents,
    buildOutcomeEmbed,
    collectConfirmVerdict,
    confirmInteractionAllowed,
    getConfirmAction,
    parseConfirmCustomId,
    resolveConfirmCollect
} = require('../src/utils/prefixModConfirm');

// --- Static action lookups -------------------------------------------------

assert.deepEqual(getConfirmAction('ban'), getConfirmAction('ban'));
assert.throws(() => getConfirmAction('nuke'), /Unknown moderation action/);
for (const action of ['ban', 'unban', 'kick']) {
    getConfirmAction(action);
}

// --- Custom-id round trip ---------------------------------------------------

for (const action of ['ban', 'unban', 'kick']) {
    const row = buildConfirmComponents(4242, action);
    const [yes, no] = row.components;
    assert.equal(yes.data.custom_id, `pwick_${action}_yes_4242`);
    assert.equal(no.data.custom_id, `pwick_${action}_no_4242`);
    assert.deepEqual(parseConfirmCustomId(yes.data.custom_id), { action, verdict: 'yes', caseId: 4242 });
    assert.deepEqual(parseConfirmCustomId(no.data.custom_id), { action, verdict: 'no', caseId: 4242 });
}
assert.equal(parseConfirmCustomId('other_thing'), null);
assert.equal(parseConfirmCustomId('pwick_ban_yes_notanumber'), null);

// --- Moderator-only gating ---------------------------------------------------

const parsed = parseConfirmCustomId('pwick_ban_yes_7');
assert.equal(confirmInteractionAllowed(parsed, '111', '111'), true);
assert.equal(confirmInteractionAllowed(parsed, '222', '111'), false);
assert.equal(confirmInteractionAllowed(null, '111', '111'), false);

// --- Embeds -----------------------------------------------------------------

const target = { id: '123', tag: 'target#1' };
const moderator = { id: '111', tag: 'mod#1' };
const confirmEmbed = buildConfirmEmbed({ action: 'ban', target, moderator, reason: 'rule breaking', caseId: 7 });
const confirmData = confirmEmbed.data;
assert.equal(confirmData.author.name, `${moderationEmoji('ban')} Member Ban Confirmation`);
assert.equal(confirmData.color, undefined, 'pending confirmation must not show an embed accent strip');
const prefixUser = confirmData.fields.find(f => f.name === `${moderationEmoji('user')} User`);
assert.ok(prefixUser);
assert.ok(prefixUser.value.includes('**ID:** `123`'));
assert.ok(!prefixUser.value.includes('\\n'));
const prefixModerator = confirmData.fields.find(f => f.name === `${moderationEmoji('shield')} Moderator`);
assert.ok(prefixModerator);
assert.ok(prefixModerator.value.includes('**ID:** `111`'));
assert.ok(!prefixModerator.value.includes('\\n'));
assert.ok(confirmData.fields.some(f => f.value.includes('rule breaking')));

const yesEmbed = buildOutcomeEmbed({ action: 'kick', verdict: 'yes', target, moderator, reason: 'r', caseId: 7 });
assert.equal(yesEmbed.data.author.name, `${moderationEmoji('kick')} Member Kicked`);
const noEmbed = buildOutcomeEmbed({ action: 'kick', verdict: 'no', target, moderator, reason: 'r', caseId: 7 });
assert.equal(noEmbed.data.author.name, `${moderationEmoji('denied')} Member Kick Cancelled`);
const expiredEmbed = buildOutcomeEmbed({ action: 'unban', verdict: 'expired', target, moderator, reason: 'r', caseId: 7 });
assert.match(expiredEmbed.data.author.name, /Expired/);
assert.throws(() => buildOutcomeEmbed({ action: 'ban', verdict: 'maybe' }), /Unknown confirmation verdict/);

// --- Collector flow -----------------------------------------------------------

function fakeButton(customId, userId) {
    return {
        customId,
        user: { id: userId },
        reply: () => Promise.resolve(),
        deferUpdate: () => Promise.resolve()
    };
}

function fakeMessage(buttons) {
    const handlers = { collect: null, end: null };
    const collector = {
        on(event, callback) { handlers[event] = callback; },
        stop(reason) { handlers.end([], reason); }
    };
    const message = {
        createMessageComponentCollector() { return collector; }
    };
    return { message, handlers };
}

function runScenario(action, clickCustomId, clickUserId, moderatorId, endReason) {
    const { message, handlers } = fakeMessage();
    let resolved = 'pending';
    const pending = collectConfirmVerdict(message, { caseId: 9, action, moderatorId });
    pending.then((verdict) => { resolved = verdict; });
    handlers.collect(fakeButton(clickCustomId, clickUserId));
    handlers.end([], endReason);
    return { pending, resolved: () => resolved };
}

(async () => {
    // Moderator clicking Yes resolves the verdict and stops the collector.
    {
        const scenario = runScenario('ban', 'pwick_ban_yes_9', '111', '111', 'yes');
        assert.equal(await scenario.pending, 'yes');
        assert.equal(scenario.resolved(), 'yes');
    }

    // A different user clicking is rejected; the collector keeps running until
    // it ends, and only then resolves as expired.
    {
        const scenario = runScenario('kick', 'pwick_kick_no_9', '222', '111', 'time');
        assert.equal(await scenario.pending, 'expired');
        assert.equal(scenario.resolved(), 'expired');
    }

    // Timeout (end without any click) resolves as expired.
    {
        const { message, handlers } = fakeMessage();
        let resolved = 'pending';
        const pending = collectConfirmVerdict(message, { caseId: 9, action: 'unban', moderatorId: '111' });
        pending.then((verdict) => { resolved = verdict; });
        handlers.end([], 'time');
        assert.equal(await pending, 'expired');
        assert.equal(resolved, 'expired');
    }

    // A Yes click resolves immediately, even if a stale end event follows.
    {
        const scenario = runScenario('unban', 'pwick_unban_yes_9', '111', '111', 'time');
        assert.equal(await scenario.pending, 'yes');
        assert.equal(scenario.resolved(), 'yes');
    }

    // Custom ids for another case or action never resolve the verdict.
    assert.equal(resolveConfirmCollect(fakeButton('pwick_ban_yes_8', '111'), { caseId: 9, action: 'ban', moderatorId: '111' }), null);
    assert.equal(resolveConfirmCollect(fakeButton('pwick_kick_yes_9', '111'), { caseId: 9, action: 'ban', moderatorId: '111' }), null);
    assert.equal(resolveConfirmCollect(fakeButton('garbage', '111'), { caseId: 9, action: 'ban', moderatorId: '111' }), null);

    console.log('Prefix moderation confirmation tests passed.');
})().catch((error) => {
    console.error(error);
    process.exit(1);
});

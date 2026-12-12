'use strict';

const assert = require('node:assert/strict');
const {
    CONFIRM_TIMEOUT_MS,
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

assert.equal(CONFIRM_TIMEOUT_MS, 5 * 60 * 1000, 'confirmation remains actionable for five minutes');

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
assert.equal(confirmData.author.name, 'Member Ban Confirmation');
assert.equal(confirmData.thumbnail, undefined);
assert.equal(confirmData.color, Number.parseInt('F28C28', 16), 'pending confirmation uses the Starry orange accent');
assert.equal(confirmData.thumbnail, undefined, 'confirmation should not display a large action image');
assert.ok(confirmData.fields.some(f => f.name === 'User'));
const prefixUserField = confirmData.fields.find(f => f.name === 'User');
assert.ok(prefixUserField.value.includes('• **ID:** `123`'));
assert.ok(confirmData.fields.some(f => f.name === 'Moderator'));
assert.ok(confirmData.fields.some(f => f.name === 'Reason' && f.value.includes('rule breaking')));

const yesEmbed = buildOutcomeEmbed({ action: 'kick', verdict: 'yes', target, moderator, reason: 'r', caseId: 7 });
assert.equal(yesEmbed.data.author.name, 'Member Kicked');
assert.ok(yesEmbed.data.fields.find(f => f.name === 'User').value.includes('• **ID:** `123`'));
assert.ok(!yesEmbed.data.fields.some(f => /[👤🛡️📝]/u.test(f.name)));
assert.equal(yesEmbed.data.thumbnail, undefined);
const noEmbed = buildOutcomeEmbed({ action: 'kick', verdict: 'no', target, moderator, reason: 'r', caseId: 7 });
assert.equal(noEmbed.data.author.name, 'Member Kick Cancelled');
assert.equal(noEmbed.data.thumbnail, undefined);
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

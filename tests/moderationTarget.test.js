'use strict';
const assert = require('node:assert/strict');
const {
    parseDiscordUserId,
    getTargetUserId,
    resolveModerationTarget
} = require('../src/utils/moderationTarget');

const memberUser = { id: '123456789012345678', tag: 'Mentioned#0001' };
const fetchedUser = { id: '234567890123456789', tag: 'Fetched#0001' };
const ctx = {
    isSlash: false,
    args: ['234567890123456789', 'Rule breaking'],
    message: { mentions: { users: { first: () => null } } },
    client: { users: { fetch: async id => id === fetchedUser.id ? fetchedUser : null } },
    guild: { members: { fetch: async id => id === memberUser.id ? { id } : null } }
};

(async () => {
    assert.equal(parseDiscordUserId('123456789012345678'), '123456789012345678');
    assert.equal(parseDiscordUserId('<@123456789012345678>'), '123456789012345678');
    assert.equal(parseDiscordUserId('<@!123456789012345678>'), '123456789012345678');
    assert.equal(parseDiscordUserId('<@234567890123456789>'), '234567890123456789');
    assert.equal(parseDiscordUserId('prefix234567890123456789'), null);
    assert.equal(parseDiscordUserId('123456789'), null);
    assert.equal(parseDiscordUserId('user123456789012345678'), null);
    assert.equal(getTargetUserId(ctx, 0), fetchedUser.id);

    const rawResolved = await resolveModerationTarget(ctx, 0);
    assert.equal(rawResolved.user.id, fetchedUser.id);
    assert.equal(rawResolved.member, null);

    const mentionCtx = {
        ...ctx,
        args: ['<@!123456789012345678>', 'Reason'],
        message: { mentions: { users: { first: () => memberUser } } }
    };
    assert.equal(getTargetUserId(mentionCtx, 0), memberUser.id);
    const mentionResolved = await resolveModerationTarget(mentionCtx, 0);
    assert.equal(mentionResolved.user.id, memberUser.id);
    assert.equal(mentionResolved.member.id, memberUser.id);

    // An explicit ID at the target position must win over another mention in
    // the reason text, so the resolver never moderates the wrong person.
    const unrelatedMention = { id: '345678901234567890', tag: 'Unrelated#0001' };
    const explicitIdWithReasonMention = {
        ...ctx,
        args: [fetchedUser.id, 'Reason involving <@345678901234567890>'],
        message: { mentions: { users: {
            first: () => unrelatedMention,
            get: id => id === unrelatedMention.id ? unrelatedMention : null,
            find: callback => [unrelatedMention].find(callback)
        } } }
    };
    assert.equal(getTargetUserId(explicitIdWithReasonMention, 0), fetchedUser.id);
    const preferredResolved = await resolveModerationTarget(explicitIdWithReasonMention, 0);
    assert.equal(preferredResolved.id, fetchedUser.id);
    assert.equal(preferredResolved.user.id, fetchedUser.id);

    console.log('Moderation mention and user ID resolver tests passed.');
})().catch(error => {
    console.error(error);
    process.exit(1);
});

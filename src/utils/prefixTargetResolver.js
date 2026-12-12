'use strict';

const DISCORD_USER_ID = /^(\\d{17,20})$/;
const USER_MENTION = /^<@!?(\\d{17,20})>$/;

function parseTargetUserId(value) {
    if (typeof value !== 'string') return null;
    const token = value.trim();
    const mention = USER_MENTION.exec(token);
    if (mention) return mention[1];
    const id = DISCORD_USER_ID.exec(token);
    return id ? id[1] : null;
}

function getMentionedUserId(message) {
    const users = message?.mentions?.users;
    if (!users) return null;
    const first = typeof users.first === 'function' ? users.first() : users.values?.().next?.().value;
    return first?.id && DISCORD_USER_ID.test(String(first.id)) ? String(first.id) : null;
}

async function resolvePrefixTarget(ctx, argIndex = 0, options = {}) {
    if (!ctx || !ctx.guild || !ctx.client) return { id: null, user: null, member: null };

    let id = parseTargetUserId(ctx.args?.[argIndex]);
    if (!id && options.allowMentionFallback !== false) id = getMentionedUserId(ctx.message);
    if (!id) return { id: null, user: null, member: null };

    const cachedUser = ctx.client.users?.cache?.get?.(id) || null;
    const user = cachedUser || await ctx.client.users.fetch(id).catch(() => null);
    const cachedMember = ctx.guild.members?.cache?.get?.(id) || null;
    const member = cachedMember || await ctx.guild.members.fetch(id).catch(() => null);

    return { id, user, member };
}

module.exports = {
    DISCORD_USER_ID,
    USER_MENTION,
    parseTargetUserId,
    getMentionedUserId,
    resolvePrefixTarget
};

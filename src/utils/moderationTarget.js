'use strict';

function parseDiscordUserId(value) {
    if (typeof value !== 'string') return null;
    const input = value.trim();
    const mention = /^<@!?(\d{17,20})>$/.exec(input);
    if (mention) return mention[1];
    return /^\d{17,20}$/.test(input) ? input : null;
}

function getMentionedUser(ctx, preferredId = null) {
    const users = ctx && ctx.message && ctx.message.mentions && ctx.message.mentions.users;
    if (!users) return null;
    if (preferredId && typeof users.get === 'function') {
        const preferred = users.get(preferredId);
        if (preferred) return preferred;
    }
    if (preferredId && typeof users.find === 'function') {
        const preferred = users.find(user => String(user.id) === String(preferredId));
        if (preferred) return preferred;
    }
    return users && typeof users.first === 'function' ? users.first() || null : null;
}

function getTargetUserId(ctx, argIndex = 0) {
    const args = ctx && Array.isArray(ctx.args) ? ctx.args : [];
    const explicitId = parseDiscordUserId(args[argIndex]);
    if (explicitId) return explicitId;
    const mentioned = getMentionedUser(ctx);
    return mentioned && /^\\d{17,20}$/.test(String(mentioned.id || ''))
        ? String(mentioned.id)
        : null;
}

async function resolveModerationTarget(ctx, argIndex = 0) {
    if (ctx && ctx.isSlash && ctx.interaction && ctx.interaction.options) {
        const selected = ctx.interaction.options.getUser('target') || ctx.interaction.options.getUser('user');
        if (selected) {
            const member = ctx.guild && ctx.guild.members ? await ctx.guild.members.fetch(selected.id).catch(() => null) : null;
            return { user: selected, member, id: selected.id };
        }
    }

    const id = getTargetUserId(ctx, argIndex);
    if (!id || !ctx || !ctx.client || !ctx.guild) return { user: null, member: null, id: null };

    const mentioned = getMentionedUser(ctx, id);
    const user = mentioned && String(mentioned.id) === id
        ? mentioned
        : (ctx.client.users.cache?.get?.(id) || await ctx.client.users.fetch(id).catch(() => null));
    const member = ctx.guild.members.cache?.get?.(id) || await ctx.guild.members.fetch(id).catch(() => null);
    return { user, member, id };
}

module.exports = {
    parseDiscordUserId,
    getMentionedUser,
    getTargetUserId,
    resolveModerationTarget
};

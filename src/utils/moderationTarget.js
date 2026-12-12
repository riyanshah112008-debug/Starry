'use strict';

function parseDiscordUserId(value) {
    if (typeof value !== 'string') return null;
    const input = value.trim();
    const mention = /^<@!?(\d{17,20})>$/.exec(input);
    if (mention) return mention[1];
    return /^\d{17,20}$/.test(input) ? input : null;
}

function getMentionedUser(ctx) {
    const users = ctx && ctx.message && ctx.message.mentions && ctx.message.mentions.users;
    return users && typeof users.first === 'function' ? users.first() || null : null;
}

function getTargetUserId(ctx, argIndex = 0) {
    const mentioned = getMentionedUser(ctx);
    if (mentioned && /^\d{17,20}$/.test(String(mentioned.id || ''))) return String(mentioned.id);
    const args = ctx && Array.isArray(ctx.args) ? ctx.args : [];
    return parseDiscordUserId(args[argIndex]);
}

async function resolveModerationTarget(ctx, argIndex = 0) {
    if (ctx && ctx.isSlash && ctx.interaction && ctx.interaction.options) {
        const selected = ctx.interaction.options.getUser('target') || ctx.interaction.options.getUser('user');
        if (selected) {
            const member = ctx.guild && ctx.guild.members ? await ctx.guild.members.fetch(selected.id).catch(() => null) : null;
            return { user: selected, member, id: selected.id };
        }
    }

    const mentioned = getMentionedUser(ctx);
    const id = mentioned && /^\d{17,20}$/.test(String(mentioned.id || ''))
        ? String(mentioned.id)
        : getTargetUserId(ctx, argIndex);
    if (!id || !ctx || !ctx.client || !ctx.guild) return { user: null, member: null, id: null };

    const user = mentioned && String(mentioned.id) === id
        ? mentioned
        : await ctx.client.users.fetch(id).catch(() => null);
    const member = await ctx.guild.members.fetch(id).catch(() => null);
    return { user, member, id };
}

module.exports = {
    parseDiscordUserId,
    getMentionedUser,
    getTargetUserId,
    resolveModerationTarget
};

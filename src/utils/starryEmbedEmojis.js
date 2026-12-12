'use strict';

const { getCachedModerationEmojis, emojiToken } = require('./moderationEmojis');
const { stripDiscordEmoji, emojiMentionToObject } = require('./starryDiscordUi');

function stripUnicodeEmoji(value) {
    return stripDiscordEmoji(value);
}

function starryButtonEmoji(emojis, key) {
    return emojiMentionToObject(emojiToken(emojis, key || 'features'));
}

function inferStarryEmojiKey(value, fallback = 'features') {
    const text = String(value || '').toLowerCase();
    const rules = [
        [/help|command|category|overview|home/, 'help'],
        [/music|queue|playing|audio|spotify|track|playback/, 'music'],
        [/dj|equalizer|filter|sound/, 'dj'],
        [/giveaway|reroll|winner/, 'giveaway'],
        [/ticket|support|transcript/, 'ticket'],
        [/confession|whisper/, 'confession'],
        [/birthday|birth/, 'birthday'],
        [/starboard|showcase/, 'starboard'],
        [/verif|captcha/, 'verify'],
        [/level|rank|xp/, 'leveling'],
        [/automod|anti.?spam|anti.?link|anti.?emoji/, 'automod'],
        [/security|lockdown|raid|nuke|shield/, 'security'],
        [/log|case|moderation|ban|kick|warn|timeout|mute|unban/, 'mod-action'],
        [/user.?info|userinfo|member.?info|avatar|profile|whois/, 'user-info'],
        [/manage.?roles|role.?panel|role.?manager/, 'manage-roles'],
        [/manage.?server|server.?info|guild.?info/, 'manage-server'],
        [/announcement|news|broadcast/, 'announcement'],
        [/premium|subscription|perk|upgrade/, 'premium'],
        [/gift|nitro|donat|vote|booster|boost/, 'gift'],
        [/link|dashboard|portal|website|invite/, 'link'],
        [/media|image|avatar|banner|attachment/, 'media'],
        [/ai|artwork|generate|spark|magic/, 'magic']
    ];
    return rules.find(([pattern]) => pattern.test(text))?.[1] || fallback;
}

/**
 * Adds the explicitly selected Starry feature icon to a builder's visible
 * title, while sanitizing any Unicode emoji. The global send policy handles
 * full embed and button sanitization on every Discord output path.
 */
function decorateStarryEmbed(embed, guild, key = null) {
    if (!embed || typeof embed !== 'object') return embed;
    const data = embed.data || embed;
    const inferred = key || inferStarryEmojiKey(
        [data.title, data.description, data.author?.name].filter(Boolean).join(' ')
    );
    const emojis = getCachedModerationEmojis(guild);

    if (typeof data.title === 'string') {
        const cleanTitle = stripUnicodeEmoji(data.title);
        const token = emojiToken(emojis, inferred);
        const title = token && cleanTitle.trim() && !cleanTitle.startsWith(token)
            ? `${token} ${cleanTitle}`.slice(0, 256)
            : cleanTitle.slice(0, 256);
        if (typeof embed.setTitle === 'function') embed.setTitle(title);
        else data.title = title;
    } else if (typeof data.description === 'string') {
        const cleanDescription = stripUnicodeEmoji(data.description);
        const token = emojiToken(emojis, inferred);
        const description = token && cleanDescription.trim() && !cleanDescription.startsWith(token)
            ? `${token} ${cleanDescription}`.slice(0, 4096)
            : cleanDescription.slice(0, 4096);
        if (typeof embed.setDescription === 'function') embed.setDescription(description);
        else data.description = description;
    }

    if (Array.isArray(data.fields)) {
        data.fields = data.fields.map(field => ({
            ...field,
            name: stripUnicodeEmoji(field.name || '').slice(0, 256),
            value: stripUnicodeEmoji(field.value || '').slice(0, 1024)
        }));
    }
    if (data.author?.name) data.author.name = stripUnicodeEmoji(data.author.name).slice(0, 256);
    if (data.footer?.text) data.footer.text = stripUnicodeEmoji(data.footer.text).slice(0, 2048);
    return embed;
}

module.exports = {
    stripUnicodeEmoji,
    inferStarryEmojiKey,
    starryButtonEmoji,
    decorateStarryEmbed
};

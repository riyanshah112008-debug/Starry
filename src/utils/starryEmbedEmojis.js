'use strict';

const { ensureModerationEmojis, emojiToken } = require('./moderationEmojis');

function stripUnicodeEmoji(value) {
    if (typeof value !== 'string') return value;
    return value
        .replace(/[\p{Extended_Pictographic}\uFE0F\u200D\u{1F1E6}-\u{1F1FF}]/gu, '')
        .replace(/[ \t]{2,}/g, ' ')
        .replace(/^[ \t]+|[ \t]+$/gm, '');
}

function starryButtonEmoji(emojis, key) {
    const token = emojiToken(emojis, key);
    const match = /^<a?:([a-zA-Z0-9_]{2,32}):(\d{17,20})>$/.exec(token);
    return match ? { id: match[2], name: match[1] } : undefined;
}

/**
 * Sanitizes all visible embed text to remove Unicode emoji and prepends the
 * matching guild-owned Starry emoji ID. Never places emoji mentions in author
 * headers, where Discord can expose their numeric IDs as literal text.
 */
async function decorateStarryEmbed(embed, guild, key) {
    if (!embed) return embed;

    const data = embed.data || {};
    if (typeof data.title === 'string') {
        const cleanTitle = stripUnicodeEmoji(data.title);
        if (cleanTitle) embed.setTitle(cleanTitle.slice(0, 256));
    }
    if (typeof data.description === 'string') embed.setDescription(stripUnicodeEmoji(data.description).slice(0, 4096));
    if (Array.isArray(data.fields)) {
        embed.setFields(data.fields.map(field => ({
            ...field,
            name: stripUnicodeEmoji(field.name).slice(0, 256),
            value: stripUnicodeEmoji(field.value).slice(0, 1024)
        })));
    }
    if (data.author?.name) embed.setAuthor({ ...data.author, name: stripUnicodeEmoji(data.author.name).slice(0, 256) });
    if (data.footer?.text) embed.setFooter({ ...data.footer, text: stripUnicodeEmoji(data.footer.text).slice(0, 2048) });

    if (!guild) return embed;
    const emojis = await ensureModerationEmojis(guild);
    const token = emojiToken(emojis, key);
    if (token && typeof embed.data.title === 'string' && embed.data.title.trim() && !embed.data.title.startsWith(token)) {
        embed.setTitle(`${token} ${embed.data.title}`.slice(0, 256));
    } else if (token && typeof embed.data.description === 'string' && embed.data.description.trim() && !embed.data.title && !embed.data.description.startsWith(token)) {
        embed.setDescription(`${token} ${embed.data.description}`.slice(0, 4096));
    }
    return embed;
}

module.exports = { decorateStarryEmbed, stripUnicodeEmoji, starryButtonEmoji };

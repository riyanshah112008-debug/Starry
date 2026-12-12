'use strict';

const { ensureModerationEmojis, emojiToken } = require('./moderationEmojis');

function stripUnicodeEmoji(value) {
    if (typeof value !== 'string') return value;
    return value
        .replace(/[\p{Extended_Pictographic}\p{Emoji_Modifier}\uFE0F\u200D\u20E3\u{1F1E6}-\u{1F1FF}]/gu, '')
        .replace(/[ \t]{2,}/g, ' ')
        .replace(/^[ \t]+|[ \t]+$/gm, '');
}

function starryButtonEmoji(emojis, key) {
    const token = emojiToken(emojis, key || inferStarryEmojiKey(embed));
    const match = /^<a?:([a-zA-Z0-9_]{2,32}):(\d{17,20})>$/.exec(token);
    return match ? { id: match[2], name: match[1] } : undefined;
}

/**
 * Sanitizes all visible embed text to remove Unicode emoji and prepends the
 * matching guild-owned Starry emoji ID. Never places emoji mentions in author
 * headers, where Discord can expose their numeric IDs as literal text.
 */
function inferStarryEmojiKey(embed) {
    const data = embed?.data || embed || {};
    const text = `${data.title || ''} ${data.description || ''}`.toLowerCase();
    const rules = [
        [/giveaway|reroll/, 'giveaway'], [/ticket|support/, 'ticket'], [/confession/, 'confession'],
        [/birthday/, 'birthday'], [/starboard/, 'starboard'], [/verif/, 'verify'],
        [/level|rank|xp/, 'leveling'], [/automod|auto.mod/, 'automod'], [/security|lockdown|raid|nuke/, 'security'],
        [/music|queue|playing|audio|spotify|dj/, 'music'], [/premium|subscription|perk/, 'premium'],
        [/user|member|avatar|profile/, 'user-info'], [/announcement/, 'announcement'], [/ai|artwork|image|spark/, 'ai-features'],
        [/log|case|moderation|ban|kick|warn|timeout/, 'mod-action'], [/help|command|category/, 'help']
    ];
    return rules.find(([pattern]) => pattern.test(text))?.[1] || 'features';
}

async function decorateStarryEmbed(embed, guild, key = null) {
    if (!embed) return embed;

    const data = embed.data || embed;
    if (typeof data.title === 'string') data.title = stripUnicodeEmoji(data.title).slice(0, 256);
    if (typeof data.description === 'string') data.description = stripUnicodeEmoji(data.description).slice(0, 4096);
    if (Array.isArray(data.fields)) data.fields = data.fields.map(field => ({ ...field, name: stripUnicodeEmoji(field.name).slice(0, 256), value: stripUnicodeEmoji(field.value).slice(0, 1024) }));
    if (data.author?.name) data.author.name = stripUnicodeEmoji(data.author.name).slice(0, 256);
    if (data.footer?.text) data.footer.text = stripUnicodeEmoji(data.footer.text).slice(0, 2048);

    if (!guild) return embed;
    const emojis = await ensureModerationEmojis(guild);
    const token = emojiToken(emojis, key || inferStarryEmojiKey(embed));
    if (token && typeof data.title === 'string' && data.title.trim() && !data.title.startsWith(token)) {
        const title = `${token} ${data.title}`.slice(0, 256);
        if (typeof embed.setTitle === 'function') embed.setTitle(title);
        else data.title = title;
    } else if (token && typeof data.description === 'string' && data.description.trim() && !data.title && !data.description.startsWith(token)) {
        const description = `${token} ${data.description}`.slice(0, 4096);
        if (typeof embed.setDescription === 'function') embed.setDescription(description);
        else data.description = description;
    }
    return embed;
}

async function decorateStarryPayload(payload, guild) {
    if (!payload || typeof payload !== 'object' || !guild) return payload;
    const output = { ...payload };
    if (Array.isArray(output.embeds)) {
        for (const embed of output.embeds) await decorateStarryEmbed(embed, guild);
    }
    if (Array.isArray(output.components)) {
        const emojis = await ensureModerationEmojis(guild);
        const rows = output.components;
        for (const row of rows) {
            for (const component of row?.components || []) {
                const data = component?.data || component || {};
                const label = String(data.label || data.custom_id || data.placeholder || '').toLowerCase();
                const key = /ban/.test(label) ? 'ban'
                    : /kick/.test(label) ? 'kick'
                    : /warn/.test(label) ? 'warn-user'
                    : /timeout|mute/.test(label) ? 'timeout'
                    : /verify/.test(label) ? 'verify'
                    : /ticket|support/.test(label) ? 'ticket'
                    : /giveaway/.test(label) ? 'giveaway'
                    : /music|play|queue/.test(label) ? 'music'
                    : /dj/.test(label) ? 'dj'
                    : /role/.test(label) ? 'manage-roles'
                    : /lock/.test(label) ? 'lockdown'
                    : /help|category/.test(label) ? 'help'
                    : 'features';
                const isButton = data.type === 2 || typeof component.setEmoji === 'function';
                const icon = isButton ? starryButtonEmoji(emojis, key) : undefined;
                if (icon && typeof component.setEmoji === 'function') component.setEmoji(icon);
                else if (icon) data.emoji = icon;
                else if (isButton && data.emoji && !data.emoji.id) delete data.emoji;
                if (data.label) data.label = stripUnicodeEmoji(data.label);
                if (data.placeholder) data.placeholder = stripUnicodeEmoji(data.placeholder);
                if (Array.isArray(data.options)) {
                    for (const option of data.options) {
                        const optionKey = /music/.test(String(option.value || '').toLowerCase()) ? 'music'
                            : /mod/.test(String(option.value || '').toLowerCase()) ? 'mod-action'
                            : /ticket/.test(String(option.value || '').toLowerCase()) ? 'ticket'
                            : /giveaway/.test(String(option.value || '').toLowerCase()) ? 'giveaway'
                            : /verify/.test(String(option.value || '').toLowerCase()) ? 'verify'
                            : /help|home/.test(String(option.value || '').toLowerCase()) ? 'help'
                            : 'features';
                        const optionIcon = starryButtonEmoji(emojis, optionKey);
                        if (optionIcon) option.emoji = optionIcon;
                        else if (option.emoji && !option.emoji.id) delete option.emoji;
                        if (option.label) option.label = stripUnicodeEmoji(option.label);
                    }
                }
            }
        }
    }
    return output;
}

module.exports = { decorateStarryEmbed, decorateStarryPayload, inferStarryEmojiKey, stripUnicodeEmoji, starryButtonEmoji };

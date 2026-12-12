'use strict';

// Exact custom emoji names to add to the server. This module only reads
// the guild's emoji IDs; it never creates or uploads Discord emojis.
const EMOJI_SPECS = Object.freeze([
    Object.freeze({ key: 'user', name: 'user_info' }),
    Object.freeze({ key: 'moderator', name: 'security' }),
    Object.freeze({ key: 'reason', name: 'edit' }),
    Object.freeze({ key: 'duration', name: 'timeout' }),
    Object.freeze({ key: 'case', name: 'logs' }),
    Object.freeze({ key: 'ban', name: 'ban' }),
    Object.freeze({ key: 'kick', name: 'kick' }),
    Object.freeze({ key: 'unban', name: 'unban' }),
    Object.freeze({ key: 'warn', name: 'warn' }),
    Object.freeze({ key: 'untimeout', name: 'untimeout' }),
    Object.freeze({ key: 'mod-action', name: 'mod_action' }),
    Object.freeze({ key: 'delete', name: 'delete' }),
    Object.freeze({ key: 'lockdown', name: 'lockdown' }),
    Object.freeze({ key: 'unlock', name: 'unlock' })
]);

const guildEmojiJobs = new Map();
const EMPTY_EMOJIS = Object.freeze({});

function findEmoji(collection, name) {
    if (!collection) return null;
    const values = typeof collection.values === 'function'
        ? Array.from(collection.values())
        : Array.isArray(collection) ? collection : [];
    return values.find(emoji => emoji && emoji.name === name) || null;
}

function emojiToken(emojis, key) {
    const token = emojis && emojis[key];
    return typeof token === 'string' && /^<a?:[a-zA-Z0-9_]{2,32}:\d{17,20}>$/.test(token) ? token : '';
}

function formatEmojiLabel(emojis, key, label) {
    const token = emojiToken(emojis, key);
    return token ? \`\${token} \${label}\` : label;
}

async function ensureModerationEmojis(guild) {
    if (!guild || !guild.id || !guild.emojis) return EMPTY_EMOJIS;
    if (guildEmojiJobs.has(guild.id)) return guildEmojiJobs.get(guild.id);

    const job = (async () => {
        let collection = guild.emojis.cache;
        try {
            collection = await guild.emojis.fetch();
        } catch (_) {
            // Use the local cache if Discord's emoji-list request is unavailable.
        }

        const emojiMap = Object.create(null);
        for (const spec of EMOJI_SPECS) {
            const emoji = findEmoji(collection, spec.name) || findEmoji(guild.emojis.cache, spec.name);
            if (emoji && emoji.id && emoji.name) {
                emojiMap[spec.key] = \`<:\${emoji.name}:\${emoji.id}>\`;
            }
        }

        const result = Object.freeze({ ...emojiMap });
        return result;
    })().catch(error => {
        console.warn('[Starry Moderation Emojis] Could not read server emoji IDs:', error?.name || 'Error');
        return EMPTY_EMOJIS;
    }).finally(() => {
        guildEmojiJobs.delete(guild.id);
    });

    guildEmojiJobs.set(guild.id, job);
    return job;
}

module.exports = {
    EMOJI_SPECS,
    ensureModerationEmojis,
    emojiToken,
    formatEmojiLabel
};

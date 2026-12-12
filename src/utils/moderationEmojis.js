'use strict';

// All server emoji names imported from the Starry pack. Starry only reads
// the guild's emoji IDs; it never creates or uploads Discord emojis.
const EMOJI_SPECS = Object.freeze([
    Object.freeze({ key: 'ban', name: 'starry_ban' }),
    Object.freeze({ key: 'kick', name: 'starry_kick' }),
    Object.freeze({ key: 'unban', name: 'starry_unban' }),
    Object.freeze({ key: 'mute', name: 'starry_mute' }),
    Object.freeze({ key: 'unmute', name: 'starry_unmute' }),
    Object.freeze({ key: 'warn', name: 'starry_warn' }),
    Object.freeze({ key: 'timeout', name: 'starry_timeout' }),
    Object.freeze({ key: 'untimeout', name: 'starry_untimeout' }),
    Object.freeze({ key: 'mod-action', name: 'starry_mod_action' }),
    Object.freeze({ key: 'manage-user', name: 'starry_manage_user' }),
    Object.freeze({ key: 'manage-roles', name: 'starry_manage_roles' }),
    Object.freeze({ key: 'manage-server', name: 'starry_manage_server' }),
    Object.freeze({ key: 'lockdown', name: 'starry_lockdown' }),
    Object.freeze({ key: 'unlock', name: 'starry_unlock' }),
    Object.freeze({ key: 'delete', name: 'starry_delete' }),
    Object.freeze({ key: 'edit', name: 'starry_edit' }),
    Object.freeze({ key: 'verify', name: 'starry_verify' }),
    Object.freeze({ key: 'security', name: 'starry_security' }),
    Object.freeze({ key: 'logs', name: 'starry_logs' }),
    Object.freeze({ key: 'announcement', name: 'starry_announcement' }),
    Object.freeze({ key: 'giveaway', name: 'starry_giveaway' }),
    Object.freeze({ key: 'starboard', name: 'starry_starboard' }),
    Object.freeze({ key: 'birthday', name: 'starry_birthday' }),
    Object.freeze({ key: 'confession', name: 'starry_confession' }),
    Object.freeze({ key: 'ticket', name: 'starry_ticket' }),
    Object.freeze({ key: 'premium', name: 'starry_premium' }),
    Object.freeze({ key: 'music', name: 'starry_music' }),
    Object.freeze({ key: 'dj', name: 'starry_dj' }),
    Object.freeze({ key: 'reaction-roles', name: 'starry_reaction_roles' }),
    Object.freeze({ key: 'leveling', name: 'starry_leveling' }),
    Object.freeze({ key: 'automod', name: 'starry_automod' }),
    Object.freeze({ key: 'ai-features', name: 'starry_ai_features' }),
    Object.freeze({ key: 'features', name: 'starry_features' }),
    Object.freeze({ key: 'user-info', name: 'starry_user_info' }),
    Object.freeze({ key: 'help', name: 'starry_help' }),
    Object.freeze({ key: 'warn-user', name: 'starry_warn_user' }),
    Object.freeze({ key: 'link', name: 'starry_link' }),
    Object.freeze({ key: 'media', name: 'starry_media' }),
    Object.freeze({ key: 'gift', name: 'starry_gift' }),
    Object.freeze({ key: 'magic', name: 'starry_magic' }),
    // Imported preview.png is also present in the server, but is not a feature icon.
    Object.freeze({ key: 'preview', name: 'preview' }),
    // Semantic aliases let existing moderation builders use readable field keys.
    Object.freeze({ key: 'user', name: 'starry_user_info' }),
    Object.freeze({ key: 'moderator', name: 'starry_security' }),
    Object.freeze({ key: 'reason', name: 'starry_edit' }),
    Object.freeze({ key: 'duration', name: 'starry_timeout' }),
    Object.freeze({ key: 'case', name: 'starry_logs' })
]);

const guildEmojiJobs = new Map();
const guildEmojiCache = new Map();
const EMOJI_CACHE_TTL_MS = 5 * 60 * 1000;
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
    return token ? `${token} ${label}` : label;
}

function buildEmojiMap(collection, fallbackCollection) {
    const emojiMap = Object.create(null);
    for (const spec of EMOJI_SPECS) {
        const emoji = findEmoji(collection, spec.name) || findEmoji(fallbackCollection, spec.name);
        if (emoji && emoji.id && emoji.name) {
            emojiMap[spec.key] = `<:${emoji.name}:${emoji.id}>`;
        }
    }
    return Object.freeze({ ...emojiMap });
}

function getCachedModerationEmojis(guild) {
    if (!guild || !guild.id || !guild.emojis) return EMPTY_EMOJIS;
    const cached = guildEmojiCache.get(guild.id);
    if (cached && cached.expiresAt > Date.now() && Object.keys(cached.value || {}).length > 0) return cached.value;
    const value = buildEmojiMap(guild.emojis.cache, guild.emojis.cache);
    if (Object.keys(value).length) {
        guildEmojiCache.set(guild.id, { value, expiresAt: Date.now() + EMOJI_CACHE_TTL_MS });
    }
    return value;
}

async function ensureModerationEmojis(guild) {
    if (!guild || !guild.id || !guild.emojis) return EMPTY_EMOJIS;
    const cached = guildEmojiCache.get(guild.id);
    if (cached && cached.expiresAt > Date.now() && Object.keys(cached.value || {}).length > 0) return cached.value;
    if (guildEmojiJobs.has(guild.id)) return guildEmojiJobs.get(guild.id);

    const job = (async () => {
        let collection = guild.emojis.cache;
        try {
            collection = await guild.emojis.fetch();
        } catch (_) {
            // Use the local cache if Discord's emoji-list request is unavailable.
        }
        const result = buildEmojiMap(collection, guild.emojis.cache);
        guildEmojiCache.set(guild.id, { value: result, expiresAt: Date.now() + (Object.keys(result).length ? EMOJI_CACHE_TTL_MS : 15_000) });
        return result;
    })().catch(error => {
        console.warn('[Starry Emojis] Could not read server emoji IDs:', error?.name || 'Error');
        const fallback = getCachedModerationEmojis(guild);
        guildEmojiCache.set(guild.id, { value: fallback, expiresAt: Date.now() + 30_000 });
        return fallback;
    }).finally(() => {
        guildEmojiJobs.delete(guild.id);
    });

    guildEmojiJobs.set(guild.id, job);
    return job;
}

module.exports = {
    EMOJI_SPECS,
    ensureModerationEmojis,
    getCachedModerationEmojis,
    emojiToken,
    formatEmojiLabel
};

'use strict';

const { PermissionFlagsBits } = require('discord.js');
const { iconAttachment } = require('./embedIcons');

const EMOJI_SPECS = Object.freeze([
    Object.freeze({ key: 'user', name: 'starry_user', asset: 'user-info', aliases: ['starry_user_info', 'user_info', 'user-info'] }),
    Object.freeze({ key: 'moderator', name: 'starry_moderator', asset: 'security', aliases: ['starry_security', 'security'] }),
    Object.freeze({ key: 'reason', name: 'starry_reason', asset: 'edit', aliases: ['starry_edit', 'edit'] }),
    Object.freeze({ key: 'duration', name: 'starry_duration', asset: 'timeout', aliases: ['starry_timeout', 'timeout'] }),
    Object.freeze({ key: 'case', name: 'starry_case', asset: 'logs', aliases: ['starry_logs', 'logs'] }),
    Object.freeze({ key: 'ban', name: 'starry_ban', asset: 'ban', aliases: ['ban'] }),
    Object.freeze({ key: 'kick', name: 'starry_kick', asset: 'kick', aliases: ['kick'] }),
    Object.freeze({ key: 'unban', name: 'starry_unban', asset: 'unban', aliases: ['unban'] })
]);

const guildEmojiCache = new Map();
const guildEmojiJobs = new Map();
const EMPTY_EMOJIS = Object.freeze({});

function findEmoji(collection, names) {
    if (!collection) return null;
    const values = typeof collection.values === 'function'
        ? Array.from(collection.values())
        : Array.isArray(collection) ? collection : [];
    return values.find(emoji => emoji && names.includes(emoji.name)) || null;
}

function emojiToken(emojis, key) {
    const token = emojis && emojis[key];
    return typeof token === 'string' && /^<a?:[a-zA-Z0-9_]{2,32}:\d{17,20}>$/.test(token) ? token : '';
}

function formatEmojiLabel(emojis, key, label, fallback = '') {
    const token = emojiToken(emojis, key) || fallback;
    return token ? `${token} ${label}` : label;
}

async function ensureModerationEmojis(guild, options = {}) {
    if (!guild || !guild.id || !guild.emojis || typeof guild.emojis.create !== 'function') {
        return EMPTY_EMOJIS;
    }
    if (guildEmojiCache.has(guild.id)) return guildEmojiCache.get(guild.id);
    if (guildEmojiJobs.has(guild.id)) return guildEmojiJobs.get(guild.id);

    const loadAttachment = typeof options.iconAttachment === 'function' ? options.iconAttachment : iconAttachment;
    const job = (async () => {
        let collection = guild.emojis.cache;
        try {
            collection = await guild.emojis.fetch();
        } catch (_) {
            // Use cached emojis when the guild emoji list cannot be fetched.
        }

        let botMember = guild.members && guild.members.me;
        if (!botMember && typeof guild.members?.fetchMe === 'function') {
            botMember = await guild.members.fetchMe().catch(() => null);
        }
        const managePermission = PermissionFlagsBits.ManageGuildExpressions ?? PermissionFlagsBits.ManageEmojisAndStickers;
        const canCreate = Boolean(managePermission && botMember?.permissions?.has?.(managePermission));
        const emojiMap = Object.create(null);

        for (const spec of EMOJI_SPECS) {
            const candidates = [spec.name, ...spec.aliases];
            let emoji = findEmoji(collection, candidates) || findEmoji(guild.emojis.cache, candidates);

            if (!emoji && canCreate) {
                try {
                    const asset = loadAttachment(spec.asset);
                    if (asset.contentType !== 'image/png' || !Buffer.isBuffer(asset.attachment)) continue;
                    emoji = await guild.emojis.create({
                        attachment: asset.attachment,
                        name: spec.name,
                        reason: 'Provision Starry moderation card icons'
                    });
                    if (emoji && collection && typeof collection.set === 'function') {
                        collection.set(emoji.id, emoji);
                    }
                } catch (error) {
                    const code = error && error.code ? String(error.code) : (error && error.name) || 'unknown';
                    console.warn(`[Starry Moderation Emojis] Could not provision ${spec.name}: ${code}`);
                }
            }

            if (emoji && emoji.id && emoji.name) {
                emojiMap[spec.key] = `<:${emoji.name}:${emoji.id}>`;
            }
        }

        if (emojiMap.duration) emojiMap.timeout = emojiMap.duration;
        const result = Object.freeze({ ...emojiMap });
        guildEmojiCache.set(guild.id, result);
        if (Object.keys(result).length === 0 && !canCreate) {
            console.warn('[Starry Moderation Emojis] Manage Expressions permission is missing; using text fallbacks.');
        }
        return result;
    })().catch(error => {
        console.warn('[Starry Moderation Emojis] Provisioning failed; using text fallbacks:', error?.name || 'Error');
        guildEmojiCache.set(guild.id, EMPTY_EMOJIS);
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

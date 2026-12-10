'use strict';

// Starry's moderation emoji pack is uploaded to the Starry Discord server.
// Store each uploaded emoji's numeric Discord ID in Render environment vars.
// If an ID is missing or malformed, keep the moderation UI readable with a
// Unicode fallback. Never hard-code guild-specific emoji IDs in source.
const EMOJI_DEFINITIONS = Object.freeze({
    shield: { name: 'starry_shield', env: 'STARRY_EMOJI_SHIELD_ID', fallback: '🛡️' },
    ban: { name: 'starry_gavel', env: 'STARRY_EMOJI_BAN_ID', fallback: '🔨' },
    user: { name: 'starry_user', env: 'STARRY_EMOJI_USER_ID', fallback: '👤' },
    identity: { name: 'starry_identity', env: 'STARRY_EMOJI_IDENTITY_ID', fallback: '🪪' },
    timeout: { name: 'starry_timeout', env: 'STARRY_EMOJI_TIMEOUT_ID', fallback: '⏱️' },
    kick: { name: 'starry_kick', env: 'STARRY_EMOJI_KICK_ID', fallback: '🚪' },
    approved: { name: 'starry_approved', env: 'STARRY_EMOJI_APPROVED_ID', fallback: '✅' },
    denied: { name: 'starry_denied', env: 'STARRY_EMOJI_DENIED_ID', fallback: '🚫' },
    reason: { name: 'starry_reason', env: 'STARRY_EMOJI_REASON_ID', fallback: '📝' }
});

function moderationEmoji(kind, env = process.env) {
    const definition = EMOJI_DEFINITIONS[kind];
    if (!definition) throw new Error(`Unknown Starry moderation emoji: ${kind}`);

    const rawId = env[definition.env];
    const emojiId = typeof rawId === 'string' ? rawId.trim() : '';
    if (/^\\d{17,20}$/.test(emojiId)) {
        return `<:${definition.name}:${emojiId}>`;
    }
    return definition.fallback;
}

module.exports = { EMOJI_DEFINITIONS, moderationEmoji };

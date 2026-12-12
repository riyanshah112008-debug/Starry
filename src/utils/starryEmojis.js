'use strict';

// ==========================================
// ⭐ STARRY CUSTOM EMOJI REGISTRY
// Maps semantic roles (fields and action titles) to the Starry server's
// uploaded custom emojis, with Unicode fallbacks so embeds never break.
// ==========================================
//
// When an emoji from the Starry pack is uploaded to the main server, add its
// Discord emoji ID below as `name: 'id'`. Field names and action titles then
// render `<:name:id>`. Until an ID is configured, `starryEmoji` returns the
// matching Unicode fallback (identical to the previous embed text).

// Discord emoji IDs are 17-20 digit snowflakes. Names must match the emoji
// names chosen when uploading to the Starry server.
const STARRY_EMOJI_IDS = {
    user: '',
    moderator: '',
    reason: '',
    duration: '',
    until: '',
    case: '',
    channel: '',
    link: '',
    ban: '',
    kick: '',
    unban: '',
    timeout: '',
    untimeout: '',
    warn: '',
    lockdown: '',
    unlock: '',
    edit: '',
    delete: '',
    cancelled: '',
    expired: ''
};

// Unicode fallbacks used whenever no custom emoji ID is configured.
const EMOJI_FALLBACKS = Object.freeze({
    user: '👤',
    moderator: '🛡️',
    reason: '📝',
    duration: '⏳',
    until: '⏰',
    case: '🏷️',
    channel: '📺',
    link: '🔗',
    ban: '🔨',
    kick: '👞',
    unban: '🟢',
    timeout: '⏳',
    untimeout: '🔓',
    warn: '⚠️',
    lockdown: '🔒',
    unlock: '🔓',
    edit: '🏷️',
    delete: '🧹',
    cancelled: '🚫',
    expired: '⌛'
});

const EMOJI_NAMES = Object.freeze(Object.keys(EMOJI_FALLBACKS));

const EMOJI_ID_PATTERN = /^\d{17,20}$/;

// Returns the custom emoji markup `<:name:id>` when `name` has a configured,
// well-formed Discord emoji ID, otherwise the Unicode fallback. Invalid or
// empty entries never reach Discord output.
function starryEmoji(name, fallback) {
    const id = STARRY_EMOJI_IDS[name];
    if (typeof id === 'string' && EMOJI_ID_PATTERN.test(id)) {
        return `<:${name}:${id}>`;
    }
    return fallback || EMOJI_FALLBACKS[name] || '';
}

// Field-name helper: `${emoji} ${label}` with the Starry custom emoji when
// available and the Unicode fallback otherwise.
function embedFieldName(name, label) {
    return `${starryEmoji(name)} ${label}`;
}

module.exports = { STARRY_EMOJI_IDS, EMOJI_FALLBACKS, EMOJI_NAMES, EMOJI_ID_PATTERN, starryEmoji, embedFieldName };

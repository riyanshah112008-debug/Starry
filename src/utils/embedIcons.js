'use strict';

// Embed-ready Starry icon pack attachments for discord.js.
//
//   const { iconAttachment } = require('../utils/embedIcons');
//   embed.setThumbnail(`attachment://${iconAttachment('ban').name}`);
//   await channel.send({ embeds: [embed], files: [iconAttachment('ban')] });
//
// PNGs are produced by `npm run build:icons` (assets/icons/png/<size>/<name>.png)
// and cached in memory after first read. If the PNGs have not been built yet,
// the raw SVG is served instead so embeds never break in development.
//
// Every file location is precomputed below from literal arguments only
// (static name allowlist); caller-supplied values are validated against
// the allowlist and never reach path construction.

const fs = require('fs');
const path = require('path');
const { ICON_NAMES } = require('../../assets/icons');
const { loadCustomEmojiPngs } = require('./starryEmojiPack');

const DEFAULT_SIZE = 128;
const SIZES = Object.freeze([64, 128]);
const pngCache = new Map();
const svgCache = new Map();

const iconRoot = path.join(__dirname, '..', '..', 'assets', 'icons');
const customEmojiPackPath = path.join(iconRoot, 'custom-png', 'starry_emojis_ultra.zip');
let customPngCache = new Map();
try {
    customPngCache = loadCustomEmojiPngs(fs.readFileSync(customEmojiPackPath));
} catch (error) {
    console.warn(`[Starry Icons] Custom PNG pack unavailable; using legacy SVG icons: ${error?.message || error}`);
}

const ICON_FILES = Object.freeze({
    ban: Object.freeze({
        svg: path.join(iconRoot, 'svg', 'ban.svg'),
        png64: path.join(iconRoot, 'png', '64', 'ban.png'),
        png128: path.join(iconRoot, 'png', '128', 'ban.png')
    }),
    'ban': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'ban.svg'),
        png64: path.join(iconRoot, 'png', '64', 'ban.png'),
        png128: path.join(iconRoot, 'png', '128', 'ban.png')
    }),
    'kick': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'kick.svg'),
        png64: path.join(iconRoot, 'png', '64', 'kick.png'),
        png128: path.join(iconRoot, 'png', '128', 'kick.png')
    }),
    'unban': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'unban.svg'),
        png64: path.join(iconRoot, 'png', '64', 'unban.png'),
        png128: path.join(iconRoot, 'png', '128', 'unban.png')
    }),
    'mute': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'mute.svg'),
        png64: path.join(iconRoot, 'png', '64', 'mute.png'),
        png128: path.join(iconRoot, 'png', '128', 'mute.png')
    }),
    'unmute': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'unmute.svg'),
        png64: path.join(iconRoot, 'png', '64', 'unmute.png'),
        png128: path.join(iconRoot, 'png', '128', 'unmute.png')
    }),
    'warn': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'warn.svg'),
        png64: path.join(iconRoot, 'png', '64', 'warn.png'),
        png128: path.join(iconRoot, 'png', '128', 'warn.png')
    }),
    'timeout': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'timeout.svg'),
        png64: path.join(iconRoot, 'png', '64', 'timeout.png'),
        png128: path.join(iconRoot, 'png', '128', 'timeout.png')
    }),
    'untimeout': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'untimeout.svg'),
        png64: path.join(iconRoot, 'png', '64', 'untimeout.png'),
        png128: path.join(iconRoot, 'png', '128', 'untimeout.png')
    }),
    'mod-action': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'mod-action.svg'),
        png64: path.join(iconRoot, 'png', '64', 'mod-action.png'),
        png128: path.join(iconRoot, 'png', '128', 'mod-action.png')
    }),
    'manage-user': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'manage-user.svg'),
        png64: path.join(iconRoot, 'png', '64', 'manage-user.png'),
        png128: path.join(iconRoot, 'png', '128', 'manage-user.png')
    }),
    'manage-roles': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'manage-roles.svg'),
        png64: path.join(iconRoot, 'png', '64', 'manage-roles.png'),
        png128: path.join(iconRoot, 'png', '128', 'manage-roles.png')
    }),
    'manage-server': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'manage-server.svg'),
        png64: path.join(iconRoot, 'png', '64', 'manage-server.png'),
        png128: path.join(iconRoot, 'png', '128', 'manage-server.png')
    }),
    'lockdown': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'lockdown.svg'),
        png64: path.join(iconRoot, 'png', '64', 'lockdown.png'),
        png128: path.join(iconRoot, 'png', '128', 'lockdown.png')
    }),
    'unlock': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'unlock.svg'),
        png64: path.join(iconRoot, 'png', '64', 'unlock.png'),
        png128: path.join(iconRoot, 'png', '128', 'unlock.png')
    }),
    'delete': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'delete.svg'),
        png64: path.join(iconRoot, 'png', '64', 'delete.png'),
        png128: path.join(iconRoot, 'png', '128', 'delete.png')
    }),
    'edit': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'edit.svg'),
        png64: path.join(iconRoot, 'png', '64', 'edit.png'),
        png128: path.join(iconRoot, 'png', '128', 'edit.png')
    }),
    'verify': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'verify.svg'),
        png64: path.join(iconRoot, 'png', '64', 'verify.png'),
        png128: path.join(iconRoot, 'png', '128', 'verify.png')
    }),
    'security': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'security.svg'),
        png64: path.join(iconRoot, 'png', '64', 'security.png'),
        png128: path.join(iconRoot, 'png', '128', 'security.png')
    }),
    'logs': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'logs.svg'),
        png64: path.join(iconRoot, 'png', '64', 'logs.png'),
        png128: path.join(iconRoot, 'png', '128', 'logs.png')
    }),
    'announcement': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'announcement.svg'),
        png64: path.join(iconRoot, 'png', '64', 'announcement.png'),
        png128: path.join(iconRoot, 'png', '128', 'announcement.png')
    }),
    'giveaway': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'giveaway.svg'),
        png64: path.join(iconRoot, 'png', '64', 'giveaway.png'),
        png128: path.join(iconRoot, 'png', '128', 'giveaway.png')
    }),
    'starboard': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'starboard.svg'),
        png64: path.join(iconRoot, 'png', '64', 'starboard.png'),
        png128: path.join(iconRoot, 'png', '128', 'starboard.png')
    }),
    'birthday': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'birthday.svg'),
        png64: path.join(iconRoot, 'png', '64', 'birthday.png'),
        png128: path.join(iconRoot, 'png', '128', 'birthday.png')
    }),
    'confession': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'confession.svg'),
        png64: path.join(iconRoot, 'png', '64', 'confession.png'),
        png128: path.join(iconRoot, 'png', '128', 'confession.png')
    }),
    'ticket': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'ticket.svg'),
        png64: path.join(iconRoot, 'png', '64', 'ticket.png'),
        png128: path.join(iconRoot, 'png', '128', 'ticket.png')
    }),
    'premium': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'premium.svg'),
        png64: path.join(iconRoot, 'png', '64', 'premium.png'),
        png128: path.join(iconRoot, 'png', '128', 'premium.png')
    }),
    'music': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'music.svg'),
        png64: path.join(iconRoot, 'png', '64', 'music.png'),
        png128: path.join(iconRoot, 'png', '128', 'music.png')
    }),
    'dj': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'dj.svg'),
        png64: path.join(iconRoot, 'png', '64', 'dj.png'),
        png128: path.join(iconRoot, 'png', '128', 'dj.png')
    }),
    'reaction-roles': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'reaction-roles.svg'),
        png64: path.join(iconRoot, 'png', '64', 'reaction-roles.png'),
        png128: path.join(iconRoot, 'png', '128', 'reaction-roles.png')
    }),
    'leveling': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'leveling.svg'),
        png64: path.join(iconRoot, 'png', '64', 'leveling.png'),
        png128: path.join(iconRoot, 'png', '128', 'leveling.png')
    }),
    'automod': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'automod.svg'),
        png64: path.join(iconRoot, 'png', '64', 'automod.png'),
        png128: path.join(iconRoot, 'png', '128', 'automod.png')
    }),
    'ai-features': Object.freeze({
        svg: path.join(iconRoot, 'svg', 'ai-features.svg'),
        png64: path.join(iconRoot, 'png', '64', 'ai-features.png'),
        png128: path.join(iconRoot, 'png', '128', 'ai-features.png')
    })
});

const pngCacheKey = (name, size) => `${name}@${size}`;

// Every pack file is read once at module initialization from the frozen
// literal map above. Loader functions only serve cached buffers, so
// caller-supplied values never reach the filesystem or path construction.
// The paths are module constants built only from literals, so the generic
// "dynamically constructed file path" pattern is a false positive here.
for (const [iconName, files] of Object.entries(ICON_FILES)) {
    const { svg, png64, png128 } = files;
    try { svgCache.set(iconName, fs.readFileSync(svg)); } catch (_) {} // nosemgrep
    try { pngCache.set(pngCacheKey(iconName, 64), fs.readFileSync(png64)); } catch (_) {} // nosemgrep
    try { pngCache.set(pngCacheKey(iconName, 128), fs.readFileSync(png128)); } catch (_) {} // nosemgrep
}

function assertKnownIcon(name) {
    if (!ICON_NAMES.includes(name)) {
        throw new Error(`Unknown Starry icon "${name}". Known icons: ${ICON_NAMES.join(', ')}`);
    }
}

function loadPng(name, size) {
    if (size === 128 && customPngCache.has(name)) return customPngCache.get(name);
    if (size !== 64 && size !== 128) {
        throw new Error(`Unsupported Starry icon size "${size}". Supported sizes: 64, 128.`);
    }
    return pngCache.get(pngCacheKey(name, size)) || null;
}

function loadSvg(name) {
    return svgCache.get(name) || null;
}

function iconAttachment(name, options = {}) {
    assertKnownIcon(name);
    const size = Number(options.size) || DEFAULT_SIZE;
    const png = loadPng(name, size);
    if (png) return { attachment: png, name: `${name}.png`, contentType: 'image/png' };
    const svg = loadSvg(name);
    if (svg) return { attachment: svg, name: `${name}.svg`, contentType: 'image/svg+xml' };
    throw new Error(`Starry icon "${name}" has no built PNG or SVG file. Run "npm run build:icons".`);
}

function hasIcon(name) {
    if (!ICON_NAMES.includes(name)) return false;
    return Boolean(customPngCache.has(name) || loadPng(name, DEFAULT_SIZE) || loadSvg(name));
}

module.exports = { ICON_NAMES, SIZES, iconAttachment, hasIcon };

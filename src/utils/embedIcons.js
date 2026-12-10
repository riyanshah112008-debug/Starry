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

const fs = require('fs');
const path = require('path');
const { ICON_NAMES } = require('../../assets/icons');

const DEFAULT_SIZE = 128;
const pngCache = new Map();
const svgCache = new Map();

const iconRoot = path.join(__dirname, '..', '..', 'assets', 'icons');

function assertKnownIcon(name) {
    if (!ICON_NAMES.includes(name)) {
        throw new Error(`Unknown Starry icon "${name}". Known icons: ${ICON_NAMES.join(', ')}`);
    }
}

function loadPng(name, size) {
    const key = `${name}@${size}`;
    if (pngCache.has(key)) return pngCache.get(key);
    const file = path.join(iconRoot, 'png', String(size), `${name}.png`);
    let buffer = null;
    try {
        buffer = fs.readFileSync(file);
    } catch (_) {
        buffer = null;
    }
    if (buffer) pngCache.set(key, buffer);
    return buffer;
}

function loadSvg(name) {
    if (svgCache.has(name)) return svgCache.get(name);
    const file = path.join(iconRoot, 'svg', `${name}.svg`);
    let buffer = null;
    try {
        buffer = fs.readFileSync(file);
    } catch (_) {
        buffer = null;
    }
    if (buffer) svgCache.set(name, buffer);
    return buffer;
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
    return ICON_NAMES.includes(name) && Boolean(loadPng(name, DEFAULT_SIZE) || loadSvg(name));
}

module.exports = { ICON_NAMES, iconAttachment, hasIcon };

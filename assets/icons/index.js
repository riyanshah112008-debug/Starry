'use strict';

// Starry moderation emoji/icon pack — name → standalone SVG file path.
// Every icon is a self-contained 24x24 viewBox SVG with the matte
// white-to-orange gradient inlined (no external references).

const path = require('path');

const ICON_NAMES = [
    'ban', 'kick', 'unban', 'mute', 'unmute', 'warn', 'timeout', 'untimeout',
    'mod-action', 'manage-user', 'manage-roles', 'manage-server', 'lockdown',
    'unlock', 'delete', 'edit', 'verify', 'security', 'logs', 'announcement',
    'giveaway', 'starboard', 'birthday', 'confession', 'ticket', 'premium',
    'music', 'dj', 'reaction-roles', 'leveling', 'automod', 'ai-features'
];

const svgDir = path.join(__dirname, 'svg');

const ICON_PATHS = Object.freeze(
    Object.fromEntries(ICON_NAMES.map(name => [name, path.join(svgDir, `${name}.svg`)]))
);

module.exports = { ICON_NAMES, ICON_PATHS };

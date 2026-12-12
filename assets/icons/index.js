'use strict';

// Starry moderation emoji/icon pack registry. ICON_PATHS maps the legacy SVG assets; the custom 40-image PNG pack is loaded from its ZIP by embedIcons.js.
// Every icon is a self-contained 24x24 viewBox SVG with the matte
// white-to-orange gradient inlined (no external references).
//
// The map below is fully literal on purpose: icon names come from this
// static allowlist only, and no runtime value ever reaches path
// construction (static-analysis path-injection clean).

const path = require('path');

const svgDir = path.join(__dirname, 'svg');

const ICON_NAMES = Object.freeze([
    'ban', 'kick', 'unban', 'mute', 'unmute', 'warn', 'timeout', 'untimeout', 'mod-action', 'manage-user', 'manage-roles', 'manage-server', 'lockdown', 'unlock', 'delete', 'edit', 'verify', 'security', 'logs', 'announcement', 'giveaway', 'starboard', 'birthday', 'confession', 'ticket', 'premium', 'music', 'dj', 'reaction-roles', 'leveling', 'automod', 'ai-features', 'features', 'user-info', 'help', 'warn-user', 'link', 'media', 'gift', 'magic'
]);

const ICON_PATHS = Object.freeze({
    'ban': path.join(svgDir, 'ban.svg'),
    'kick': path.join(svgDir, 'kick.svg'),
    'unban': path.join(svgDir, 'unban.svg'),
    'mute': path.join(svgDir, 'mute.svg'),
    'unmute': path.join(svgDir, 'unmute.svg'),
    'warn': path.join(svgDir, 'warn.svg'),
    'timeout': path.join(svgDir, 'timeout.svg'),
    'untimeout': path.join(svgDir, 'untimeout.svg'),
    'mod-action': path.join(svgDir, 'mod-action.svg'),
    'manage-user': path.join(svgDir, 'manage-user.svg'),
    'manage-roles': path.join(svgDir, 'manage-roles.svg'),
    'manage-server': path.join(svgDir, 'manage-server.svg'),
    'lockdown': path.join(svgDir, 'lockdown.svg'),
    'unlock': path.join(svgDir, 'unlock.svg'),
    'delete': path.join(svgDir, 'delete.svg'),
    'edit': path.join(svgDir, 'edit.svg'),
    'verify': path.join(svgDir, 'verify.svg'),
    'security': path.join(svgDir, 'security.svg'),
    'logs': path.join(svgDir, 'logs.svg'),
    'announcement': path.join(svgDir, 'announcement.svg'),
    'giveaway': path.join(svgDir, 'giveaway.svg'),
    'starboard': path.join(svgDir, 'starboard.svg'),
    'birthday': path.join(svgDir, 'birthday.svg'),
    'confession': path.join(svgDir, 'confession.svg'),
    'ticket': path.join(svgDir, 'ticket.svg'),
    'premium': path.join(svgDir, 'premium.svg'),
    'music': path.join(svgDir, 'music.svg'),
    'dj': path.join(svgDir, 'dj.svg'),
    'reaction-roles': path.join(svgDir, 'reaction-roles.svg'),
    'leveling': path.join(svgDir, 'leveling.svg'),
    'automod': path.join(svgDir, 'automod.svg'),
    'ai-features': path.join(svgDir, 'ai-features.svg')
});

module.exports = { ICON_NAMES, ICON_PATHS };

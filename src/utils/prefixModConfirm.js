'use strict';

// Wick-style Yes/No confirmation for the prefix moderation commands
// (,ban / ,unban / ,kick). Mirrors the slash-side flow in
// src/commands/moderation/mod.js, including its discipline: the collector
// path contains no async callbacks and every spawned promise carries an
// explicit .catch, so no discarded async promise exists anywhere here.

const { EmbedBuilder, ActionRowBuilder, ButtonBuilder, ButtonStyle } = require('discord.js');

const { hasIcon, iconAttachment } = require('./embedIcons');
const { starryEmoji } = require('./starryEmojis');

const CONFIRM_TIMEOUT_MS = 60000;

const CONFIRM_ACTIONS = {
    ban: { emoji: starryEmoji('ban'), label: 'Member Ban', pastTitle: 'Member Banned', icon: 'ban' },
    unban: { emoji: starryEmoji('unban'), label: 'Member Unban', pastTitle: 'Member Unbanned', icon: 'unban' },
    kick: { emoji: starryEmoji('kick'), label: 'Member Kick', pastTitle: 'Member Kicked', icon: 'kick' }
};

// Attaches the matching Starry icon as the small embed-author icon beside
// the title and exposes the
// attachment on `embed.iconFiles` so send sites can pass
// `files: embed.iconFiles` (always safe: empty array when no icon applies).
function applyEmbedIcon(embed, iconName) {
    try {
        if (iconName && hasIcon(iconName)) {
            const attachment = iconAttachment(iconName);
            // Small author icon beside the title (Discord supports
            // attachment:// for author icon_url), not a large thumbnail.
            const author = embed.data.author;
            if (author && author.name) {
                embed.setAuthor({ name: author.name, url: author.url, iconURL: `attachment://${attachment.name}` });
                embed.iconFiles = [attachment];
            }
            return embed;
        }
    } catch (_) {}
    embed.iconFiles = [];
    return embed;
}

// Static lookup only: no dynamic member access (object-injection sinks) and
// the allowlist is enforced by the switch itself.
function getConfirmAction(action) {
    switch (action) {
        case 'ban': return CONFIRM_ACTIONS.ban;
        case 'unban': return CONFIRM_ACTIONS.unban;
        case 'kick': return CONFIRM_ACTIONS.kick;
        default: throw new Error(`Unknown moderation action: ${action}`);
    }
}

function targetTag(target) {
    if (!target) return null;
    return target.tag || (target.user ? target.user.tag : target.username || 'Unknown User');
}

function buildConfirmEmbed({ action, target, moderator, reason, caseId, guild }) {
    const spec = getConfirmAction(action);

    const embed = new EmbedBuilder()
        .setAuthor({
            name: `${spec.emoji} ${spec.label} Confirmation`,
            iconURL: typeof guild?.iconURL === 'function' ? (guild.iconURL({ dynamic: true }) || undefined) : undefined
        });

    if (target) {
        embed.addFields({
            name: `${starryEmoji('user')} User`,
            value: `<@${target.id}> (\`${targetTag(target)}\`)\n**User ID:** \`${target.id}\``,
            inline: false
        });
    }
    if (moderator) {
        embed.addFields({
            name: `${starryEmoji('moderator')} Moderator`,
            value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`,
            inline: false
        });
    }
    if (reason) {
        embed.addFields({ name: `${starryEmoji('reason')} Reason`, value: `>>> ${reason}`, inline: false });
    }

    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    return applyEmbedIcon(embed, spec.icon);
}

function buildConfirmComponents(caseId, action) {
    getConfirmAction(action);
    return new ActionRowBuilder().addComponents(
        new ButtonBuilder().setCustomId(`pwick_${action}_yes_${caseId}`).setLabel('Yes').setStyle(ButtonStyle.Success),
        new ButtonBuilder().setCustomId(`pwick_${action}_no_${caseId}`).setLabel('No').setStyle(ButtonStyle.Danger)
    );
}

function parseConfirmCustomId(customId) {
    const match = /^pwick_(ban|unban|kick)_(yes|no)_(\d+)$/.exec(String(customId || '').trim());
    if (!match) return null;
    return { action: match[1], verdict: match[2], caseId: Number(match[3]) };
}

function confirmInteractionAllowed(parsed, userId, moderatorId) {
    if (!parsed) return false;
    if (userId == null || moderatorId == null) return false;
    return String(userId) === String(moderatorId);
}

function buildOutcomeEmbed({ action, verdict, target, moderator, reason, caseId }) {
    const spec = getConfirmAction(action);

    let authorName;
    let color;
    if (verdict === 'yes') {
        authorName = `${spec.emoji} ${spec.pastTitle}`;
        color = '#2ECC71';
    } else if (verdict === 'no') {
        authorName = `${starryEmoji('cancelled')} ${spec.label} Cancelled`;
        color = '#ED4245';
    } else if (verdict === 'expired') {
        authorName = `${starryEmoji('expired')} Confirmation Expired — no action taken`;
        color = '#747F8D';
    } else {
        throw new Error(`Unknown confirmation verdict: ${verdict}`);
    }

    const embed = new EmbedBuilder().setColor(color).setAuthor({ name: authorName });
    if (target) {
        embed.addFields({ name: `${starryEmoji('user')} User`, value: `<@${target.id}> (\`${targetTag(target)}\`)`, inline: false });
    }
    if (moderator) {
        embed.addFields({
            name: `${starryEmoji('moderator')} Moderator`,
            value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`,
            inline: false
        });
    }
    if (reason) {
        embed.addFields({ name: `${starryEmoji('reason')} Reason`, value: `>>> ${reason}`, inline: false });
    }
    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    // Green (passed) keeps the action icon; cancelled/expired embeds carry no
    // icon so the red/grey side colour alone signals the outcome.
    return applyEmbedIcon(embed, verdict === 'yes' ? spec.icon : null);
}

// Fully synchronous collector callbacks: every spawned promise carries its
// own .catch, so no async callback (and therefore no discarded async
// promise) is involved in this path.
function resolveConfirmCollect(button, { caseId, action, moderatorId }) {
    const parsed = parseConfirmCustomId(button.customId);
    if (!parsed || parsed.caseId !== caseId || parsed.action !== action || !confirmInteractionAllowed(parsed, button.user.id, moderatorId)) {
        if (typeof button.reply === 'function') {
            button.reply({ content: '❌ Only the commanding moderator can use these buttons.', ephemeral: true }).catch(() => {});
        }
        return null;
    }
    if (typeof button.deferUpdate === 'function') button.deferUpdate().catch(() => {});
    return parsed.verdict;
}

// Deliberately NOT an async function: the verdict promise comes from a plain
// executor whose callbacks are fully synchronous, and the collector stop
// reason is the single source of resolution.
function collectConfirmVerdict(message, { caseId, action, moderatorId }) {
    return new Promise((resolve) => {
        const collector = message.createMessageComponentCollector({ time: CONFIRM_TIMEOUT_MS });
        collector.on('collect', (button) => {
            try {
                const verdict = resolveConfirmCollect(button, { caseId, action, moderatorId });
                if (!verdict) return;
                collector.stop(verdict);
                resolve(verdict);
            } catch (error) {
                console.error('[PrefixConfirm] collect handling failed:', error?.message || error);
            }
        });
        collector.on('end', (_collected, endReason) => {
            if (endReason !== 'yes' && endReason !== 'no') resolve('expired');
        });
    });
}

module.exports = {
    CONFIRM_ACTIONS,
    CONFIRM_TIMEOUT_MS,
    applyEmbedIcon,
    buildConfirmEmbed,
    buildConfirmComponents,
    buildOutcomeEmbed,
    collectConfirmVerdict,
    confirmInteractionAllowed,
    getConfirmAction,
    parseConfirmCustomId,
    resolveConfirmCollect
};

'use strict';

// Wick-style Yes/No confirmation for the prefix moderation commands
// (,ban / ,unban / ,kick). Mirrors the slash-side flow in
// src/commands/moderation/mod.js, including its discipline: the collector
// path contains no async callbacks and every spawned promise carries an
// explicit .catch, so no discarded async promise exists anywhere here.

const { EmbedBuilder, ActionRowBuilder, ButtonBuilder, ButtonStyle } = require('discord.js');

const { hasIcon, iconAttachment } = require('./embedIcons');
const { formatEmojiLabel } = require('./moderationEmojis');
const { stripUnicodeEmoji } = require('./starryEmbedEmojis');

function sanitizeModerationEmbed(embed) {
    const data = embed.data;
    if (data.author?.name) data.author.name = stripUnicodeEmoji(data.author.name);
    if (data.footer?.text) data.footer.text = stripUnicodeEmoji(data.footer.text);
    if (Array.isArray(data.fields)) data.fields = data.fields.map(field => ({ ...field, name: stripUnicodeEmoji(field.name), value: stripUnicodeEmoji(field.value) }));
    if (data.title) data.title = stripUnicodeEmoji(data.title);
    if (data.description) data.description = stripUnicodeEmoji(data.description);
    return embed;
}

const CONFIRM_TIMEOUT_MS = 5 * 60 * 1000;

const CONFIRM_ACTIONS = {
    ban: { label: 'Member Ban', pastTitle: 'Member Banned', icon: 'ban' },
    unban: { label: 'Member Unban', pastTitle: 'Member Unbanned', icon: 'unban' },
    kick: { label: 'Member Kick', pastTitle: 'Member Kicked', icon: 'kick' }
};

// Places the matching Starry icon in the embed thumbnail slot. The
// attachment is referenced by the embed so Discord renders it in-card.
function applyEmbedIcon(embed, iconName) {
    try {
        if (iconName && hasIcon(iconName)) {
            const attachment = iconAttachment(iconName);
            // Reference the attachment as an embed thumbnail, not a standalone image.
            const author = embed.data.author;
            if (author && author.name) {
                embed.setThumbnail(`attachment://${attachment.name}`);
                embed.iconFiles = [attachment];
            }
            return embed;
        }
    } catch (_) {}
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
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

function buildConfirmEmbed({ action, target, moderator, reason, caseId, guild, emojis }) {
    const spec = getConfirmAction(action);

    const embed = new EmbedBuilder()
        .setColor('#F28C28')
        .setAuthor({
            name: `${spec.label} Confirmation`,
            iconURL: typeof guild?.iconURL === 'function' ? (guild.iconURL({ dynamic: true }) || undefined) : undefined
        });

    if (target) {
        embed.addFields({
            name: formatEmojiLabel(emojis, 'user', 'User'),
            value: `<@${target.id}> (\`${targetTag(target)}\`) • **ID:** \`${target.id}\``,
            inline: false
        });
    }
    if (moderator) {
        embed.addFields({
            name: formatEmojiLabel(emojis, 'moderator', 'Moderator'),
            value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`,
            inline: false
        });
    }
    if (reason) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'reason', 'Reason'), value: `>>> ${reason}`, inline: false });
    }

    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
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

function buildOutcomeEmbed({ action, verdict, target, moderator, reason, caseId, emojis }) {
    const spec = getConfirmAction(action);

    let authorName;
    let color;
    if (verdict === 'yes') {
        authorName = spec.pastTitle;
        color = '#2ECC71';
    } else if (verdict === 'no') {
        authorName = `${spec.label} Cancelled`;
        color = '#ED4245';
    } else if (verdict === 'expired') {
        authorName = 'Confirmation Expired — no action taken';
        color = '#747F8D';
    } else {
        throw new Error(`Unknown confirmation verdict: ${verdict}`);
    }

    const embed = new EmbedBuilder().setColor(color).setAuthor({ name: authorName });
    if (target) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'user', 'User'), value: `<@${target.id}> (\`${targetTag(target)}\`) • **ID:** \`${target.id}\``, inline: false });
    }
    if (moderator) {
        embed.addFields({
            name: formatEmojiLabel(emojis, 'moderator', 'Moderator'),
            value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`,
            inline: false
        });
    }
    if (reason) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'reason', 'Reason'), value: `>>> ${reason}`, inline: false });
    }
    if (caseId) embed.addFields({ name: formatEmojiLabel(emojis, 'case', 'Case ID'), value: `\`#${caseId}\``, inline: true });
    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    // Keep the outcome card compact; embed colour signals the verdict.
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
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

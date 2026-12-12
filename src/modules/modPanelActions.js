'use strict';
// ==========================================
// ⚖️ STARRY MODERATION CONTROL PANEL BUTTONS (mp_*)
// The /mod panel subcommand posts persistent buttons (Warn / Timeout / Kick /
// Ban) with ids mp_<action>_<targetUserId>. Those buttons previously had no
// handler anywhere — this module executes them with the same permission,
// hierarchy and Wick-style confirmation rules as the /mod command:
//   - kick / ban / timeout post a Save/Cancel confirmation embed first;
//   - warn (non-destructive) executes immediately with a Wick-style log embed;
//   - only the pressing moderator can use their own confirmation buttons and
//     unanswered confirmations expire after 60 seconds.
// ==========================================
const { EmbedBuilder, PermissionFlagsBits } = require('discord.js');
const { randomInt } = require('node:crypto');

const mod = require('../commands/moderation/mod');
const { ensureModerationEmojis } = require('../utils/moderationEmojis');

const BOT_OWNERS = mod.BOT_OWNERS || [];

const PANEL_ACTIONS = Object.freeze({
    warn: { permission: 'ModerateMembers', confirm: false },
    timeout: { permission: 'ModerateMembers', confirm: true, defaultMinutes: 60 },
    kick: { permission: 'KickMembers', confirm: true },
    ban: { permission: 'BanMembers', confirm: true }
});

const PANEL_ID_PATTERN = /^mp_(warn|timeout|kick|ban)_(\d{17,20})$/;

const PANEL_CONFIRM_TIMEOUT_MS = 5 * 60 * 1000;

function parsePanelButtonId(customId) {
    const match = PANEL_ID_PATTERN.exec(String(customId || '').trim());
    if (!match) return null;
    return { action: match[1], targetId: match[2] };
}

function buildPanelDenyEmbed(reason) {
    return new EmbedBuilder()
        .setColor('#ED4245')
        .setAuthor({ name: 'Moderation Panel' })
        .setDescription(reason);
}

// Static lookup: no dynamic member access (object-injection sinks) and the
// allowlist is enforced by the switch itself.
function panelPermissionBit(action) {
    switch (action) {
        case 'warn':
        case 'timeout':
            return PermissionFlagsBits.ModerateMembers;
        case 'kick':
            return PermissionFlagsBits.KickMembers;
        case 'ban':
            return PermissionFlagsBits.BanMembers;
        default:
            return null;
    }
}

async function executePanelAction({ interaction, action, targetId, targetUser, targetMember, reason, caseId, moderator, guild, emojis }) {
    try {
        const reasonLine = `${reason} | By: ${moderator.tag} (panel)`;
        switch (action) {
            case 'ban':
                await guild.members.ban(targetId, { reason: reasonLine });
                return mod.buildStarryLogEmbed({
                    title: 'Member Banned', color: '#ED4245',
                    target: targetUser, moderator, reason, caseId, guild, emojis
                });
            case 'kick':
                await targetMember.kick(reasonLine);
                return mod.buildStarryLogEmbed({
                    title: 'Member Kicked', color: '#DA373C',
                    target: targetUser, moderator, reason, caseId, guild, emojis
                });
            case 'timeout': {
                const durationMs = PANEL_ACTIONS.timeout.defaultMinutes * 60 * 1000;
                const expiresAt = new Date(Date.now() + durationMs);
                await targetMember.timeout(durationMs, reasonLine);
                return mod.buildStarryLogEmbed({
                    title: 'Member Timed Out', color: '#ED4245',
                    target: targetUser, moderator, reason,
                    duration: mod.formatWickDuration(PANEL_ACTIONS.timeout.defaultMinutes),
                    expiresAt, caseId, guild, emojis
                });
            }
            case 'warn':
                await targetUser.send(`⚠️ You were warned in **${guild.name}** for: ${reason}`).catch(() => null);
                return mod.buildStarryLogEmbed({
                    title: 'Member Warned', color: '#FEE75C',
                    target: targetUser, moderator, reason, caseId, guild, emojis
                });
            default:
                throw new Error(`Unknown panel action: ${action}`);
        }
    } catch (error) {
        console.error(`[ModPanel] ${action} ${targetId} failed:`, error?.message || error);
        throw error;
    }
}

// Fully synchronous: every spawned promise carries its own .catch, so no
// async callback (and therefore no discarded async promise) is involved in
// the collector path.
function resolvePanelCollect(button, { caseId, action, moderatorId }) {
    const parsed = mod.parseWickCustomId(button.customId);
    if (!parsed || parsed.caseId !== caseId || parsed.action !== action || !mod.wickInteractionAllowed(parsed, button.user.id, moderatorId)) {
        button.reply({ content: '❌ Only the pressing moderator can use these buttons.', ephemeral: true }).catch(() => {});
        return null;
    }
    button.deferUpdate().catch(() => {});
    return parsed.verdict;
}

// Deliberately NOT an async function: the verdict promise is assembled from
// a promise chain whose every link carries an explicit .catch, and the
// collector callbacks are fully synchronous, so no async callback (and
// therefore no discarded async promise) exists anywhere in this path.
function collectPanelVerdict(interaction, { caseId, action, moderatorId }) {
    return Promise.resolve()
        .then(() => interaction.fetchReply())
        .then((message) => new Promise((resolve) => {
            const collector = message.createMessageComponentCollector({ time: PANEL_CONFIRM_TIMEOUT_MS });
            collector.on('collect', (button) => {
                try {
                    const verdict = resolvePanelCollect(button, { caseId, action, moderatorId });
                    if (!verdict) return;
                    collector.stop(verdict);
                    resolve(verdict);
                } catch (error) {
                    console.error('[ModPanel] collect handling failed:', error?.message || error);
                }
            });
            collector.on('end', (_collected, endReason) => {
                if (endReason !== 'save' && endReason !== 'cancel') resolve('expired');
            });
        }))
        .catch(() => 'expired');
}

// Static lookup: no dynamic member access (object-injection sinks) and the
// allowlist is enforced by the switch itself.
function panelActionSpec(action) {
    switch (action) {
        case 'warn':
            return PANEL_ACTIONS.warn;
        case 'timeout':
            return PANEL_ACTIONS.timeout;
        case 'kick':
            return PANEL_ACTIONS.kick;
        case 'ban':
            return PANEL_ACTIONS.ban;
        default:
            return null;
    }
}

async function handlePanelButton(interaction) {
    const parsed = parsePanelButtonId(interaction.customId);
    if (!parsed) return false;

    const { action, targetId } = parsed;
    const spec = panelActionSpec(action);
    if (!spec) return false;
    const { guild, member, user, client } = interaction;
    const emojis = await ensureModerationEmojis(guild);

    if (!guild || !member) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ The moderation panel only works inside a server.')], ephemeral: true }).catch(() => {});
        return true;
    }
    const requiredBit = panelPermissionBit(action);
    if (!requiredBit || !member.permissions.has(requiredBit)) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ Permission denied.')], ephemeral: true }).catch(() => {});
        return true;
    }

    const isOwner = BOT_OWNERS.includes(user.id);
    const targetUser = await client.users.fetch(targetId).catch(() => ({ id: targetId, tag: `User (${targetId})`, username: `User (${targetId})` }));
    const targetMember = await guild.members.fetch(targetId).catch(() => null);
    const reason = 'No reason provided (via Moderation Panel)';
    // Cryptographically secure source for the human-readable case id.
    const caseId = randomInt(10000, 100000);

    if (targetMember && targetMember.id === user.id) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ You cannot moderate yourself.')], ephemeral: true }).catch(() => {});
        return true;
    }
    if (targetMember && !isOwner && targetMember.roles.highest.position >= member.roles.highest.position) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ Role hierarchy protection triggered.')], ephemeral: true }).catch(() => {});
        return true;
    }
    if ((action === 'kick' || action === 'timeout') && !targetMember) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ User not in server.')], ephemeral: true }).catch(() => {});
        return true;
    }
    if (action === 'ban' && targetMember && !targetMember.bannable && !isOwner) {
        await interaction.reply({ embeds: [buildPanelDenyEmbed('❌ Bot lacks permission to ban this member.')], ephemeral: true }).catch(() => {});
        return true;
    }

    if (!spec.confirm) {
        // Warn is non-destructive: execute immediately, Wick-style log embed.
        await interaction.deferReply({ ephemeral: true }).catch(() => {});
        try {
            const logEmbed = await executePanelAction({ interaction, action, targetId, targetUser, targetMember, reason, caseId, moderator: user, guild, emojis });
            const logChannel = typeof client.getLogChannel === 'function' ? await client.getLogChannel(guild, 'moderate').catch(() => null) : null;
            if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});
            await interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles, components: [] }).catch(() => {});
        } catch (error) {
            console.error(`[ModPanel] warn ${targetId} failed:`, error?.message || error);
            await interaction.editReply({ content: `❌ Failed to warn: \`${error?.message || 'unknown error'}\``, components: [] }).catch(() => {});
        }
        return true;
    }

    // Wick-style confirmation for destructive actions.
    const confirmEmbed = mod.buildWickConfirmEmbed({ action, target: targetUser, moderator: user, reason, caseId, guild, emojis });
    await interaction.reply({
        embeds: [confirmEmbed],
        files: confirmEmbed.iconFiles,
        components: [mod.buildWickConfirmComponents(caseId, action)],
        ephemeral: true
    }).catch(() => {});

    const verdict = await collectPanelVerdict(interaction, { caseId, action, moderatorId: user.id });
    if (verdict !== 'save') {
        const outcomeEmbed = mod.buildWickOutcomeEmbed({ action, verdict, target: targetUser, moderator: user, reason, caseId, guild, emojis });
        await interaction.editReply({
            embeds: [outcomeEmbed],
            files: outcomeEmbed.iconFiles,
            components: []
        }).catch(() => {});
        return true;
    }

    try {
        const logEmbed = await executePanelAction({ interaction, action, targetId, targetUser, targetMember, reason, caseId, moderator: user, guild, emojis });
        const logChannel = typeof client.getLogChannel === 'function' ? await client.getLogChannel(guild, 'moderate').catch(() => null) : null;
        if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});
        await interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles, components: [] }).catch(() => {});
    } catch (error) {
        console.error(`[ModPanel] ${action} ${targetId} failed:`, error?.message || error);
        await interaction.editReply({ content: `❌ Failed to ${action}: \`${error?.message || 'unknown error'}\``, components: [] }).catch(() => {});
    }
    return true;
}

module.exports = {
    PANEL_ACTIONS,
    PANEL_ID_PATTERN,
    PANEL_CONFIRM_TIMEOUT_MS,
    parsePanelButtonId,
    buildPanelDenyEmbed,
    executePanelAction,
    collectPanelVerdict,
    handlePanelButton
};

// ==========================================
// 🛡️ STARRY MODERATION SUITE - COMMAND DATA & EMBED BUILDER
// File Path: mod.js (Part 1 of 2)
// ==========================================
const { 
    SlashCommandBuilder, 
    EmbedBuilder, 
    ActionRowBuilder, 
    ButtonBuilder, 
    ButtonStyle, 
    PermissionFlagsBits, 
    ChannelType 
} = require('discord.js');

const BOT_OWNERS = ['1465049039153135639', '1257676837249617971'];

const { hasIcon, iconAttachment } = require('../../utils/embedIcons');
const { ensureModerationEmojis, formatEmojiLabel } = require('../../utils/moderationEmojis');
const { stripUnicodeEmoji } = require('../../utils/starryEmbedEmojis');

function sanitizeModerationEmbed(embed) {
    const data = embed.data;
    if (data.author?.name) data.author.name = stripUnicodeEmoji(data.author.name);
    if (data.footer?.text) data.footer.text = stripUnicodeEmoji(data.footer.text);
    if (Array.isArray(data.fields)) data.fields = data.fields.map(field => ({ ...field, name: stripUnicodeEmoji(field.name), value: stripUnicodeEmoji(field.value) }));
    if (data.title) data.title = stripUnicodeEmoji(data.title);
    if (data.description) data.description = stripUnicodeEmoji(data.description);
    return embed;
}

const safeIcon = (url) => (url ? String(url) : undefined);

// Starry icon pack: log titles map to their custom icon beside the title.
const LOG_ICONS = {
    'Member Banned': 'ban',
    'Member Kicked': 'kick',
    'Member Unbanned': 'unban',
    'Member Timed Out': 'timeout',
    'Member Timeout Removed': 'untimeout',
    'Member Warned': 'warn',
    'Warnings Cleared': 'mod-action',
    'Channel Messages Purged': 'delete',
    'Channel Locked': 'lockdown',
    'Channel Unlocked': 'unlock',
    'Nickname Updated': 'edit'
};

// Places the matching Starry icon in the embed thumbnail slot. Discord renders
// attachment-backed thumbnails inside the embed instead of as a standalone
// message image. Send sites must still include `files: embed.iconFiles`.
function applyEmbedIcon(embed, iconName) {
    try {
        if (iconName && hasIcon(iconName)) {
            const attachment = iconAttachment(iconName);
            // Small author icon beside the title (Discord supports
            // attachment:// for author icon_url), not a large thumbnail.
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

// Extracts human moderator if action was performed via automated bot
function parseModeratorDisplay(moderator, reason, guild) {
    if (!moderator) return '`Audit Log / Discord UI`';
    
    if (!moderator.bot) {
        return `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`;
    }

    // Bot execution detected
    let humanModDisplay = null;

    if (reason) {
        // Match user ID in reason (e.g. "Mod ID: 123456789" or "<@123456789>")
        const idMatch = reason.match(/(?:mod(?:erator)?|by|responsible|staff|user)[:\s]*<@!?(\d{17,19})>|(\d{17,19})/i);
        if (idMatch) {
            const foundId = idMatch[1] || idMatch[2];
            if (foundId && foundId !== moderator.id) {
                humanModDisplay = `<@${foundId}>`;
            }
        }

        // Match username/tag in reason (e.g. "Responsible Mod: hotties" or "By hotties#0")
        if (!humanModDisplay) {
            const tagMatch = reason.match(/(?:responsible\s*mod(?:erator)?|mod(?:erator)?|by|issued\s*by)[:\s]*([a-zA-Z0-9_.]+)(?:#\d{4})?/i);
            if (tagMatch && tagMatch[1]) {
                const username = tagMatch[1].toLowerCase();
                const foundMember = guild?.members?.cache?.find(m => m.user.username.toLowerCase() === username || m.user.tag.toLowerCase() === username);
                if (foundMember) {
                    humanModDisplay = `<@${foundMember.id}> (\`${foundMember.user.tag}\`)`;
                } else {
                    humanModDisplay = `\`${tagMatch[1]}\``;
                }
            }
        }
    }

    if (humanModDisplay) {
        return `${humanModDisplay} (using <@${moderator.id}>)`;
    }

    return `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`) [Bot]`;
}

function buildStarryLogEmbed({ title, color, target, moderator, reason, duration, expiresAt, caseId, extraFields = [], guild, emojis }) {
    const targetAvatar = target?.displayAvatarURL ? target.displayAvatarURL() : guild?.iconURL();
    const guildAvatar = guild?.iconURL();

    const embed = new EmbedBuilder()
        .setColor(color || '#ED4245')
        .setAuthor({ 
            name: title, 
            iconURL: safeIcon(targetAvatar)
        });

    if (target) {
        const targetTag = target.tag || (target.user ? target.user.tag : target.username || 'Unknown User');
        const targetId = target.id || 'N/A';
        embed.addFields({ name: formatEmojiLabel(emojis, 'user', 'Target User'), value: `<@${targetId}> (\`${targetTag}\`) • **ID:** \`${targetId}\``, inline: false });
    }

    const modValue = parseModeratorDisplay(moderator, reason, guild);
    embed.addFields({ name: formatEmojiLabel(emojis, 'moderator', 'Moderator'), value: modValue, inline: false });

    if (caseId) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'case', 'Case ID'), value: `\`#${caseId}\``, inline: true });
    }

    if (duration) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'duration', 'Duration'), value: `\`${duration}\``, inline: true });
    }

    if (expiresAt) {
        const timestamp = Math.floor(new Date(expiresAt).getTime() / 1000);
        embed.addFields({ name: formatEmojiLabel(emojis, 'duration', 'Until'), value: `<t:${timestamp}:F> (<t:${timestamp}:R>)`, inline: true });
    }

    if (reason) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'reason', 'Reason'), value: `>>> ${reason}`, inline: false });
    }

    if (extraFields.length > 0) {
        for (const field of extraFields) {
            embed.addFields(field);
        }
    }

    embed.setFooter({ 
        text: 'Starry Security Engine', 
        iconURL: safeIcon(guildAvatar) 
    });
    embed.setTimestamp();

    // Use the server's custom emoji ID in the author line. No PNG attachment
    // is sent, preventing a large standalone gavel image below the embed.
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
}

// ==========================================
// 🔨 WICK-STYLE CONFIRMATION PANELS
// Destructive punishments (ban / kick / timeout) are never applied
// immediately. The bot first posts a dark confirmation embed with a green
// Save button and a red Cancel button; only the commanding moderator may
// press them and unanswered panels expire after 60 seconds.
// ==========================================
const WICK_CONFIRM_TIMEOUT_MS = 5 * 60 * 1000;

const WICK_ACTIONS = {
    ban: { label: 'Member Ban', pastTitle: 'Member Banned', icon: 'ban' },
    kick: { label: 'Member Kick', pastTitle: 'Member Kicked', icon: 'kick' },
    timeout: { label: 'Member Timeout', pastTitle: 'Member Timed Out', icon: 'timeout' }
};

function formatWickDuration(totalMinutes) {
    if (totalMinutes % 1440 === 0) return `${totalMinutes / 1440} day(s)`;
    if (totalMinutes % 60 === 0) return `${totalMinutes / 60} hour(s)`;
    return `${totalMinutes} minute(s)`;
}

// Static lookup: no dynamic member access (object-injection sinks) and the
// allowlist is enforced by the switch itself.
function getWickAction(action) {
    switch (action) {
        case 'ban': return WICK_ACTIONS.ban;
        case 'kick': return WICK_ACTIONS.kick;
        case 'timeout': return WICK_ACTIONS.timeout;
        default: throw new Error(`Unknown moderation action: ${action}`);
    }
}

function buildWickConfirmEmbed({ action, target, moderator, reason, duration, caseId, guild, emojis }) {
    const spec = getWickAction(action);

    const embed = new EmbedBuilder()
        .setColor('#F28C28')
        .setAuthor({ name: `${spec.label} Confirmation`, iconURL: safeIcon(guild?.iconURL()) });

    if (target) {
        const tag = target.tag || (target.user ? target.user.tag : target.username || 'Unknown User');
        embed.addFields({ name: formatEmojiLabel(emojis, 'user', 'User'), value: `<@${target.id}> (\`${tag}\`) • **ID:** \`${target.id}\``, inline: false });
    }
    if (moderator) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'moderator', 'Moderator'), value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`, inline: false });
    }
    if (duration) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'duration', 'Duration'), value: `\`${duration}\``, inline: true });
    }
    if (reason) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'reason', 'Reason'), value: `>>> ${reason}`, inline: false });
    }

    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
}

function buildWickConfirmComponents(caseId, action) {
    getWickAction(action);
    return new ActionRowBuilder().addComponents(
        new ButtonBuilder().setCustomId(`wick_${action}_save_${caseId}`).setLabel('Save').setStyle(ButtonStyle.Success),
        new ButtonBuilder().setCustomId(`wick_${action}_cancel_${caseId}`).setLabel('Cancel').setStyle(ButtonStyle.Danger)
    );
}

function parseWickCustomId(customId) {
    const match = /^wick_(ban|kick|timeout)_(save|cancel)_(\d+)$/.exec(String(customId || '').trim());
    if (!match) return null;
    return { action: match[1], verdict: match[2], caseId: Number(match[3]) };
}

function wickInteractionAllowed(parsed, userId, moderatorId) {
    if (!parsed) return false;
    if (userId == null || moderatorId == null) return false;
    return String(userId) === String(moderatorId);
}

function buildWickOutcomeEmbed({ action, verdict, target, moderator, reason, duration, caseId, guild, emojis }) {
    const spec = getWickAction(action);

    let authorName;
    let color;
    if (verdict === 'save') {
        authorName = spec.pastTitle;
        color = '#2ECC71';
    } else if (verdict === 'cancel') {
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
        const tag = target.tag || (target.user ? target.user.tag : target.username || 'Unknown User');
        embed.addFields({ name: formatEmojiLabel(emojis, 'user', 'User'), value: `<@${target.id}> (\`${tag}\`) • **ID:** \`${target.id}\``, inline: false });
    }
    if (moderator) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'moderator', 'Moderator'), value: `<@${moderator.id}> (\`${moderator.tag || moderator.username}\`)`, inline: false });
    }
    if (reason) {
        embed.addFields({ name: formatEmojiLabel(emojis, 'reason', 'Reason'), value: `>>> ${reason}`, inline: false });
    }
    if (duration) embed.addFields({ name: formatEmojiLabel(emojis, 'duration', 'Duration'), value: `\`${duration}\``, inline: true });
    if (caseId) embed.addFields({ name: formatEmojiLabel(emojis, 'case', 'Case ID'), value: `\`#${caseId}\``, inline: true });
    embed.setFooter({ text: `Starry Moderation Engine • Case #${caseId || 'N/A'}` });
    embed.setTimestamp();
    // Keep the outcome card compact; embed colour communicates
    // whether the action succeeded, was cancelled, or expired.
    embed.iconFiles = [];
    return sanitizeModerationEmbed(embed);
}

// Fully synchronous: every spawned promise carries its own .catch, so no
// async callback (and therefore no discarded async promise) is involved in
// the collector path.
function resolveWickCollect(button, { caseId, action, moderatorId }) {
    const parsed = parseWickCustomId(button.customId);
    if (!parsed || parsed.caseId !== caseId || parsed.action !== action || !wickInteractionAllowed(parsed, button.user.id, moderatorId)) {
        button.reply({ content: '❌ Only the commanding moderator can use these buttons.', ephemeral: true }).catch(() => {});
        return null;
    }
    button.deferUpdate().catch(() => {});
    return parsed.verdict;
}

// Deliberately NOT an async function: the verdict promise is assembled from
// a promise chain whose every link carries an explicit .catch, and the
// collector callbacks are fully synchronous, so no async callback (and
// therefore no discarded async promise) exists anywhere in this path.
function collectWickVerdict(interaction, { caseId, action, moderatorId }) {
    return Promise.resolve()
        .then(() => interaction.fetchReply())
        .then((message) => new Promise((resolve) => {
            const collector = message.createMessageComponentCollector({ time: WICK_CONFIRM_TIMEOUT_MS });
            collector.on('collect', (button) => {
                try {
                    const verdict = resolveWickCollect(button, { caseId, action, moderatorId });
                    if (!verdict) return;
                    collector.stop(verdict);
                    resolve(verdict);
                } catch (error) {
                    console.error('[WickConfirm] collect handling failed:', error?.message || error);
                }
            });
            collector.on('end', (_collected, endReason) => {
                if (endReason !== 'save' && endReason !== 'cancel') resolve('expired');
            });
        }))
        .catch(() => 'expired');
}

module.exports = {
    data: new SlashCommandBuilder()
        .setName('mod')
        .setDescription('Supreme all-in-one moderation command suite')
        .setDefaultMemberPermissions(PermissionFlagsBits.ModerateMembers)

        .addSubcommand(sub => sub
            .setName('ban')
            .setDescription('Ban a user from the server')
            .addUserOption(opt => opt.setName('target').setDescription('The user to ban').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for the ban'))
            .addIntegerOption(opt => opt.setName('delete_days').setDescription('Days of messages to delete (0-7)').setMinValue(0).setMaxValue(7))
        )

        .addSubcommand(sub => sub
            .setName('unban')
            .setDescription('Unban a user by ID')
            .addStringOption(opt => opt.setName('userid').setDescription('The ID of the user to unban').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for the unban'))
        )

        .addSubcommand(sub => sub
            .setName('kick')
            .setDescription('Kick a member from the server')
            .addUserOption(opt => opt.setName('target').setDescription('The member to kick').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for the kick'))
        )

        .addSubcommand(sub => sub
            .setName('timeout')
            .setDescription('Timeout/Mute a member')
            .addUserOption(opt => opt.setName('target').setDescription('The member to timeout').setRequired(true))
            .addIntegerOption(opt => opt.setName('duration').setDescription('Duration in minutes').setRequired(true).setMinValue(1).setMaxValue(40320))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for the timeout'))
        )

        .addSubcommand(sub => sub
            .setName('untimeout')
            .setDescription('Remove timeout from a member')
            .addUserOption(opt => opt.setName('target').setDescription('The member to untimeout').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for untimeout'))
        )

        .addSubcommand(sub => sub
            .setName('purge')
            .setDescription('Delete/Clear bulk messages from a channel')
            .addIntegerOption(opt => opt.setName('amount').setDescription('Number of messages to delete (1-100)').setRequired(true).setMinValue(1).setMaxValue(100))
            .addUserOption(opt => opt.setName('target').setDescription('Filter messages by target user'))
        )

        .addSubcommand(sub => sub
            .setName('warn')
            .setDescription('Warn a user')
            .addUserOption(opt => opt.setName('target').setDescription('The user to warn').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for the warning').setRequired(true))
        )

        .addSubcommand(sub => sub
            .setName('warnings')
            .setDescription('View warnings for a user')
            .addUserOption(opt => opt.setName('target').setDescription('The user to inspect').setRequired(true))
        )

        .addSubcommand(sub => sub
            .setName('clearwarns')
            .setDescription('Clear all warnings for a user')
            .addUserOption(opt => opt.setName('target').setDescription('The user to clear warnings for').setRequired(true))
        )

        .addSubcommand(sub => sub
            .setName('panel')
            .setDescription('Open an interactive Moderation Control Panel for a user')
            .addUserOption(opt => opt.setName('target').setDescription('The member to moderate').setRequired(true))
        )

        .addSubcommand(sub => sub
            .setName('lockdown')
            .setDescription('Lock a text channel')
            .addChannelOption(opt => opt.setName('channel').setDescription('Channel to lock').addChannelTypes(ChannelType.GuildText))
            .addStringOption(opt => opt.setName('reason').setDescription('Reason for lockdown'))
        )

        .addSubcommand(sub => sub
            .setName('unlock')
            .setDescription('Unlock a text channel')
            .addChannelOption(opt => opt.setName('channel').setDescription('Channel to unlock').addChannelTypes(ChannelType.GuildText))
        )

        .addSubcommand(sub => sub
            .setName('nick')
            .setDescription('Change a user\'s nickname')
            .addUserOption(opt => opt.setName('target').setDescription('The member to nick').setRequired(true))
            .addStringOption(opt => opt.setName('nickname').setDescription('New nickname (leave blank to reset)'))
        ),
    // ==========================================
// 🛡️ MODERATION SUITE - EXECUTION DISPATCHER
// File Path: mod.js (Part 2 of 2)
// ==========================================
    async execute(interaction) {
        const { guild, member, options, user, client } = interaction;
        const subcommand = options.getSubcommand();
        const isOwner = BOT_OWNERS.includes(user.id);

        const checkUserPerm = (requiredPerm) => {
            if (isOwner) return true;
            return member.permissions.has(requiredPerm);
        };

        const canModerate = (targetMember) => {
            if (isOwner) return true;
            if (!targetMember) return true;
            if (targetMember.id === user.id) return false;
            if (targetMember.roles.highest.position >= member.roles.highest.position) return false;
            return true;
        };

        const getLogCh = async (type) => {
            if (typeof client.getLogChannel === 'function') {
                return await client.getLogChannel(guild, type);
            }
            return null;
        };

        await interaction.deferReply({ ephemeral: true });
        const caseId = Math.floor(Math.random() * 90000) + 10000;
        const emojis = await ensureModerationEmojis(guild);

        try {
            switch (subcommand) {
                case 'ban': {
                    if (!checkUserPerm(PermissionFlagsBits.BanMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const reason = options.getString('reason') || 'No reason provided';
                    const deleteDays = options.getInteger('delete_days') || 0;
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    if (targetMember && !canModerate(targetMember)) return interaction.editReply({ content: '❌ Cannot ban due to role hierarchy.' });
                    if (targetMember && !targetMember.bannable && !isOwner) return interaction.editReply({ content: '❌ Bot lacks permission.' });

                    // Wick-style confirmation: nothing is applied until Save is pressed.
                    const banConfirmEmbed = buildWickConfirmEmbed({ action: 'ban', target: targetUser, moderator: user, reason, caseId, guild, emojis });
                    await interaction.editReply({
                        embeds: [banConfirmEmbed],
                        files: banConfirmEmbed.iconFiles,
                        components: [buildWickConfirmComponents(caseId, 'ban')]
                    });
                    const verdict = await collectWickVerdict(interaction, { caseId, action: 'ban', moderatorId: user.id });
                    if (verdict !== 'save') {
                        const banOutcomeEmbed = buildWickOutcomeEmbed({ action: 'ban', verdict, target: targetUser, moderator: user, reason, caseId, guild, emojis });
                        return interaction.editReply({
                            embeds: [banOutcomeEmbed],
                            files: banOutcomeEmbed.iconFiles,
                            components: []
                        });
                    }

                    await guild.members.ban(targetUser.id, { reason: `${reason} | By: ${user.tag}`, deleteMessageSeconds: deleteDays * 86400 });

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Banned',
                        color: '#ED4245',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles, components: [] });
                }

                case 'unban': {
                    if (!checkUserPerm(PermissionFlagsBits.BanMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const userId = options.getString('userid');
                    const reason = options.getString('reason') || 'No reason provided';

                    try {
                        await guild.members.unban(userId, `${reason} | By: ${user.tag}`);
                    } catch (err) {
                        return interaction.editReply({ content: `❌ Failed to unban ID \`${userId}\`.` });
                    }

                    const targetUser = await client.users.fetch(userId).catch(() => ({ id: userId, tag: `User (${userId})` }));
                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Unbanned',
                        color: '#2ECC71',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'kick': {
                    if (!checkUserPerm(PermissionFlagsBits.KickMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const reason = options.getString('reason') || 'No reason provided';
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    if (!targetMember) return interaction.editReply({ content: '❌ User not in server.' });
                    if (!canModerate(targetMember)) return interaction.editReply({ content: '❌ Hierarchy protection triggered.' });

                    // Wick-style confirmation: nothing is applied until Save is pressed.
                    const kickConfirmEmbed = buildWickConfirmEmbed({ action: 'kick', target: targetUser, moderator: user, reason, caseId, guild, emojis });
                    await interaction.editReply({
                        embeds: [kickConfirmEmbed],
                        files: kickConfirmEmbed.iconFiles,
                        components: [buildWickConfirmComponents(caseId, 'kick')]
                    });
                    const verdict = await collectWickVerdict(interaction, { caseId, action: 'kick', moderatorId: user.id });
                    if (verdict !== 'save') {
                        const kickOutcomeEmbed = buildWickOutcomeEmbed({ action: 'kick', verdict, target: targetUser, moderator: user, reason, caseId, guild, emojis });
                        return interaction.editReply({
                            embeds: [kickOutcomeEmbed],
                            files: kickOutcomeEmbed.iconFiles,
                            components: []
                        });
                    }

                    await targetMember.kick(`${reason} | By: ${user.tag}`);

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Kicked',
                        color: '#DA373C',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles, components: [] });
                }

                case 'timeout': {
                    if (!checkUserPerm(PermissionFlagsBits.ModerateMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const durationMins = options.getInteger('duration');
                    const reason = options.getString('reason') || 'No reason provided';
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    if (!targetMember) return interaction.editReply({ content: '❌ User not in server.' });
                    if (!canModerate(targetMember)) return interaction.editReply({ content: '❌ Hierarchy protection triggered.' });

                    // Wick-style confirmation: nothing is applied until Save is pressed.
                    const timeoutConfirmEmbed = buildWickConfirmEmbed({ action: 'timeout', target: targetUser, moderator: user, reason, duration: formatWickDuration(durationMins), caseId, guild, emojis });
                    await interaction.editReply({
                        embeds: [timeoutConfirmEmbed],
                        files: timeoutConfirmEmbed.iconFiles,
                        components: [buildWickConfirmComponents(caseId, 'timeout')]
                    });
                    const verdict = await collectWickVerdict(interaction, { caseId, action: 'timeout', moderatorId: user.id });
                    if (verdict !== 'save') {
                        const timeoutOutcomeEmbed = buildWickOutcomeEmbed({ action: 'timeout', verdict, target: targetUser, moderator: user, reason, duration: formatWickDuration(durationMins), caseId, guild, emojis });
                        return interaction.editReply({
                            embeds: [timeoutOutcomeEmbed],
                            files: timeoutOutcomeEmbed.iconFiles,
                            components: []
                        });
                    }

                    const durationMs = durationMins * 60 * 1000;
                    const expiresAt = new Date(Date.now() + durationMs);

                    await targetMember.timeout(durationMs, `${reason} | By: ${user.tag}`);

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Timed Out',
                        color: '#ED4245',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        duration: `${durationMins}m`,
                        expiresAt: expiresAt,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles, components: [] });
                }

                case 'untimeout': {
                    if (!checkUserPerm(PermissionFlagsBits.ModerateMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const reason = options.getString('reason') || 'No reason provided';
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    if (!targetMember) return interaction.editReply({ content: '❌ User not in server.' });

                    await targetMember.timeout(null, `${reason} | By: ${user.tag}`);

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Timeout Removed',
                        color: '#2ECC71',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'purge': {
                    if (!checkUserPerm(PermissionFlagsBits.ManageMessages)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const amount = options.getInteger('amount');
                    const targetFilter = options.getUser('target');
                    const channel = interaction.channel;

                    // Slash invocations are interactions, not channel messages; count only matching messages.
                    const fetched = await channel.messages.fetch({ limit: 100 });
                    const candidates = fetched
                        .filter(m => !m.interactionMetadata && !m.interaction && (!targetFilter || m.author.id === targetFilter.id))
                        .sort((a, b) => b.createdTimestamp - a.createdTimestamp)
                        .first(amount);
                    const deleted = candidates.length ? await channel.bulkDelete(candidates, true) : new Map();

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Channel Messages Purged',
                        color: '#FEE75C',
                        target: targetFilter || null,
                        moderator: user,
                        reason: `Purged ${deleted.size} messages in ${channel}`,
                        extraFields: [{ name: '📺 Channel', value: `<#${channel.id}>`, inline: true }],
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = (await getLogCh('messages')) || (await getLogCh('moderate'));
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'warn': {
                    if (!checkUserPerm(PermissionFlagsBits.ModerateMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const reason = options.getString('reason');

                    await targetUser.send(`⚠️ You were warned in **${guild.name}** for: ${reason}`).catch(() => null);

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Member Warned',
                        color: '#FEE75C',
                        target: targetUser,
                        moderator: user,
                        reason: reason,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'warnings': {
                    const targetUser = options.getUser('target');
                    const embed = new EmbedBuilder()
                        .setTitle(`📋 Warnings for ${targetUser.tag}`)
                        .setColor('#70a1ff')
                        .setDescription(`Displaying active warnings logged for <@${targetUser.id}>.`)
                        .setTimestamp();

                    return interaction.editReply({ embeds: [embed] });
                }

                case 'clearwarns': {
                    if (!checkUserPerm(PermissionFlagsBits.ModerateMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Warnings Cleared',
                        color: '#2ECC71',
                        target: targetUser,
                        moderator: user,
                        reason: 'All active warnings cleared.',
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'panel': {
                    if (!checkUserPerm(PermissionFlagsBits.ModerateMembers)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    const embed = new EmbedBuilder()
                        .setTitle(`🛡️ Moderation Control Panel`)
                        .setColor('#5f27cd')
                        .setThumbnail(safeIcon(targetUser.displayAvatarURL()))
                        .addFields(
                            { name: 'Target User', value: `${targetUser.tag} (\`${targetUser.id}\`)`, inline: true },
                            { name: 'Joined Server', value: targetMember ? `<t:${Math.floor(targetMember.joinedTimestamp / 1000)}:R>` : 'Not in server', inline: true },
                            { name: 'Roles', value: targetMember ? `${targetMember.roles.cache.size - 1}` : 'N/A', inline: true }
                        )
                        .setFooter({ text: `Requested by ${user.tag}`, iconURL: safeIcon(user.displayAvatarURL()) });

                    const row = new ActionRowBuilder().addComponents(
                        new ButtonBuilder().setCustomId(`mp_warn_${targetUser.id}`).setLabel('Warn').setStyle(ButtonStyle.Warning),
                        new ButtonBuilder().setCustomId(`mp_timeout_${targetUser.id}`).setLabel('Timeout').setStyle(ButtonStyle.Secondary),
                        new ButtonBuilder().setCustomId(`mp_kick_${targetUser.id}`).setLabel('Kick').setStyle(ButtonStyle.Danger),
                        new ButtonBuilder().setCustomId(`mp_ban_${targetUser.id}`).setLabel('Ban').setStyle(ButtonStyle.Danger)
                    );

                    return interaction.editReply({ embeds: [sanitizeModerationEmbed(embed)], components: [row] });
                }

                case 'lockdown': {
                    if (!checkUserPerm(PermissionFlagsBits.ManageChannels)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetChannel = options.getChannel('channel') || interaction.channel;
                    const reason = options.getString('reason') || 'No reason provided';

                    await targetChannel.permissionOverwrites.edit(guild.roles.everyone, { SendMessages: false }, { reason: `Lockdown: ${reason}` });

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Channel Locked',
                        color: '#ED4245',
                        target: null,
                        moderator: user,
                        reason: reason,
                        extraFields: [{ name: '📺 Channel', value: `<#${targetChannel.id}>`, inline: true }],
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('channels') || await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'unlock': {
                    if (!checkUserPerm(PermissionFlagsBits.ManageChannels)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetChannel = options.getChannel('channel') || interaction.channel;

                    await targetChannel.permissionOverwrites.edit(guild.roles.everyone, { SendMessages: null });

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Channel Unlocked',
                        color: '#2ECC71',
                        target: null,
                        moderator: user,
                        reason: 'Channel unlocked.',
                        extraFields: [{ name: '📺 Channel', value: `<#${targetChannel.id}>`, inline: true }],
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('channels') || await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                case 'nick': {
                    if (!checkUserPerm(PermissionFlagsBits.ManageNicknames)) return interaction.editReply({ content: '❌ Permission denied.' });
                    const targetUser = options.getUser('target');
                    const newNick = options.getString('nickname') || null;
                    const targetMember = await guild.members.fetch(targetUser.id).catch(() => null);

                    if (!targetMember) return interaction.editReply({ content: '❌ User not in server.' });
                    if (!canModerate(targetMember)) return interaction.editReply({ content: '❌ Hierarchy protection triggered.' });

                    await targetMember.setNickname(newNick);

                    const logEmbed = buildStarryLogEmbed({
                        title: 'Nickname Updated',
                        color: '#5865F2',
                        target: targetUser,
                        moderator: user,
                        reason: `Changed nickname to ${newNick ? `\`${newNick}\`` : '*Reset*'}`,
                        caseId: caseId,
                        guild,
                        emojis
                    });

                    const logChannel = await getLogCh('members') || await getLogCh('moderate');
                    if (logChannel) await logChannel.send({ embeds: [logEmbed], files: logEmbed.iconFiles }).catch(() => {});

                    return interaction.editReply({ embeds: [logEmbed], files: logEmbed.iconFiles });
                }

                default:
                    return interaction.editReply({ content: '❌ Unknown subcommand.' });
            }
        } catch (error) {
            console.error(`Error in /mod ${subcommand}:`, error);
            return interaction.editReply({ content: `❌ An error occurred: \`${error.message}\`` });
        }
    }
};
            

// Pure builders exported for parity tests and the panel button module.
Object.assign(module.exports, {
    BOT_OWNERS,
    WICK_ACTIONS,
    buildStarryLogEmbed,
    buildWickConfirmEmbed,
    buildWickConfirmComponents,
    parseWickCustomId,
    wickInteractionAllowed,
    buildWickOutcomeEmbed,
    formatWickDuration
});

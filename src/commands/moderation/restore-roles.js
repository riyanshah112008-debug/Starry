// ==========================================
// ⚖️ STARRY RESTORE ROLES COMMAND
// File Path: src/commands/moderation/restore-roles.js
// Returns the roles that were removed from a user back to them.
// Works with both slash (/restore-roles) and prefix (,restore-roles).
// ==========================================
const { SlashCommandBuilder, PermissionFlagsBits, EmbedBuilder } = require('discord.js');
const config = require('../../config');
const RemovedRoleLog = require('../../models/RemovedRoleLog');
const { recordAuditEvent } = require('../../utils/auditTrail');
const { parseDiscordUserId } = require('../../utils/moderationTarget');

const SNOWFLAKE_PATTERN = /\b\d{17,20}\b/;

function resolveSubcommand(ctx) {
    if (ctx.isSlash) return ctx.options.getSubcommand() || 'restore';
    const first = (ctx.args[0] || '').toLowerCase();
    if (first === 'history' || first === 'restore') return first;
    return 'restore';
}

async function resolveTargetId(ctx, sub) {
    if (ctx.isSlash) {
        return ctx.options.getUser('target')?.id || null;
    }
    // Prefix mode: skip the subcommand keyword if present, then take the first mention/ID.
    let start = sub === 'restore' || (ctx.args[0] || '').toLowerCase() === 'history' ? 1 : 0;
    // If the user typed ",restore-roles history @user", args[0] was 'history'.
    if ((ctx.args[0] || '').toLowerCase() === 'history') start = 1;
    for (let i = start; i < ctx.args.length; i++) {
        const id = parseDiscordUserId(String(ctx.args[i] || ''));
        if (id) return id;
    }
    const mentioned = ctx.message?.mentions?.members?.first() || ctx.message?.mentions?.users?.first();
    return mentioned?.id || null;
}

module.exports = {
    name: 'restore-roles',
    aliases: ['giverolesback', 'roles-restore'],
    category: 'Moderation',
    description: 'Return the roles that were removed from a user back to them.',
    usage: ',restore-roles <@user / ID> [reason] | ,restore-roles history <@user / ID>',
    permissions: [PermissionFlagsBits.ManageRoles],
    guildOnly: true,

    data: new SlashCommandBuilder()
        .setName('restore-roles')
        .setDescription('⚖️ Return the roles that were removed from a user back to them')
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageRoles)
        .addSubcommand(sub => sub
            .setName('restore')
            .setDescription('Give back all roles previously removed from a user')
            .addUserOption(opt => opt.setName('target').setDescription('The user to restore roles to').setRequired(true))
            .addStringOption(opt => opt.setName('reason').setDescription('Why the roles are being restored'))
        )
        .addSubcommand(sub => sub
            .setName('history')
            .setDescription('Show which roles were removed from a user')
            .addUserOption(opt => opt.setName('target').setDescription('The user to look up').setRequired(true))
        ),

    async execute(ctx) {
        if (!ctx.guild?.id || !ctx.member) {
            return ctx.reply('❌ This command can only be used inside a Discord server.');
        }
        if (!ctx.member.permissions?.has(PermissionFlagsBits.ManageRoles) && !config.BOT_OWNERS.includes(ctx.user.id)) {
            return ctx.reply('❌ You need the **Manage Roles** permission to use this command.');
        }

        const sub = resolveSubcommand(ctx);
        const targetId = await resolveTargetId(ctx, sub);
        if (!targetId) {
            return ctx.reply('❌ Please mention a user or provide a valid User ID.\n*Usage: `restore-roles <@user / ID> [reason]`*');
        }

        const records = await RemovedRoleLog.find({ guildId: ctx.guild.id, userId: targetId, restored: false })
            .sort({ removedAt: -1 })
            .limit(20)
            .lean();

        if (!records.length) {
            return ctx.reply(`✅ There are no removed roles on record for <@${targetId}> in this server. Nothing to restore.`);
        }

        if (sub === 'history') {
            const lines = records.map((record, index) => {
                const roles = (record.roles || []).map(role => role.roleName).join(', ') || 'Unknown roles';
                const when = record.removedAt ? new Date(record.removedAt).toLocaleString() : 'Unknown date';
                return `**${index + 1}.** ${roles}\n> Removed by **${record.removedByTag || 'Unknown'}** on ${when}`;
            });
            const embed = new EmbedBuilder()
                .setColor(config.EMBED_COLORS.WARNING)
                .setTitle('📜 Removed Role History')
                .setDescription(`Roles previously removed from <@${targetId}>:\n\n${lines.join('\n\n')}`)
                .setFooter({ text: `Use "restore-roles restore" to give these roles back • ${records.length} record(s)` })
                .setTimestamp();
            return ctx.reply({ embeds: [embed] });
        }

        // --- Restore flow ---
        const targetMember = await ctx.guild.members.fetch(targetId).catch(() => null);
        if (!targetMember) {
            return ctx.reply(`❌ <@${targetId}> is not a member of this server right now. Their removed roles are still on record and can be restored once they rejoin (or use the sticky-roles system).`);
        }

        const botHighest = ctx.guild.members.me?.roles?.highest?.position || 0;
        const seen = new Set();
        const eligible = [];
        const skipped = [];

        for (const record of records) {
            for (const entry of (record.roles || [])) {
                if (seen.has(entry.roleId)) continue;
                seen.add(entry.roleId);
                if (entry.roleId === ctx.guild.id) continue; // @everyone
                const role = ctx.guild.roles.cache.get(entry.roleId);
                if (!role) { skipped.push(`${entry.roleName} (deleted)`); continue; }
                if (role.managed) { skipped.push(`${role.name} (managed/integration)`); continue; }
                if (targetMember.roles.cache.has(role.id)) { skipped.push(`${role.name} (already has it)`); continue; }
                if (role.position >= botHighest) { skipped.push(`${role.name} (above my top role)`); continue; }
                eligible.push(role);
            }
        }

        if (!eligible.length) {
            return ctx.reply(`⚠️ None of the recorded roles can be restored to <@${targetId}>.\n**Skipped:** ${skipped.join(', ') || 'unknown reasons'}`);
        }

        const reason = (ctx.isSlash ? ctx.options.getString('reason') : ctx.args.slice(1).join(' ')) || 'No reason provided';
        try {
            await targetMember.roles.add(eligible, `Role restore | ${reason} | By: ${ctx.user.tag || ctx.user.username}`);
        } catch (err) {
            return ctx.reply(`❌ Failed to restore roles: ${err.message}`);
        }

        await RemovedRoleLog.updateMany(
            { guildId: ctx.guild.id, userId: targetId, restored: false },
            { $set: { restored: true, restoredAt: new Date(), restoredBy: ctx.user.id } }
        ).catch(() => {});

        recordAuditEvent({
            guildId: ctx.guild.id,
            actor: {
                id: ctx.user.id,
                username: ctx.user.username,
                globalName: ctx.user.globalName,
                avatar: ctx.user.displayAvatarURL?.() || null
            },
            action: 'roles_restored',
            targetType: 'user',
            targetId,
            summary: `Restored ${eligible.length} role(s) to ${targetMember.user.tag || targetId}`,
            changes: {
                roles: eligible.map(role => role.name),
                skipped: skipped.slice(0, 20),
                reason
            },
            source: 'discord'
        }).catch(() => {});

        const embed = new EmbedBuilder()
            .setColor(config.EMBED_COLORS.SUCCESS)
            .setTitle('⚖️ Roles Restored')
            .setThumbnail(targetMember.user.displayAvatarURL({ dynamic: true }))
            .setDescription(`Returned **${eligible.length}** role(s) to <@${targetId}>.`)
            .addFields(
                { name: '➕ Restored Roles', value: eligible.map(role => role.toString()).join(', '), inline: false },
                { name: '🛡️ Moderator', value: `${ctx.user.tag || ctx.user.username} (\`${ctx.user.id}\`)`, inline: true },
                { name: '📝 Reason', value: reason, inline: true }
            )
            .setTimestamp();
        if (skipped.length) {
            embed.addFields({ name: '⏭️ Skipped (cannot be restored)', value: skipped.slice(0, 15).join(', '), inline: false });
        }
        return ctx.reply({ embeds: [embed] });
    }
};

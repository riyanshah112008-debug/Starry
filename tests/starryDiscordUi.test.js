'use strict';
const assert = require('node:assert/strict');
const { EmbedBuilder, ActionRowBuilder, ButtonBuilder, ButtonStyle, StringSelectMenuBuilder } = require('discord.js');
const { EMOJI_SPECS, ensureModerationEmojis, emojiToken } = require('../src/utils/moderationEmojis');
const { sanitizeStarryPayload, stripDiscordEmoji, installStarryDiscordUi, inferStarryEmojiKey } = require('../src/utils/starryDiscordUi');
const { EventEmitter } = require('node:events');

const byName = new Map();
EMOJI_SPECS.filter(spec => spec.name.startsWith('starry_')).forEach((spec, index) => {
    const id = String(100000000000000000n + BigInt(index));
    byName.set(spec.name, { id, name: spec.name });
});
const guild = {
    id: '199999999999999999',
    emojis: { cache: byName, fetch: async () => byName }
};

(async () => {
    const embed = new EmbedBuilder()
        .setAuthor({ name: '🛡️ Starry Security', iconURL: 'https://example.com/icon.png' })
        .setTitle('🎁 Giveaway Created')
        .setDescription('🎉 The giveaway is now active. ✅')
        .addFields(
            { name: '👤 Host', value: '🎊 <@123456789012345678>' },
            { name: '⏱️ Duration', value: '🕒 1 hour' }
        )
        .setFooter({ text: '✅ Starry System' });

    const row = new ActionRowBuilder().addComponents(
        new ButtonBuilder().setCustomId('music_play').setLabel('🎵 Music').setEmoji('🎵').setStyle(ButtonStyle.Primary),
        new ButtonBuilder().setCustomId('help_btn_mod').setLabel('🛡️ Mod').setEmoji('🛡️').setStyle(ButtonStyle.Secondary)
    );
    const select = new ActionRowBuilder().addComponents(
        new StringSelectMenuBuilder().setCustomId('help_select').setPlaceholder('📂 Choose a category').addOptions([
            { label: '🎵 Music', value: 'music', emoji: '🎵' },
            { label: '🛡️ Moderation', value: 'mod', emoji: '🛡️' },
            { label: '🛠️ Utility', value: 'util', emoji: '🛠️' }
        ])
    );

    assert.equal(inferStarryEmojiKey('🎁 Giveaway Created'), 'giveaway');
    const resolvedEmojiMap = await ensureModerationEmojis(guild);
    assert.match(emojiToken(resolvedEmojiMap, 'giveaway'), /^<:starry_giveaway:/);
    await sanitizeStarryPayload({ embeds: [embed], components: [row, select] }, guild);
    const data = embed.toJSON();
    assert.ok(data.title.startsWith('<:starry_giveaway:'));
    assert.ok(!/[🎁🎉✅🛡️👤⏱️🕒]/u.test(data.title + data.description + data.author.name + data.footer.text + data.fields.map(f => f.name + f.value).join('')));
    assert.ok(data.description.startsWith('The giveaway'));
    assert.ok(data.fields.some(field => field.name.startsWith('<:starry_user_info:') && field.name.endsWith('Host')));
    assert.ok(!data.author.name.includes('<:'));
    const buttonData = row.toJSON().components;
    assert.equal(buttonData[0].emoji.name, 'starry_music');
    assert.equal(buttonData[0].label, 'Music');
    assert.equal(buttonData[1].emoji.name, 'starry_mod_action');
    assert.equal(buttonData[1].label, 'Mod');
    const optionData = select.toJSON().components[0].options;
    assert.equal(optionData[0].emoji.name, 'starry_music');
    assert.equal(optionData[1].emoji.name, 'starry_mod_action');
    assert.equal(optionData[2].emoji.name, 'starry_help');
    assert.equal(stripDiscordEmoji('✅ Ready 🎉'), 'Ready');

    // The installed client-level policy must sanitize direct channel sends
    // and native interaction replies, not only CommandContext payloads.
    const sentPayloads = [];
    const channel = {
        id: '199999999999999991',
        guild,
        send: async payload => {
            sentPayloads.push(payload);
            return {
                guild,
                channel,
                edit: async next => { sentPayloads.push(next); return null; }
            };
        }
    };
    const client = new EventEmitter();
    const originalChannelSend = channel.send;
    client.channels = { cache: new Map([[channel.id, channel]]) };
    client.guilds = { cache: new Map([[guild.id, guild]]) };
    installStarryDiscordUi(client);
    assert.notEqual(channel.send, originalChannelSend, 'global installer must wrap cached guild channel sends');

    const directEmbed = new EmbedBuilder().setTitle('🎵 Music direct channel message');
    await channel.send({ embeds: [directEmbed] });
    assert.ok(directEmbed.data.title.startsWith('<:starry_music:'));
    assert.ok(!/[🎵]/u.test(directEmbed.data.title));

    const interaction = {
        guild,
        channel,
        reply: async payload => { sentPayloads.push(payload); return null; },
        deferred: false,
        replied: false
    };
    client.emit('interactionCreate', interaction);
    const slashEmbed = new EmbedBuilder().setTitle('🎁 Gift native slash response');
    await interaction.reply({ embeds: [slashEmbed] });
    assert.ok(slashEmbed.data.title.startsWith('<:starry_gift:'));
    assert.ok(!/[🎁]/u.test(slashEmbed.data.title));

    // The policy must also strip default emoji from DMs, where no guild icon
    // is available, rather than leaving Discord's built-in emoji behind.
    const dmPayload = { embeds: [new EmbedBuilder().setTitle('✅ Direct message')] };
    await sanitizeStarryPayload(dmPayload, null);
    assert.equal(dmPayload.embeds[0].data.title, 'Direct message');

    const { buildCategoryEmbed, createHelpComponents } = require('../src/utils/helpHelper');
    const helpEmbed = buildCategoryEmbed('home', ',');
    const helpRows = createHelpComponents();
    await sanitizeStarryPayload({ embeds: [helpEmbed], components: helpRows }, guild);
    assert.ok(helpEmbed.toJSON().title.startsWith('<:starry_help:'));
    assert.ok(!/[🎵🛡️🚀🛠️🎮💰🎭🤖🌟📂]/u.test(
        JSON.stringify(helpEmbed.toJSON()) + JSON.stringify(helpRows.map(row => row.toJSON()))
    ));
    const helpButtons = helpRows[1].toJSON().components;
    assert.equal(helpButtons[0].emoji.name, 'starry_music');
    assert.equal(helpButtons[1].emoji.name, 'starry_mod_action');

    const sendChannel = {
        guild,
        send: async payload => payload
    };
    const fakeClient = new EventEmitter();
    fakeClient.channels = { cache: new Map([['channel', sendChannel]]) };
    fakeClient.guilds = { cache: new Map([[guild.id, { ...guild, channels: { cache: new Map([['channel', sendChannel]]) } }]]) };
    installStarryDiscordUi(fakeClient);
    const globallySent = await sendChannel.send({
        embeds: [new EmbedBuilder().setTitle('🎵 Queue Ready')],
        components: [new ActionRowBuilder().addComponents(
            new ButtonBuilder().setCustomId('music_queue').setLabel('🎵 Queue').setEmoji('🎵').setStyle(ButtonStyle.Secondary)
        )]
    });
    assert.ok(globallySent.embeds[0].toJSON().title.startsWith('<:starry_music:'));
    assert.equal(globallySent.components[0].toJSON().components[0].emoji.name, 'starry_music');

    console.log('Global Starry Discord UI sanitization tests passed.');
})().catch(error => {
    console.error(error);
    process.exit(1);
});

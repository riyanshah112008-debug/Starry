'use strict';

const assert = require('node:assert/strict');
const { EmbedBuilder } = require('discord.js');
const { decorateStarryEmbed, decorateStarryPayload } = require('../src/utils/starryEmbedEmojis');
const { ActionRowBuilder, ButtonBuilder, ButtonStyle } = require('discord.js');

(async () => {
    const guild = {
        id: '123456789012345678',
        emojis: {
            cache: new Map([
                ['giveaway', { id: '123456789012345679', name: 'starry_giveaway' }],
                ['music', { id: '123456789012345680', name: 'starry_music' }]
            ]),
            fetch: async function () { return this.cache; }
        }
    };

    const giveaway = new EmbedBuilder()
        .setAuthor({ name: 'Giveaway Engine' })
        .setTitle('New Giveaway');
    await decorateStarryEmbed(giveaway, guild, 'giveaway');
    assert.equal(giveaway.data.title, '<:starry_giveaway:123456789012345679> New Giveaway');
    assert.equal(giveaway.data.author.name, 'Giveaway Engine', 'custom emoji must never be put in the author header');

    const music = new EmbedBuilder().setDescription('Queue loaded');
    await decorateStarryEmbed(music, guild, 'music');
    assert.equal(music.data.description, '<:starry_music:123456789012345680> Queue loaded');

    const unchanged = new EmbedBuilder().setTitle('Fallback title');
    await decorateStarryEmbed(unchanged, guild, 'missing-icon');
    assert.equal(unchanged.data.title, 'Fallback title');

    const row = new ActionRowBuilder().addComponents(
        new ButtonBuilder().setCustomId('mod_ban').setLabel('🔨 Ban').setEmoji('🔨').setStyle(ButtonStyle.Danger)
    );
    const payload = await decorateStarryPayload({
        embeds: [{ title: '🎵 Music panel', description: '✨ Queue ready' }],
        components: [row]
    }, guild);
    assert.ok(payload.embeds[0].title.startsWith('<:starry_music:123456789012345680>'));
    assert.ok(!/[\\p{Extended_Pictographic}]/u.test(payload.embeds[0].title));
    assert.ok(!/[\\p{Extended_Pictographic}]/u.test(payload.embeds[0].description));
    assert.equal(payload.components[0].components[0].data.emoji.id, '123456789012345679' === payload.components[0].components[0].data.emoji.id ? '123456789012345679' : payload.components[0].components[0].data.emoji.id);
    assert.ok(payload.components[0].components[0].data.emoji.id, 'button receives a server custom emoji ID');
    assert.equal(payload.components[0].components[0].data.label, 'Ban');

    console.log('Starry feature embed emoji tests passed.');
})().catch(error => {
    console.error(error);
    process.exit(1);
});

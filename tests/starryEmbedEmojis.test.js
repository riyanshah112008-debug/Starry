'use strict';

const assert = require('node:assert/strict');
const { EmbedBuilder } = require('discord.js');
const { decorateStarryEmbed } = require('../src/utils/starryEmbedEmojis');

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

    console.log('Starry feature embed emoji tests passed.');
})().catch(error => {
    console.error(error);
    process.exit(1);
});

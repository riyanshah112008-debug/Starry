'use strict';

const assert = require('node:assert/strict');
const { buildCategoryEmbed, createHelpComponents } = require('../src/utils/helpHelper');

const emojis = {
    help: '<:starry_help:123456789012345678>',
    music: '<:starry_music:123456789012345679>',
    'mod-action': '<:starry_mod_action:123456789012345680>',
    gift: '<:starry_gift:123456789012345681>',
    magic: '<:starry_magic:123456789012345682>',
    features: '<:starry_features:123456789012345683>'
};
const embed = buildCategoryEmbed('home', ',', emojis);
assert.ok(embed.data.title.startsWith(emojis.help));
assert.ok(!/\p{Extended_Pictographic}/u.test(embed.data.title));
assert.ok(embed.data.fields.every(field => !/\p{Extended_Pictographic}/u.test(field.name)));
assert.ok(embed.data.fields[0].name.startsWith(emojis.music));
assert.ok(embed.data.fields[1].name.startsWith(emojis['mod-action']));

const [menuRow, buttonRow] = createHelpComponents(emojis);
const options = menuRow.components[0].toJSON().options;
assert.equal(options[0].emoji.id, '123456789012345678');
assert.equal(options.find(option => option.value === 'music').emoji.id, '123456789012345679');
assert.equal(buttonRow.components[0].data.emoji.id, '123456789012345679');
assert.equal(buttonRow.components[1].data.emoji.id, '123456789012345680');
assert.equal(buttonRow.components[0].data.label, 'Music');

console.log('Help custom emoji tests passed.');

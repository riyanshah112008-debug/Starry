'use strict';
const { ensureModerationEmojis, emojiToken } = require('./moderationEmojis');

const UNICODE_EMOJI = /[\p{Extended_Pictographic}\p{Emoji_Modifier}\uFE0F\u200D\u20E3\u{1F1E6}-\u{1F1FF}]/gu;
const PATCHED = Symbol('starryDiscordUiPatched');

function stripDiscordEmoji(value) {
    if (typeof value !== 'string') return value;
    return value.replace(UNICODE_EMOJI, '')
        .replace(/[ \t]{2,}/g, ' ')
        .replace(/[ \t]+([,.;:!?])/g, '$1')
        .replace(/^[ \t]+|[ \t]+$/gm, '');
}
function getData(value) { return value && (value.data || value); }

function inferStarryEmojiKey(value, fallback = 'features') {
    const text = String(value || '').toLowerCase();
    const rules = [
        // Moderation actions: the most specific operation wins.
        [/\\buntimeout\\b/, 'untimeout'],
        [/\\btimeout\\b|\\btimed out\\b/, 'timeout'],
        [/\\bunmute\\b/, 'unmute'],
        [/\\bmute\\b/, 'mute'],
        [/\\bunban(?:ned)?\\b/, 'unban'],
        [/\\bban(?:ned)?\\b|\\bsoftban\\b|\\btempban\\b/, 'ban'],
        [/\\bkick(?:ed)?\\b/, 'kick'],
        [/\\bwarn(?:ed|ing)?\\b/, 'warn-user'],
        [/\\bunlock(?:ed)?\\b/, 'unlock'],
        [/\\blockdown\\b|\\blocked\\b|\\bpanic lock\\b/, 'lockdown'],
        [/\\banti.?nuke\\b|\\bsecurity\\b|\\bshield\\b|\\braid\\b|\\bnuke\\b/, 'security'],

        // Starry feature modules.
        [/\\bgiveaway\\b|\\bwinner\\b|\\breroll\\b/, 'giveaway'],
        [/\\bticket\\b|\\bsupport\\b|\\btranscript\\b/, 'ticket'],
        [/\\bconfession\\b|\\bwhisper\\b/, 'confession'],
        [/\\bbirthday\\b|\\bbirthdays\\b/, 'birthday'],
        [/\\bstarboard\\b|\\bshowcase\\b/, 'starboard'],
        [/\\bverification\\b|\\bverified\\b|\\bverify\\b|\\bcaptcha\\b/, 'verify'],
        [/\\blevel(?:ing)?\\b|\\brank\\b|\\bxp\\b/, 'leveling'],
        [/\\bautomod\\b|\\bauto.?mod\\b|\\banti.?spam\\b|\\banti.?link\\b|\\banti.?emoji\\b|\\bfilter\\b/, 'automod'],
        [/\\bdj\\b|\\bequalizer\\b|\\baudio filter\\b/, 'dj'],
        [/\\bmusic\\b|\\bqueue\\b|\\bplaying\\b|\\bplayback\\b|\\baudio\\b|\\bspotify\\b|\\btrack\\b|\\bsong\\b/, 'music'],
        [/\\bpremium\\b|\\bsubscription\\b|\\bperk\\b|\\bupgrade\\b/, 'premium'],
        [/\\bannouncement\\b|\\bnews\\b|\\bbroadcast\\b/, 'announcement'],
        [/\\bmanage.?user\\b|\\buser.?management\\b|\\bmember.?management\\b/, 'manage-user'],
        [/\\buser.?info\\b|\\buserinfo\\b|\\bmember.?info\\b|\\bavatar\\b|\\bprofile\\b|\\bwhois\\b|\\bhost\\b|\\bclaimer\\b|\\bsender\\b/, 'user-info'],
        [/\\bmanage.?roles\\b|\\brole.?panel\\b|\\brole.?manager\\b|\\brole\\b/, 'manage-roles'],
        [/\\bmanage.?server\\b|\\bserver.?info\\b|\\bguild.?info\\b|\\bchannel.?info\\b|\\bserver\\b|\\bguild\\b|\\bchannel\\b/, 'manage-server'],
        [/\\bmoderation\\b|\\bmod panel\\b|\\bmod action\\b|\\bmoderator\\b|\\bmod log\\b/, 'mod-action'],
        [/\\bcase\\b|\\blog\\b|\\baudit\\b/, 'logs'],
        [/\\breason\\b|\\bedit\\b|\\bnickname\\b|\\brename\\b/, 'edit'],
        [/\\bdelete\\b|\\bpurge\\b|\\bremove\\b/, 'delete'],
        [/\\breaction.?role\\b/, 'reaction-roles'],
        [/\\blink\\b|\\burl\\b|\\binvite\\b|\\bdashboard\\b|\\bportal\\b|\\bwebsite\\b/, 'link'],
        [/\\bmedia\\b|\\battachment\\b|\\bvideo\\b|\\bimage\\b|\\bbanner\\b/, 'media'],
        [/\\bai\\b|\\bartwork\\b|\\bgenerate\\b|\\bspark\\b|\\bneural\\b/, 'ai-features'],
        [/\\bmagic\\b|\\bsocial\\b|\\barcade\\b|\\bgame\\b/, 'magic'],
        [/\\bgift\\b|\\bnitro\\b|\\bboost\\b|\\beconomy\\b|\\bshop\\b|\\breward\\b|\\bvote\\b|\\bdonation\\b|\\bvanity\\b|\\bbooster\\b/, 'gift'],
        [/\\bhelp\\b|\\bcommand\\b|\\bcategory\\b|\\boverview\\b|\\bhome\\b|\\butility\\b/, 'help'],
        [/\\bfeatures?\\b|\\bmodules?\\b|\\bsystems?\\b|\\bmulti.?bot\\b/, 'features']
    ];
    const found = rules.find(function (entry) { return entry[0].test(text); });
    return found ? found[1] : fallback;
}

function emojiMentionToObject(token) {
    const match = /^<a?:([a-zA-Z0-9_]{2,32}):(\d{17,20})>$/.exec(String(token || ''));
    return match ? { id: match[2], name: match[1], animated: /^<a:/.test(token) } : undefined;
}
function keyForComponent(data, parentId = '') {
    const value = (String(data.custom_id || data.customId || parentId || '') + ' ' +
        String(data.label || data.placeholder || '')).toLowerCase();
    const rules = [
        [/unban/, 'unban'], [/unmute/, 'unmute'], [/untimeout/, 'untimeout'],
        [/ban/, 'ban'], [/kick/, 'kick'], [/mute/, 'mute'], [/timeout/, 'timeout'], [/warn/, 'warn-user'],
        [/unlock/, 'unlock'], [/lockdown|lock/, 'lockdown'], [/security|raid|nuke|shield|anti.?nuke/, 'security'],
        [/help_btn_music|music|queue|play|pause|resume|skip|stop|volume|shuffle|loop|seek|previous|next|spotify|audio|track/, 'music'],
        [/dj|equalizer|filter|sound/, 'dj'], [/giveaway|reroll|winner/, 'giveaway'],
        [/ticket|support|transcript/, 'ticket'], [/confession|whisper/, 'confession'],
        [/birthday|birth/, 'birthday'], [/starboard|showcase/, 'starboard'],
        [/verify|verification|captcha/, 'verify'], [/level|rank|xp/, 'leveling'],
        [/automod|anti.?spam|anti.?link|anti.?emoji/, 'automod'],
        [/help_btn_mod|moderation|modpanel|mod_panel|mod action/, 'mod-action'],
        [/logs?|audit/, 'logs'], [/manage.?user|user.?management|member.?management/, 'manage-user'],
        [/user.?info|userinfo|member.?info|avatar|profile|whois/, 'user-info'],
        [/manage.?roles|role/, 'manage-roles'], [/manage.?server|server.?info|guild.?info|channel.?info/, 'manage-server'],
        [/reason|edit|nickname|rename/, 'edit'], [/delete|purge|remove/, 'delete'],
        [/announcement|broadcast|news/, 'announcement'], [/premium|subscription|perk|upgrade/, 'premium'],
        [/help_btn_booster|booster|boost|economy|shop|gift|nitro|reward/, 'gift'],
        [/help_btn_util|utility|help|category|overview|home/, 'help'],
        [/help_btn_eco|economy|shop/, 'gift'], [/reaction.?role/, 'reaction-roles'],
        [/media|avatar|image|banner|attachment/, 'media'], [/ai|artwork|generate|spark/, 'ai-features'],
        [/magic|social|arcade|game/, 'magic'], [/link|dashboard|portal|invite|website/, 'link']
    ];
    const found = rules.find(function (entry) { return entry[0].test(value); });
    return found ? found[1] : inferStarryEmojiKey(value, 'features');
}

function setEmbedText(embed, data, field, value) {
    const setter = field === 'title' ? 'setTitle' : field === 'description' ? 'setDescription' : null;
    if (setter && typeof embed[setter] === 'function') embed[setter](value);
    else data[field] = value;
}

function sanitizeEmbed(embed, emojis) {
    if (!embed) return;
    const data = getData(embed);
    if (!data || typeof data !== 'object') return;
    const originalTitle = typeof data.title === 'string' ? data.title : '';
    const originalDescription = typeof data.description === 'string' ? data.description : '';
    // The main card icon comes from its title/description only. Field labels
    // are mapped independently below, so "Host" or "Duration" cannot override
    // a giveaway/music/security card's primary feature icon.
    const key = inferStarryEmojiKey(originalTitle, inferStarryEmojiKey(originalDescription));

    ['title', 'description'].forEach(function (field) {
        if (typeof data[field] === 'string') setEmbedText(embed, data, field, stripDiscordEmoji(data[field]));
    });
    if (Array.isArray(data.fields)) {
        data.fields = data.fields.map(function (field) {
            const originalName = field.name || '';
            const hadEmoji = UNICODE_EMOJI.test(originalName);
            UNICODE_EMOJI.lastIndex = 0;
            const name = stripDiscordEmoji(originalName);
            const fieldKey = inferStarryEmojiKey(name, key);
            const token = hadEmoji ? emojiToken(emojis, fieldKey) : '';
            return {
                ...field,
                name: (token && name ? token + ' ' : '') + name.slice(0, token ? 225 : 256),
                value: stripDiscordEmoji(field.value || '').slice(0, 1024)
            };
        });
    }
    if (data.author && data.author.name) data.author.name = stripDiscordEmoji(data.author.name).slice(0, 256);
    if (data.footer && data.footer.text) data.footer.text = stripDiscordEmoji(data.footer.text).slice(0, 2048);

    const title = typeof data.title === 'string' ? data.title : '';
    const token = emojiToken(emojis, key);
    if (token && title.trim() && !title.startsWith(token)) {
        setEmbedText(embed, data, 'title', (token + ' ' + title).slice(0, 256));
    } else if (token && !title.trim() && typeof data.description === 'string' && data.description.trim() &&
        !data.description.startsWith(token)) {
        setEmbedText(embed, data, 'description', (token + ' ' + data.description).slice(0, 4096));
    } else if (token && !title.trim() && !String(data.description || '').trim()) {
        setEmbedText(embed, data, 'title', token);
    }
}

function sanitizeComponents(components, emojis) {
    if (!Array.isArray(components)) return;
    for (const row of components) {
        const rowData = getData(row);
        const children = row && row.components || rowData && rowData.components || [];
        for (const component of children) {
            const data = getData(component);
            if (!data || typeof data !== 'object') continue;
            const isButton = data.type === 2 || typeof component.setEmoji === 'function';
            const isSelect = [3, 5, 6, 7, 8].includes(data.type) || Array.isArray(component.options) || Array.isArray(data.options);
            const key = keyForComponent(data, rowData && rowData.custom_id || '');
            if (typeof data.label === 'string') data.label = stripDiscordEmoji(data.label).slice(0, 80);
            if (typeof data.placeholder === 'string') data.placeholder = stripDiscordEmoji(data.placeholder).slice(0, 150);
            if (isButton) {
                const icon = emojiMentionToObject(emojiToken(emojis, key));
                if (icon && typeof component.setEmoji === 'function') component.setEmoji({ id: icon.id, name: icon.name });
                else if (icon) data.emoji = { id: icon.id, name: icon.name };
                else if (data.emoji) delete data.emoji;
            }
            const selectOptions = Array.isArray(component.options) ? component.options : data.options;
            if (isSelect && Array.isArray(selectOptions)) {
                for (const option of selectOptions) {
                    const optionData = getData(option);
                    if (!optionData) continue;
                    const categoryKeys = { music: 'music', mod: 'mod-action', booster: 'gift', util: 'help', social: 'magic', eco: 'gift', game: 'magic', sys: 'features', home: 'help' };
                    const optionValue = String(optionData.value || '').toLowerCase();
                    const optionKey = categoryKeys[optionValue] || inferStarryEmojiKey(String(optionData.value || '') + ' ' + String(optionData.label || ''), key);
                    const icon = emojiMentionToObject(emojiToken(emojis, optionKey));
                    if (icon && typeof option.setEmoji === 'function') option.setEmoji({ id: icon.id, name: icon.name });
                    else if (icon) optionData.emoji = { id: icon.id, name: icon.name };
                    else if (optionData.emoji) delete optionData.emoji;
                    if (typeof optionData.label === 'string') {
                        const cleanLabel = stripDiscordEmoji(optionData.label).slice(0, 100);
                        if (typeof option.setLabel === 'function') option.setLabel(cleanLabel);
                        else optionData.label = cleanLabel;
                    }
                    if (typeof optionData.description === 'string') {
                        const cleanDescription = stripDiscordEmoji(optionData.description).slice(0, 100);
                        if (typeof option.setDescription === 'function') option.setDescription(cleanDescription);
                        else optionData.description = cleanDescription;
                    }
                }
            }
        }
    }
}

async function sanitizeStarryPayload(payload, guild = null) {
    if (!payload || typeof payload !== 'object') return payload;
    const hasUi = (Array.isArray(payload.embeds) && payload.embeds.length > 0) ||
        (Array.isArray(payload.components) && payload.components.length > 0);
    const emojis = guild && hasUi ? await ensureModerationEmojis(guild) : Object.freeze({});
    if (Array.isArray(payload.embeds)) {
        for (const embed of payload.embeds) sanitizeEmbed(embed, emojis);
    }
    if (Array.isArray(payload.components)) sanitizeComponents(payload.components, emojis);
    return payload;
}

function wrapMethod(target, methodName, getGuild, payloadIndex = 0) {
    if (!target || typeof target[methodName] !== 'function' || target[methodName][PATCHED]) return;
    const original = target[methodName].bind(target);
    const wrapped = async function (...args) {
        if (args.length > payloadIndex) args[payloadIndex] = await sanitizeStarryPayload(args[payloadIndex], getGuild());
        return original(...args);
    };
    Object.defineProperty(wrapped, PATCHED, { value: true });
    try {
        Object.defineProperty(target, methodName, { configurable: true, writable: true, value: wrapped });
    } catch (_) {
        try { target[methodName] = wrapped; } catch (_) {}
    }
}
function patchFetchManager(manager, patchResult) {
    if (!manager || typeof manager.fetch !== 'function' || manager.fetch[PATCHED]) return;
    const original = manager.fetch.bind(manager);
    const wrapped = async function (...args) {
        const result = await original(...args);
        patchResult(result);
        return result;
    };
    Object.defineProperty(wrapped, PATCHED, { value: true });
    try {
        Object.defineProperty(manager, 'fetch', { configurable: true, writable: true, value: wrapped });
    } catch (_) {
        try { manager.fetch = wrapped; } catch (_) {}
    }
}
function patchChannelManager(manager) {
    patchFetchManager(manager, function (result) {
        if (result && typeof result.send === 'function') patchChannel(result);
        else if (result && typeof result.values === 'function') {
            for (const channel of result.values()) patchChannel(channel);
        }
    });
}
function patchMessageManager(manager, guild) {
    wrapMethod(manager, 'edit', function () { return guild; }, 1);
    patchFetchManager(manager, function (result) {
        if (result && result.channel) patchMessage(result);
        else if (result && typeof result.values === 'function') {
            for (const message of result.values()) patchMessage(message);
        }
    });
}
function patchChannel(channel) {
    if (!channel) return;
    const guild = channel.guild || channel.parent && channel.parent.guild || null;
    if (guild) void ensureModerationEmojis(guild);
    wrapMethod(channel, 'send', function () { return guild; });
    patchMessageManager(channel.messages, guild);
    patchChannelManager(channel.threads);
    const threads = channel.threads && channel.threads.cache;
    if (threads && typeof threads.values === 'function') {
        for (const thread of threads.values()) patchChannel(thread);
    }
}
function patchMessage(message) {
    if (!message) return;
    const guild = message.guild || message.channel && message.channel.guild || null;
    patchChannel(message.channel);
    wrapMethod(message, 'reply', function () { return guild; });
    wrapMethod(message, 'edit', function () { return guild; });
}
function patchInteraction(interaction) {
    if (!interaction) return;
    const guild = interaction.guild || interaction.channel && interaction.channel.guild || null;
    patchChannel(interaction.channel);
    patchMessage(interaction.message);
    for (const method of ['reply', 'editReply', 'followUp', 'update']) {
        wrapMethod(interaction, method, function () { return guild; });
    }
}
function patchGuildChannels(guild) {
    if (guild && guild.channels) patchChannelManager(guild.channels);
    const channels = guild && guild.channels && guild.channels.cache;
    if (channels && typeof channels.values === 'function') {
        for (const channel of channels.values()) patchChannel(channel);
    }
}
function installStarryDiscordUi(client) {
    if (!client || client.__starryDiscordUiInstalled) return;
    client.__starryDiscordUiInstalled = true;
    patchChannelManager(client.channels);
    for (const channel of client.channels && client.channels.cache && client.channels.cache.values() || []) patchChannel(channel);
    for (const guild of client.guilds && client.guilds.cache && client.guilds.cache.values() || []) patchGuildChannels(guild);
    if (typeof client.prependListener !== 'function') return;
    const Events = require('discord.js').Events;
    client.prependListener(Events.MessageCreate, function (message) { patchMessage(message); });
    client.prependListener(Events.InteractionCreate, function (interaction) { patchInteraction(interaction); });
    client.prependListener(Events.ChannelCreate, function (channel) { patchChannel(channel); });
    client.prependListener(Events.ThreadCreate, function (thread) { patchChannel(thread); });
    client.prependListener(Events.GuildCreate, function (guild) { patchGuildChannels(guild); });
    client.prependListener(Events.ClientReady, function () {
        for (const channel of client.channels && client.channels.cache && client.channels.cache.values() || []) patchChannel(channel);
        for (const guild of client.guilds && client.guilds.cache && client.guilds.cache.values() || []) patchGuildChannels(guild);
    });
}

module.exports = {
    stripDiscordEmoji,
    inferStarryEmojiKey,
    emojiMentionToObject,
    sanitizeStarryPayload,
    installStarryDiscordUi
};

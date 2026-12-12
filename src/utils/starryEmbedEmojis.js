'use strict';

const { getCachedModerationEmojis, ensureModerationEmojis, emojiToken } = require('./moderationEmojis');

const PATCHED_CHANNELS = new WeakSet();
const PATCHED_MESSAGES = new WeakSet();
const PATCHED_INTERACTIONS = new WeakSet();
const PATCHED_CLIENTS = new WeakSet();

function stripUnicodeEmoji(value) {
    if (typeof value !== 'string') return value;
    return value
        .replace(/(?:[#*0-9]\\uFE0F?\\u20E3)/gu, '')
        .replace(/[\\p{Extended_Pictographic}\\p{Emoji_Modifier}\\uFE0F\\u200D\\u20E3]/gu, '')
        .replace(/[ \\t]{2,}/g, ' ')
        .replace(/ *\\n */g, '\\n')
        .replace(/^[ \\t]+|[ \\t]+$/gm, '');
}

function inferStarryEmojiKey(value, fallback = 'features') {
    const text = String(value || '').toLowerCase();
    const rules = [
        [/help|command|category|overview|home/, 'help'],
        [/music|queue|playing|audio|spotify|track|playback/, 'music'],
        [/dj|equalizer|filter|sound/, 'dj'],
        [/giveaway|reroll|winner/, 'giveaway'],
        [/ticket|support|transcript/, 'ticket'],
        [/confession|whisper/, 'confession'],
        [/birthday|birth/, 'birthday'],
        [/starboard|showcase/, 'starboard'],
        [/verif|captcha/, 'verify'],
        [/level|rank|xp/, 'leveling'],
        [/automod|anti.?spam|anti.?link|anti.?emoji/, 'automod'],
        [/security|lockdown|raid|nuke|shield/, 'security'],
        [/log|case|moderation|ban|kick|warn|timeout|mute|unban/, 'mod-action'],
        [/user.?info|userinfo|member.?info|avatar|profile|whois/, 'user-info'],
        [/manage.?roles|role.?panel|role.?manager/, 'manage-roles'],
        [/manage.?server|server.?info|guild.?info/, 'manage-server'],
        [/announcement|news|broadcast/, 'announcement'],
        [/premium|subscription|perk|upgrade/, 'premium'],
        [/gift|nitro|donat|vote|booster|boost/, 'gift'],
        [/link|dashboard|portal|website|invite/, 'link'],
        [/media|image|avatar|banner|attachment/, 'media'],
        [/ai|artwork|generate|spark|magic/, 'magic'],
        [/delete|purge|remove/, 'delete'],
        [/edit|rename|reason|nickname/, 'edit']
    ];
    return rules.find(([pattern]) => pattern.test(text))?.[1] || fallback;
}

function starryButtonEmoji(emojis, key) {
    const token = emojiToken(emojis, key || 'features');
    const match = /^<a?:([a-zA-Z0-9_]{2,32}):(\\d{17,20})>$/.exec(token);
    return match ? { id: match[2], name: match[1] } : undefined;
}

function setEmbedText(embed, field, value) {
    if (typeof value !== 'string') return;
    if (typeof embed[field] === 'function') embed[field](value);
    else {
        const data = embed.data || embed;
        data[field === 'setTitle' ? 'title' : field === 'setDescription' ? 'description' : field] = value;
    }
}

function sanitizeEmbed(embed, guild) {
    if (!embed || typeof embed !== 'object') return embed;
    const data = embed.data || embed;
    const originalTitle = typeof data.title === 'string' ? data.title : '';
    const originalDescription = typeof data.description === 'string' ? data.description : '';
    const key = inferStarryEmojiKey(originalTitle + ' ' + originalDescription + ' ' + (data.author?.name || ''));

    if (typeof data.title === 'string') setEmbedText(embed, 'setTitle', stripUnicodeEmoji(data.title).slice(0, 256));
    if (typeof data.description === 'string') setEmbedText(embed, 'setDescription', stripUnicodeEmoji(data.description).slice(0, 4096));

    if (Array.isArray(data.fields)) {
        data.fields = data.fields.map(field => ({
            ...field,
            name: stripUnicodeEmoji(field.name || '').slice(0, 256),
            value: stripUnicodeEmoji(field.value || '').slice(0, 1024)
        }));
    }
    if (data.author?.name) data.author.name = stripUnicodeEmoji(data.author.name).slice(0, 256);
    if (data.footer?.text) data.footer.text = stripUnicodeEmoji(data.footer.text).slice(0, 2048);

    if (guild) {
        const emojis = getCachedModerationEmojis(guild);
        const token = emojiToken(emojis, key);
        if (token) {
            const currentData = embed.data || embed;
            if (typeof currentData.title === 'string' && currentData.title.trim()) {
                if (!currentData.title.startsWith(token)) setEmbedText(embed, 'setTitle', `${token} ${currentData.title}`.slice(0, 256));
            } else if (typeof currentData.description === 'string' && currentData.description.trim()) {
                if (!currentData.description.startsWith(token)) setEmbedText(embed, 'setDescription', `${token} ${currentData.description}`.slice(0, 4096));
            } else {
                setEmbedText(embed, 'setTitle', token);
            }
        }
    }
    return embed;
}

function componentKey(component, parentKey = 'features') {
    const data = component?.data || component || {};
    const text = [data.custom_id, data.label, data.placeholder, data.value, data.description].filter(Boolean).join(' ');
    if (/help_btn_music|\\bmusic\\b|\\bplay\\b|\\bqueue\\b/i.test(text)) return 'music';
    if (/help_btn_mod|moderation|\\bmod\\b|\\bban\\b|\\bkick\\b|\\bwarn\\b/i.test(text)) return 'mod-action';
    if (/help_btn_booster|booster|boost|premium|gift/i.test(text)) return /premium/i.test(text) ? 'premium' : 'gift';
    if (/help_btn_util|utility|help|category|home/i.test(text)) return 'help';
    if (/economy|wallet|shop|coin|credit/i.test(text)) return 'gift';
    if (/ticket|support/i.test(text)) return 'ticket';
    if (/giveaway|reroll/i.test(text)) return 'giveaway';
    if (/confession|whisper/i.test(text)) return 'confession';
    if (/birthday/i.test(text)) return 'birthday';
    if (/reaction.?role|role.?menu/i.test(text)) return 'reaction-roles';
    if (/level|rank|xp/i.test(text)) return 'leveling';
    if (/verif|captcha/i.test(text)) return 'verify';
    if (/automod/i.test(text)) return 'automod';
    if (/lockdown|lock|secure|raid|nuke/i.test(text)) return 'lockdown';
    if (/dj|equalizer/i.test(text)) return 'dj';
    if (/media|image|avatar|banner/i.test(text)) return 'media';
    if (/link|dashboard|portal/i.test(text)) return 'link';
    if (/announcement|news/i.test(text)) return 'announcement';
    return parentKey || 'features';
}

function sanitizeComponent(component, emojis, parentKey = 'features') {
    if (!component || typeof component !== 'object') return;
    const data = component.data || component;
    const type = data.type;
    const isButton = type === 2 || typeof component.setEmoji === 'function';
    const isSelect = type === 3 || [5, 6, 7, 8].includes(type) || Array.isArray(data.options);
    const key = componentKey(component, parentKey);

    if (typeof data.label === 'string') {
        const label = stripUnicodeEmoji(data.label).slice(0, 80);
        if (typeof component.setLabel === 'function') component.setLabel(label);
        else data.label = label;
    }
    if (typeof data.placeholder === 'string') data.placeholder = stripUnicodeEmoji(data.placeholder).slice(0, 150);

    if (isButton) {
        const icon = starryButtonEmoji(emojis, key);
        if (icon) {
            if (typeof component.setEmoji === 'function') component.setEmoji(icon);
            else data.emoji = icon;
        } else if (data.emoji && !data.emoji.id) {
            delete data.emoji;
        }
    }

    if (isSelect && Array.isArray(data.options)) {
        for (const option of data.options) {
            if (typeof option.label === 'string') option.label = stripUnicodeEmoji(option.label).slice(0, 100);
            if (typeof option.description === 'string') option.description = stripUnicodeEmoji(option.description).slice(0, 100);
            const optionKey = componentKey(option, key);
            const icon = starryButtonEmoji(emojis, optionKey);
            if (icon) option.emoji = icon;
            else if (option.emoji && !option.emoji.id) delete option.emoji;
        }
    }
}

function prepareStarryPayload(payload, guild) {
    if (payload == null || !guild || typeof payload !== 'object') return payload;
    const output = payload;
    const data = output.data || output;

    if (Array.isArray(data.embeds)) {
        for (const embed of data.embeds) sanitizeEmbed(embed, guild);
    } else if (data.embeds && typeof data.embeds === 'object') {
        sanitizeEmbed(data.embeds, guild);
    }

    if (Array.isArray(data.components)) {
        const emojis = getCachedModerationEmojis(guild);
        for (const row of data.components) {
            const rowData = row?.data || row || {};
            for (const component of row?.components || rowData.components || []) {
                sanitizeComponent(component, emojis, componentKey(row));
            }
        }
    }
    return payload;
}

function wrapPayloadMethod(target, methodName, guild, onResult) {
    if (!target || typeof target[methodName] !== 'function') return;
    const original = target[methodName];
    if (original.__starryEmojiWrapped) return;
    const wrapped = function (payload, ...args) {
        const transformed = prepareStarryPayload(payload, guild);
        const result = original.call(this, transformed, ...args);
        return result && typeof result.then === 'function'
            ? result.then(value => onResult ? onResult(value) : value)
            : (onResult ? onResult(result) : result);
    };
    Object.defineProperty(wrapped, '__starryEmojiWrapped', { value: true });
    target[methodName] = wrapped;
}

function installMessageEmojiPolicy(message) {
    if (!message || PATCHED_MESSAGES.has(message)) return;
    PATCHED_MESSAGES.add(message);
    wrapPayloadMethod(message, 'edit', message.guild, value => {
        installMessageEmojiPolicy(value);
        return value;
    });
}

function installChannelEmojiPolicy(channel) {
    if (!channel || PATCHED_CHANNELS.has(channel)) return;
    PATCHED_CHANNELS.add(channel);
    const guild = channel.guild || null;
    if (guild) void ensureModerationEmojis(guild);
    wrapPayloadMethod(channel, 'send', guild, value => {
        installMessageEmojiPolicy(value);
        return value;
    });
}

function installGuildEmojiPolicy(guild) {
    if (!guild) return;
    void ensureModerationEmojis(guild);
    for (const channel of guild.channels?.cache?.values?.() || []) installChannelEmojiPolicy(channel);
}

function installInteractionEmojiPolicy(interaction) {
    if (!interaction || PATCHED_INTERACTIONS.has(interaction)) return;
    PATCHED_INTERACTIONS.add(interaction);
    const guild = interaction.guild || interaction.message?.guild || null;
    if (guild) installGuildEmojiPolicy(guild);
    if (interaction.channel) installChannelEmojiPolicy(interaction.channel);
    if (interaction.message) installMessageEmojiPolicy(interaction.message);

    for (const methodName of ['reply', 'editReply', 'followUp', 'update']) {
        wrapPayloadMethod(interaction, methodName, guild, value => {
            const message = value?.resource?.message || value?.message || (typeof value?.edit === 'function' ? value : null);
            if (message) installMessageEmojiPolicy(message);
            return value;
        });
    }
}

function installClientEmojiPolicy(client) {
    if (!client || PATCHED_CLIENTS.has(client)) return;
    PATCHED_CLIENTS.add(client);
    const patchAll = () => {
        for (const guild of client.guilds?.cache?.values?.() || []) installGuildEmojiPolicy(guild);
        for (const channel of client.channels?.cache?.values?.() || []) installChannelEmojiPolicy(channel);
    };
    patchAll();
    client.on?.('ready', patchAll);
    client.on?.('guildCreate', installGuildEmojiPolicy);
    client.on?.('channelCreate', installChannelEmojiPolicy);
}

module.exports = {
    stripUnicodeEmoji,
    inferStarryEmojiKey,
    starryButtonEmoji,
    sanitizeEmbed,
    sanitizeComponent,
    prepareStarryPayload,
    installMessageEmojiPolicy,
    installChannelEmojiPolicy,
    installGuildEmojiPolicy,
    installInteractionEmojiPolicy,
    installClientEmojiPolicy,
    decorateStarryEmbed: sanitizeEmbed
};

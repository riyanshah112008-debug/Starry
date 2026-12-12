'use strict';

const { ensureModerationEmojis, emojiToken } = require('./moderationEmojis');

/**
 * Add a server-owned Starry feature icon to an embed's visible title.
 * Never place custom emoji mentions in author headers: Discord may render
 * their numeric IDs as literal text in that location.
 */
async function decorateStarryEmbed(embed, guild, key) {
    if (!embed || !guild) return embed;
    const emojis = await ensureModerationEmojis(guild);
    const token = emojiToken(emojis, key);
    if (!token) return embed;

    const data = embed.data || {};
    if (typeof data.title === 'string' && data.title.trim()) {
        if (!data.title.startsWith(token)) {
            embed.setTitle(`${token} ${data.title}`.slice(0, 256));
        }
        return embed;
    }

    if (typeof data.description === 'string' && data.description.trim() && !data.description.startsWith(token)) {
        embed.setDescription(`${token} ${data.description}`.slice(0, 4096));
    }
    return embed;
}

module.exports = { decorateStarryEmbed };

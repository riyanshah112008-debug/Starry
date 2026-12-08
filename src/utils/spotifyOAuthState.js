'use strict';

const crypto = require('node:crypto');

const SPOTIFY_STATE_PATTERN = /^[a-f0-9]{64}$/;
const DISCORD_USER_ID_PATTERN = /^\d{17,20}$/;
const SPOTIFY_STATE_TTL_MS = 10 * 60 * 1000;

function hashSpotifyOAuthState(state) {
    return crypto.createHash('sha256').update(String(state)).digest('hex');
}

async function issueSpotifyOAuthState(userId, {
    model,
    now = Date.now()
} = {}) {
    if (typeof userId !== 'string' || !DISCORD_USER_ID_PATTERN.test(userId)) {
        throw new TypeError('A valid Discord user ID is required for Spotify account linking.');
    }
    if (!model || typeof model.create !== 'function') {
        throw new TypeError('Spotify OAuth state storage is required.');
    }

    const state = crypto.randomBytes(32).toString('hex');
    if (typeof model.createIndexes === 'function') await model.createIndexes();
    else if (typeof model.init === 'function') await model.init();

    await model.create({
        stateHash: hashSpotifyOAuthState(state),
        userId,
        expiresAt: new Date(now + SPOTIFY_STATE_TTL_MS)
    });
    return state;
}

async function consumeSpotifyOAuthState(state, {
    model,
    now = new Date()
} = {}) {
    if (typeof state !== 'string' || !SPOTIFY_STATE_PATTERN.test(state)) return null;
    if (!model || typeof model.findOneAndDelete !== 'function') {
        throw new TypeError('Spotify OAuth state storage is required.');
    }

    const entry = await model.findOneAndDelete({
        stateHash: hashSpotifyOAuthState(state),
        expiresAt: { $gt: now }
    }).lean();

    if (!entry || typeof entry.userId !== 'string' || !DISCORD_USER_ID_PATTERN.test(entry.userId)) {
        return null;
    }
    return { userId: entry.userId };
}

module.exports = {
    SPOTIFY_STATE_PATTERN,
    DISCORD_USER_ID_PATTERN,
    SPOTIFY_STATE_TTL_MS,
    hashSpotifyOAuthState,
    issueSpotifyOAuthState,
    consumeSpotifyOAuthState
};

'use strict';

const crypto = require('node:crypto');

function getSpotifyTokenEncryptionKey(env = process.env) {
    const secret = env.SPOTIFY_TOKEN_ENCRYPTION_KEY || env.SESSION_ENCRYPTION_KEY;
    if (typeof secret !== 'string' || Buffer.byteLength(secret, 'utf8') < 32) {
        throw new Error('Spotify token encryption is not configured. Set SPOTIFY_TOKEN_ENCRYPTION_KEY or SESSION_ENCRYPTION_KEY in Render.');
    }
    return crypto.createHash('sha256')
        .update('starry-spotify-token-aes-256-gcm-v1:' + secret)
        .digest();
}

function encryptSpotifyToken(value, env = process.env) {
    if (typeof value !== 'string' || !value) return null;
    const iv = crypto.randomBytes(12);
    const cipher = crypto.createCipheriv('aes-256-gcm', getSpotifyTokenEncryptionKey(env), iv);
    const ciphertext = Buffer.concat([cipher.update(value, 'utf8'), cipher.final()]);
    return ['v1', iv.toString('hex'), cipher.getAuthTag().toString('hex'), ciphertext.toString('hex')].join(':');
}

function decryptSpotifyToken(value, env = process.env) {
    if (!value || typeof value !== 'string') return '';
    const parts = value.split(':');
    const hexEven = (candidate) => /^[a-f0-9]+$/i.test(candidate) && candidate.length % 2 === 0;
    if (parts.length !== 4 || parts[0] !== 'v1' ||
        !/^[a-f0-9]{24}$/i.test(parts[1]) ||
        !/^[a-f0-9]{32}$/i.test(parts[2]) ||
        !hexEven(parts[3])) {
        throw new Error('Stored Spotify token has an invalid encrypted format.');
    }
    // authTagLength pins GCM to the exact tag size produced by encryptSpotifyToken,
    // so truncated or oversized tags fail authentication deterministically.
    const decipher = crypto.createDecipheriv('aes-256-gcm', getSpotifyTokenEncryptionKey(env), Buffer.from(parts[1], 'hex'), { authTagLength: 16 });
    decipher.setAuthTag(Buffer.from(parts[2], 'hex'));
    return Buffer.concat([
        decipher.update(Buffer.from(parts[3], 'hex')),
        decipher.final()
    ]).toString('utf8');
}

module.exports = {
    getSpotifyTokenEncryptionKey,
    encryptSpotifyToken,
    decryptSpotifyToken
};

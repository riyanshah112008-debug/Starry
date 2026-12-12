'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {
    getSpotifyTokenEncryptionKey,
    encryptSpotifyToken,
    decryptSpotifyToken
} = require('../src/utils/spotifyTokenCrypto');

const env = { SPOTIFY_TOKEN_ENCRYPTION_KEY: 'a-long-test-secret-value-for-starrry' };

test('Spotify tokens are encrypted with authenticated AES-256-GCM payloads', () => {
    const token = 'spotify-secret-access-token';
    const encrypted = encryptSpotifyToken(token, env);
    assert.match(encrypted, /^v1:/);
    assert.doesNotMatch(encrypted, /spotify-secret-access-token/);
    assert.equal(decryptSpotifyToken(encrypted, env), token);
});

test('Spotify token encryption uses domain-separated keys', () => {
    const spotifyKey = getSpotifyTokenEncryptionKey(env);
    const sessionKey = require('node:crypto').createHash('sha256')
        .update('starry-discord-oauth-v1:' + env.SPOTIFY_TOKEN_ENCRYPTION_KEY)
        .digest();
    assert.notDeepEqual(spotifyKey, sessionKey);
});

test('Spotify token decryption rejects tampering and invalid encodings', () => {
    const encrypted = encryptSpotifyToken('refresh-token', env);
    const parts = encrypted.split(':');
    parts[3] = (parts[3].startsWith('00') ? '01' : '00') + parts[3].slice(2);
    assert.throws(() => decryptSpotifyToken(parts.join(':'), env));
    assert.throws(() => decryptSpotifyToken('not-a-valid-token', env));
});

test('Spotify token encryption fails closed without an encryption secret', () => {
    assert.throws(() => encryptSpotifyToken('token', {}), /not configured/);
    assert.equal(decryptSpotifyToken(null, {}), '');
});

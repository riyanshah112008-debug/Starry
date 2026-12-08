'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {
    SPOTIFY_STATE_TTL_MS,
    hashSpotifyOAuthState,
    issueSpotifyOAuthState,
    consumeSpotifyOAuthState
} = require('../src/utils/spotifyOAuthState');

function fakeStateModel() {
    const records = new Map();
    return {
        records,
        async createIndexes() {},
        async create(entry) {
            if (records.has(entry.stateHash)) {
                const error = new Error('duplicate state');
                error.code = 11000;
                throw error;
            }
            records.set(entry.stateHash, { ...entry });
            return entry;
        },
        findOneAndDelete(query) {
            return {
                lean: async () => {
                    const record = records.get(query.stateHash);
                    if (!record || record.expiresAt <= query.expiresAt.$gt) return null;
                    records.delete(query.stateHash);
                    return record;
                }
            };
        }
    };
}

test('Spotify OAuth state is random, hashed at rest and expires after ten minutes', async () => {
    const model = fakeStateModel();
    const state = await issueSpotifyOAuthState('123456789012345678', { model, now: 1000 });
    assert.match(state, /^[a-f0-9]{64}$/);
    assert.notEqual(state, '123456789012345678');
    assert.equal(model.records.size, 1);
    const [hash, record] = [...model.records.entries()][0];
    assert.equal(hash, hashSpotifyOAuthState(state));
    assert.notEqual(record.stateHash, state);
    assert.equal(record.userId, '123456789012345678');
    assert.equal(record.expiresAt.getTime(), 1000 + SPOTIFY_STATE_TTL_MS);
});

test('Spotify OAuth state can be consumed once and returns only its bound user', async () => {
    const model = fakeStateModel();
    const userId = '123456789012345678';
    const state = await issueSpotifyOAuthState(userId, { model, now: 10_000 });
    assert.deepEqual(await consumeSpotifyOAuthState(state, {
        model,
        now: new Date(10_001)
    }), { userId });
    assert.equal(await consumeSpotifyOAuthState(state, { model, now: new Date(10_002) }), null);
});

test('Spotify OAuth state rejects invalid, expired, and unrecognized values', async () => {
    const model = fakeStateModel();
    assert.equal(await consumeSpotifyOAuthState('invalid-state', { model }), null);
    assert.equal(await consumeSpotifyOAuthState('f'.repeat(64), { model }), null);
    const state = await issueSpotifyOAuthState('123456789012345678', { model, now: 0 });
    assert.equal(await consumeSpotifyOAuthState(state, {
        model,
        now: new Date(SPOTIFY_STATE_TTL_MS + 1)
    }), null);
});

test('Spotify OAuth state issuer requires a valid Discord identity and persistent store', async () => {
    await assert.rejects(() => issueSpotifyOAuthState('../attacker', { model: fakeStateModel() }), /valid Discord user ID/);
    await assert.rejects(() => issueSpotifyOAuthState('123456789012345678', {}), /storage is required/);
});

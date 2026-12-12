'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');

const { computeRemovedRoles } = require('../src/modules/roleRestoreTracker');
const { resolveTargetId, resolveSubcommand } = require('../src/commands/moderation/restore-roles');

function roleCacheLike(entries, guildId) {
    const cache = new Map(entries.map(role => [role.id, role]));
    cache.has = key => Map.prototype.has.call(cache, key);
    cache.filter = fn => {
        const matches = [];
        for (const role of cache.values()) {
            if (fn(role)) matches.push(role);
        }
        return matches;
    };
    return cache;
}

function makeRole(id, name, guildId) {
    return { id, name, guild: { id: guildId } };
}

test('computeRemovedRoles captures roles the member no longer has', () => {
    const guildId = '123';
    const oldRoles = roleCacheLike([makeRole('r1', 'Member', guildId), makeRole('r2', 'VIP', guildId)], guildId);
    const newRoles = roleCacheLike([makeRole('r1', 'Member', guildId)], guildId);

    const removed = computeRemovedRoles(oldRoles, newRoles);
    assert.deepEqual(removed, [{ roleId: 'r2', roleName: 'VIP' }]);
});

test('computeRemovedRoles never tracks @everyone or kept roles', () => {
    const guildId = '123';
    const oldRoles = roleCacheLike([
        makeRole(guildId, '@everyone', guildId),
        makeRole('r1', 'Member', guildId),
        makeRole('r2', 'VIP', guildId)
    ], guildId);
    const newRoles = roleCacheLike([
        makeRole(guildId, '@everyone', guildId),
        makeRole('r2', 'VIP', guildId)
    ], guildId);

    const removed = computeRemovedRoles(oldRoles, newRoles);
    assert.deepEqual(removed, [{ roleId: 'r1', roleName: 'Member' }]);
});

test('computeRemovedRoles tolerates missing or malformed caches', () => {
    assert.deepEqual(computeRemovedRoles(null, null), []);
    assert.deepEqual(computeRemovedRoles(undefined, new Map()), []);
    assert.deepEqual(computeRemovedRoles(new Map(), null), []);
});

test('computeRemovedRoles returns an empty list when nothing was removed', () => {
    const guildId = '123';
    const roles = roleCacheLike([makeRole('r1', 'Member', guildId)], guildId);
    assert.deepEqual(computeRemovedRoles(roles, roles), []);
});

test('the restore-roles slash command registers both subcommands', () => {
    const command = require('../src/commands/moderation/restore-roles');
    assert.equal(command.name, 'restore-roles');
    assert.equal(typeof command.execute, 'function');

    const json = command.data.toJSON();
    assert.equal(json.name, 'restore-roles');
    const subs = json.options.filter(option => option.type === 1).map(option => option.name);
    assert.deepEqual(subs.sort(), ['history', 'restore']);
    assert.ok(json.default_member_permissions, 'command must be gated to Manage Roles');
});

test('RemovedRoleLog model is registered with the expected fields', async () => {
    const RemovedRoleLog = require('../src/models/RemovedRoleLog');
    assert.equal(RemovedRoleLog.modelName, 'RemovedRoleLog');
    const paths = RemovedRoleLog.schema.paths;
    for (const key of ['guildId', 'userId', 'roles', 'removedBy', 'removedAt', 'restored', 'restoredAt', 'restoredBy']) {
        assert.ok(paths[key], `schema must define ${key}`);
    }
    assert.equal(typeof RemovedRoleLog.logRemoval, 'function');
});


test('restore-roles resolves direct prefix mentions and raw IDs without a subcommand', async () => {
    const rawId = '123456789012345678';
    const mentionedUser = { id: rawId };
    const makeContext = args => ({
        isSlash: false,
        args,
        message: { mentions: { members: { first: () => null }, users: { first: () => mentionedUser } } }
    });

    const mentionContext = makeContext(['<@123456789012345678>', 'reason']);
    assert.equal(resolveSubcommand(mentionContext), 'restore');
    assert.equal(await resolveTargetId(mentionContext, 'restore'), rawId);

    const idContext = makeContext(['123456789012345678', 'reason']);
    assert.equal(await resolveTargetId(idContext, 'restore'), rawId);
});

test('restore-roles skips only an explicit restore/history prefix subcommand', async () => {
    const id = '234567890123456789';
    const mention = { id };
    const ctx = {
        isSlash: false,
        args: ['history', '<@234567890123456789>'],
        message: { mentions: { members: { first: () => null }, users: { first: () => mention } } }
    };
    assert.equal(resolveSubcommand(ctx), 'history');
    assert.equal(await resolveTargetId(ctx, 'history'), id);

    ctx.args = ['restore', '234567890123456789'];
    assert.equal(resolveSubcommand(ctx), 'restore');
    assert.equal(await resolveTargetId(ctx, 'restore'), id);
});

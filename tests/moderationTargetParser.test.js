'use strict';

const assert = require('node:assert/strict');
const { parseTargetUserId } = require('../src/commands/bundles/moderationCommands');

const id = '123456789012345678';
assert.equal(parseTargetUserId(id), id);
assert.equal(parseTargetUserId(`<@${id}>`), id);
assert.equal(parseTargetUserId(`<@!${id}>`), id);
assert.equal(parseTargetUserId('not-a-user-id'), null);
assert.equal(parseTargetUserId('12345'), null);
assert.equal(parseTargetUserId(`<@${id}>garbage`), null);

console.log('Prefix moderation mention and ID parser tests passed.');

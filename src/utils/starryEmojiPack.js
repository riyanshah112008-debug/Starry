'use strict';

const zlib = require('node:zlib');

const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
const EOCD_SIGNATURE = 101010256;
const CENTRAL_SIGNATURE = 33639248;
const LOCAL_SIGNATURE = 67324752;
const MAX_ARCHIVE_BYTES = 2 * 1024 * 1024;
const MAX_ZIP_ENTRIES = 64;
const MAX_ICON_BYTES = 256 * 1024;

const PACK_ICON_NAMES = Object.freeze([
    'ban', 'kick', 'unban', 'mute', 'unmute', 'warn', 'timeout', 'untimeout',
    'mod-action', 'manage-user', 'manage-roles', 'manage-server', 'lockdown',
    'unlock', 'delete', 'edit', 'verify', 'security', 'logs', 'announcement',
    'giveaway', 'starboard', 'birthday', 'confession', 'ticket', 'premium',
    'music', 'dj', 'reaction-roles', 'leveling', 'automod', 'ai-features',
    'features', 'user-info', 'help', 'warn-user', 'link', 'media', 'gift', 'magic'
]);
const EXPECTED_FILES = new Set(PACK_ICON_NAMES.map(name => `starry_emojis/starry_${name.replace(/-/g, '_')}.png`));

function findEndOfCentralDirectory(zip) {
    const minimum = Math.max(0, zip.length - 22 - 0xffff);
    for (let offset = zip.length - 22; offset >= minimum; offset -= 1) {
        if (offset + 22 > zip.length || zip.readUInt32LE(offset) !== EOCD_SIGNATURE) continue;
        const commentLength = zip.readUInt16LE(offset + 20);
        if (offset + 22 + commentLength === zip.length) return offset;
    }
    throw new Error('ZIP end-of-central-directory record was not found');
}

function crc32(buffer) {
    let crc = 0xffffffff;
    for (const byte of buffer) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit += 1) {
            crc = (crc >>> 1) ^ ((crc & 1) ? 3988292384 : 0);
        }
    }
    return (crc ^ 0xffffffff) >>> 0;
}

function decodeZipEntry(zip, entry, centralOffset) {
    const { name, localOffset, compressedSize, uncompressedSize, method, flags, crc } = entry;
    if (flags & 0x0001) throw new Error(`Encrypted ZIP entries are not supported: ${name}`);
    if (uncompressedSize > MAX_ICON_BYTES || compressedSize > MAX_ICON_BYTES) {
        throw new Error(`Emoji asset exceeds the allowed size: ${name}`);
    }
    if (localOffset < 0 || localOffset + 30 > centralOffset || zip.readUInt32LE(localOffset) !== LOCAL_SIGNATURE) {
        throw new Error(`Invalid local ZIP header for ${name}`);
    }

    const localFlags = zip.readUInt16LE(localOffset + 6);
    const localMethod = zip.readUInt16LE(localOffset + 8);
    const localNameLength = zip.readUInt16LE(localOffset + 26);
    const localExtraLength = zip.readUInt16LE(localOffset + 28);
    const localNameStart = localOffset + 30;
    const localNameEnd = localNameStart + localNameLength;
    const dataOffset = localNameEnd + localExtraLength;
    const dataEnd = dataOffset + compressedSize;

    if (localNameEnd > centralOffset || dataOffset > centralOffset || dataEnd > centralOffset) {
        throw new Error(`Truncated ZIP data for ${name}`);
    }
    if (localFlags !== flags || localMethod !== method) {
        throw new Error(`ZIP local and central headers disagree for ${name}`);
    }
    if (zip.subarray(localNameStart, localNameEnd).toString('utf8') !== name) {
        throw new Error(`ZIP entry name mismatch for ${name}`);
    }

    const compressed = zip.subarray(dataOffset, dataEnd);
    let data;
    if (method === 0) data = Buffer.from(compressed);
    else if (method === 8) data = zlib.inflateRawSync(compressed, { maxOutputLength: MAX_ICON_BYTES });
    else throw new Error(`Unsupported ZIP compression method ${method} for ${name}`);

    if (data.length !== uncompressedSize) throw new Error(`Unexpected uncompressed size for ${name}`);
    if (crc32(data) !== crc) throw new Error(`CRC32 check failed for ${name}`);
    if (data.length < 33 || !data.subarray(0, 8).equals(PNG_SIGNATURE)) {
        throw new Error(`Invalid PNG asset ${name}`);
    }
    if (data.readUInt32BE(8) !== 13 || data.subarray(12, 16).toString('ascii') !== 'IHDR') {
        throw new Error(`Invalid PNG IHDR chunk for ${name}`);
    }
    if (data.readUInt32BE(16) !== 128 || data.readUInt32BE(20) !== 128) {
        throw new Error(`Expected a 128x128 PNG for ${name}`);
    }
    if (data[24] !== 8 || data[25] !== 6) {
        throw new Error(`Expected an 8-bit RGBA PNG with an alpha channel for ${name}`);
    }
    return data;
}

function loadCustomEmojiPngs(zipInput) {
    if (zipInput == null) return new Map();
    if (!Buffer.isBuffer(zipInput)) throw new TypeError('Starry emoji ZIP input must be a Buffer');
    const zip = zipInput;
    if (zip.length > MAX_ARCHIVE_BYTES) throw new Error('Starry emoji ZIP exceeds the 2 MiB archive limit');

    const eocd = findEndOfCentralDirectory(zip);
    const diskNumber = zip.readUInt16LE(eocd + 4);
    const centralDisk = zip.readUInt16LE(eocd + 6);
    const diskEntries = zip.readUInt16LE(eocd + 8);
    const totalEntries = zip.readUInt16LE(eocd + 10);
    const centralSize = zip.readUInt32LE(eocd + 12);
    const centralOffset = zip.readUInt32LE(eocd + 16);
    const centralEnd = centralOffset + centralSize;

    if (diskNumber !== 0 || centralDisk !== 0 || diskEntries !== totalEntries || totalEntries > MAX_ZIP_ENTRIES) {
        throw new Error('Unsupported multi-disk or oversized Starry emoji ZIP');
    }
    if (centralOffset > eocd || centralEnd > eocd || centralEnd < centralOffset) {
        throw new Error('Invalid Starry emoji ZIP central directory bounds');
    }

    const result = new Map();
    let cursor = centralOffset;
    for (let index = 0; index < totalEntries; index += 1) {
        if (cursor + 46 > centralEnd || zip.readUInt32LE(cursor) !== CENTRAL_SIGNATURE) {
            throw new Error('Malformed Starry emoji ZIP central directory');
        }

        const flags = zip.readUInt16LE(cursor + 8);
        const method = zip.readUInt16LE(cursor + 10);
        const crc = zip.readUInt32LE(cursor + 16);
        const compressedSize = zip.readUInt32LE(cursor + 20);
        const uncompressedSize = zip.readUInt32LE(cursor + 24);
        const nameLength = zip.readUInt16LE(cursor + 28);
        const extraLength = zip.readUInt16LE(cursor + 30);
        const commentLength = zip.readUInt16LE(cursor + 32);
        const localOffset = zip.readUInt32LE(cursor + 42);
        const nameStart = cursor + 46;
        const nameEnd = nameStart + nameLength;
        const entryEnd = nameEnd + extraLength + commentLength;

        if (entryEnd > centralEnd) throw new Error('Truncated ZIP directory entry');
        const name = zip.subarray(nameStart, nameEnd).toString('utf8');
        cursor = entryEnd;

        if (!EXPECTED_FILES.has(name)) continue;
        const iconName = name.slice('starry_emojis/starry_'.length, -'.png'.length).replace(/_/g, '-');
        if (result.has(iconName)) throw new Error(`Duplicate Starry emoji asset: ${iconName}`);
        const image = decodeZipEntry(zip, {
            name, flags, method, crc, compressedSize, uncompressedSize, localOffset
        }, centralOffset);
        result.set(iconName, image);
    }

    if (cursor !== centralEnd) throw new Error('Unexpected trailing data in Starry emoji ZIP directory');
    const missing = PACK_ICON_NAMES.filter(name => !result.has(name));
    if (missing.length) {
        throw new Error(`Starry emoji ZIP is missing ${missing.length} PNG file(s): ${missing.join(', ')}`);
    }
    if (result.size !== PACK_ICON_NAMES.length) throw new Error('Unexpected number of Starry emoji PNG files');
    return result;
}

module.exports = { PACK_ICON_NAMES, loadCustomEmojiPngs };

'use strict';

const fs = require('node:fs');
const zlib = require('node:zlib');

const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
const EOCD_SIGNATURE = 0x06054b50;
const CENTRAL_SIGNATURE = 0x02014b50;
const LOCAL_SIGNATURE = 0x04034b50;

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
        if (zip.readUInt32LE(offset) === EOCD_SIGNATURE) return offset;
    }
    throw new Error('ZIP end-of-central-directory record was not found');
}

function crc32(buffer) {
    let crc = 0xffffffff;
    for (const byte of buffer) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit += 1) {
            crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
        }
    }
    return (crc ^ 0xffffffff) >>> 0;
}

function decodeZipEntry(zip, entry) {
    const offset = entry.localOffset;
    if (offset < 0 || offset + 30 > zip.length || zip.readUInt32LE(offset) !== LOCAL_SIGNATURE) {
        throw new Error(`Invalid local ZIP header for ${entry.name}`);
    }
    const localNameLength = zip.readUInt16LE(offset + 26);
    const localExtraLength = zip.readUInt16LE(offset + 28);
    const dataOffset = offset + 30 + localNameLength + localExtraLength;
    const dataEnd = dataOffset + entry.compressedSize;
    if (dataEnd > zip.length) throw new Error(`Truncated ZIP data for ${entry.name}`);
    const compressed = zip.subarray(dataOffset, dataEnd);
    let data;
    if (entry.method === 0) data = Buffer.from(compressed);
    else if (entry.method === 8) data = zlib.inflateRawSync(compressed);
    else throw new Error(`Unsupported ZIP compression method ${entry.method} for ${entry.name}`);
    if (data.length !== entry.uncompressedSize) throw new Error(`Unexpected uncompressed size for ${entry.name}`);
    if (crc32(data) !== entry.crc) throw new Error(`CRC32 check failed for ${entry.name}`);
    if (data.length < 26 || !data.subarray(0, 8).equals(PNG_SIGNATURE)) throw new Error(`Invalid PNG asset ${entry.name}`);
    if (data.readUInt32BE(16) !== 128 || data.readUInt32BE(20) !== 128) {
        throw new Error(`Expected a 128x128 PNG for ${entry.name}`);
    }
    if (data[25] !== 6) throw new Error(`Expected an RGBA PNG with an alpha channel for ${entry.name}`);
    return data;
}

function loadCustomEmojiPngs(zipPath) {
    if (!fs.existsSync(zipPath)) return new Map();
    const zip = fs.readFileSync(zipPath);
    const eocd = findEndOfCentralDirectory(zip);
    const diskNumber = zip.readUInt16LE(eocd + 4);
    const centralDisk = zip.readUInt16LE(eocd + 6);
    const diskEntries = zip.readUInt16LE(eocd + 8);
    const totalEntries = zip.readUInt16LE(eocd + 10);
    const centralSize = zip.readUInt32LE(eocd + 12);
    const centralOffset = zip.readUInt32LE(eocd + 16);
    if (diskNumber !== 0 || centralDisk !== 0 || diskEntries !== totalEntries || totalEntries > 1000) {
        throw new Error('Unsupported multi-disk or oversized Starry emoji ZIP');
    }
    if (centralOffset + centralSize > eocd || centralOffset > zip.length) {
        throw new Error('Invalid Starry emoji ZIP central directory bounds');
    }

    const result = new Map();
    let cursor = centralOffset;
    for (let index = 0; index < totalEntries; index += 1) {
        if (cursor + 46 > zip.length || zip.readUInt32LE(cursor) !== CENTRAL_SIGNATURE) {
            throw new Error('Malformed Starry emoji ZIP central directory');
        }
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
        if (nameEnd + extraLength + commentLength > zip.length) throw new Error('Truncated ZIP directory entry');
        const name = zip.subarray(nameStart, nameEnd).toString('utf8');
        cursor = nameEnd + extraLength + commentLength;

        if (!EXPECTED_FILES.has(name)) continue;
        const iconName = name.slice('starry_emojis/starry_'.length, -'.png'.length).replace(/_/g, '-');
        if (result.has(iconName)) throw new Error(`Duplicate Starry emoji asset: ${iconName}`);
        const image = decodeZipEntry(zip, { name, method, crc, compressedSize, uncompressedSize, localOffset });
        result.set(iconName, image);
    }

    const missing = PACK_ICON_NAMES.filter(name => !result.has(name));
    if (missing.length) throw new Error(`Starry emoji ZIP is missing ${missing.length} PNG file(s): ${missing.join(', ')}`);
    if (result.size !== PACK_ICON_NAMES.length) throw new Error('Unexpected number of Starry emoji PNG files');
    return result;
}

module.exports = { PACK_ICON_NAMES, loadCustomEmojiPngs };

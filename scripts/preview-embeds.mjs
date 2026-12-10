// Render a Discord-style preview of the Starry moderation embeds.
import sharp from 'sharp';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const icon = n => path.join(here, '..', 'assets', 'icons', 'svg', `${n}.svg`);
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const W = 760;
const DISCORD_BG = '#1e1f22', MSG_BG = '#313338', EMBED_BG = '#2b2d31';
const TEXT = '#dbdee1', MUTED = '#949ba4', WHITE = '#f2f3f5';
const GREEN = '#2ecc71', RED = '#ed4245', GREY = '#747f8d', ORANGE = '#faa61a';
const BTN_GREEN = '#248046', BTN_RED = '#da373c', BTN_TXT = '#ffffff';

let y = 0;
const parts = [];

function beginPanel(label) {
  parts.push(`<rect x="0" y="${y}" width="${W}" height="34" fill="#111214"/><text x="20" y="${y + 22}" font-family="Segoe UI, Arial" font-size="14" font-weight="700" fill="#b5bac1" letter-spacing="1">${esc(label).toUpperCase()}</text>`);
  y += 34;
}

function message({ name, bot, text, embed }) {
  const embedH = embed ? embedHeight(embed) : 0;
  const bodyH = 46 + embedH + (embed ? 8 : 20);
  parts.push(`<rect x="0" y="${y}" width="${W}" height="${bodyH}" fill="${MSG_BG}"/>`);
  // avatar
  parts.push(`<circle cx="44" cy="${y + 30}" r="16" fill="#5865f2"/><text x="44" y="${y + 35}" text-anchor="middle" font-size="15" fill="#fff" font-family="Segoe UI">✦</text>`);
  parts.push(`<text x="72" y="${y + 24}" font-family="Segoe UI" font-size="15" font-weight="600" fill="${WHITE}">${esc(name)}${bot ? ` <rect x="0" y="0" width="0" height="0"/><tspan fill="#dbdee1" baseline-shift="2"> </tspan><tspan font-size="10" fill="#fff"> </tspan>` : ''}</text>`);
  if (bot) {
    parts.push(`<rect x="${72 + name.length * 8.2 + 8}" y="${y + 12}" width="42" height="15" rx="4" fill="#5865f2"/><text x="${72 + name.length * 8.2 + 29}" y="${y + 23}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff" font-family="Segoe UI">APP</text>`);
  }
  if (text) parts.push(`<text x="72" y="${y + 46}" font-family="Segoe UI" font-size="14" fill="${TEXT}">${text}</text>`);
  if (embed) {
    const ey = y + 56;
    drawEmbed(ey, embed);
  }
  y += bodyH + 14;
}

function embedHeight(e) {
  let h = 14;
  h += 20; // author row
  if (e.title) h += 24;
  for (const f of (e.fields || [])) h += (f.twoCol ? 20 : 38) + 4;
  h += 26; // footer
  return h;
}

function drawEmbed(ey, e) {
  const x = 72, w = W - 96;
  const h = embedHeight(e);
  parts.push(`<rect x="${x}" y="${ey}" width="${w}" height="${h}" rx="8" fill="${EMBED_BG}"/>`);
  parts.push(`<rect x="${x}" y="${ey}" width="5" height="${h}" rx="2.5" fill="${e.color}"/>`);
  let cy = ey + 24;
  if (e.author) {
    if (e.authorIcon) parts.push(`<image x="${x + 17}" y="${cy - 13}" width="21" height="21" href="${e.authorIcon}"/>`);
    else parts.push(`<circle cx="${x + 27}" cy="${cy - 2}" r="10" fill="#4e5058"/><text x="${x + 27}" y="${cy + 2}" text-anchor="middle" font-size="11" fill="#b5bac1">🛡</text>`);
    parts.push(`<text x="${x + 47}" y="${cy + 3}" font-family="Segoe UI" font-size="14.5" font-weight="700" fill="${WHITE}">${esc(e.author)}</text>`);
    cy += 22;
  }
  if (e.thumbnail) parts.push(`<image x="${x + w - 82}" y="${ey + 16}" width="66" height="66" href="${e.thumbnail}"/>`);
  if (e.title) {
    parts.push(`<text x="${x + 17}" y="${cy + 12}" font-family="Segoe UI" font-size="15.5" font-weight="700" fill="${e.titleColor || WHITE}">${esc(e.title)}</text>`);
    cy += 28;
  }
  const colW = (w - 34) / 2;
  let twoColY = cy + 6, colX = x + 17, inRow = 0;
  for (const f of (e.fields || [])) {
    const fx = f.twoCol ? colX : x + 17;
    const fy = f.twoCol ? twoColY : cy + 6;
    parts.push(`<text x="${fx}" y="${fy + 10}" font-family="Segoe UI" font-size="12" font-weight="700" fill="${WHITE}">${esc(f.name)}</text>`);
    parts.push(`<text x="${fx}" y="${fy + 27}" font-family="Segoe UI" font-size="12.5" fill="${TEXT}">${f.html || esc(f.value)}</text>`);
    if (f.twoCol) {
      inRow += 1;
      if (inRow === 2) { inRow = 0; colX = x + 17; twoColY += 44; } else { colX += colW + 4; }
      if (!e.fields.some((g, i) => g.twoCol && i > (e.fields.indexOf(f)))) cy = Math.max(cy, 0);
    } else {
      cy += 42;
    }
  }
  cy += 8;
  parts.push(`<line x1="${x + 17}" y1="${ey + h - 34}" x2="${x + w - 17}" y2="${ey + h - 34}" stroke="#3f4147" stroke-width="1"/>`);
  parts.push(`<text x="${x + 17}" y="${ey + h - 15}" font-family="Segoe UI" font-size="11.5" fill="${MUTED}">${esc(e.footer)} • today at 4:20 PM</text>`);
  if (e.buttons) {
    let bx = x + 17;
    const by = ey + h + 10;
    for (const b of e.buttons) {
      const bw = 14 + b.label.length * 7.6 + 14;
      const fill = b.style === 'success' ? BTN_GREEN : b.style === 'danger' ? BTN_RED : '#4e5058';
      parts.push(`<rect x="${bx}" y="${by}" width="${bw}" height="34" rx="8" fill="${fill}"/>`);
      parts.push(`<text x="${bx + bw / 2}" y="${by + 21}" text-anchor="middle" font-family="Segoe UI" font-size="13.5" font-weight="600" fill="${BTN_TXT}">${esc(b.label)}</text>`);
      bx += bw + 8;
    }
    return by + 34;
  }
  return 0;
}

function actions(rowLabel, items) {
  parts.push(`<rect x="0" y="${y}" width="${W}" height="56" fill="#111214"/><text x="20" y="${y + 33}" font-family="Segoe UI" font-size="13" font-weight="700" fill="#8a919c" letter-spacing="1">${esc(rowLabel).toUpperCase()}</text>`);
  let bx = 240;
  for (const b of items) {
    const bw = 16 + b.label.length * 7.6 + 16;
    const fill = b.style === 'success' ? BTN_GREEN : b.style === 'danger' ? BTN_RED : '#4e5058';
    parts.push(`<rect x="${bx}" y="${y + 11}" width="${bw}" height="34" rx="8" fill="${fill}"/>`);
    parts.push(`<text x="${bx + bw / 2}" y="${y + 32}" text-anchor="middle" font-family="Segoe UI" font-size="13.5" font-weight="600" fill="${BTN_TXT}">${esc(b.label)}</text>`);
    bx += bw + 10;
  }
  y += 68;
}

const userField = { name: '👤 User', value: '@ryanshah • ID 1257…8891' };
const modField = { name: '🛡️ Moderator', value: '@ryanshah (mod)' };
const reasonField = { name: '📝 Reason', value: 'Spamming invite links' };

// ── Panel 1: prefix command flow (as it looks now) ──
beginPanel('Now · prefix ,ban confirmation → outcome');
message({
  name: 'Starry', bot: true, text: null,
  embed: {
    color: RED, author: '🔨 Member Ban Confirmation',
    title: null,
    fields: [userField, modField, reasonField],
    footer: 'Starry Moderation Engine • Case #1738',
    buttons: [
      { label: 'Yes', style: 'success' },
      { label: 'No', style: 'danger' }
    ]
  }
});
message({
  name: 'Starry', bot: true,
  embed: {
    color: GREEN, author: '🔨 Member Banned',
    fields: [userField, modField, reasonField],
    footer: 'Starry Moderation Engine • Case #1738'
  }
});
actions('buttons now', [
  { label: 'Yes ✓', style: 'success' },
  { label: 'No ✕', style: 'danger' }
]);

// ── Panel 2: proposed with icon pack thumbnails ──
beginPanel('Proposed · outcome embeds with Starry icon thumbnails');
message({
  name: 'Starry', bot: true,
  embed: {
    color: GREEN, author: '🔨 Member Banned', authorIcon: icon('ban'),
    thumbnail: icon('ban'),
    fields: [userField, modField, reasonField],
    footer: 'Starry Moderation Engine • Case #1738'
  }
});
message({
  name: 'Starry', bot: true,
  embed: {
    color: RED, author: '🚫 Member Ban Cancelled', authorIcon: icon('ban'),
    thumbnail: icon('ban'),
    fields: [userField],
    footer: 'Starry Moderation Engine • Case #1738'
  }
});
message({
  name: 'Starry', bot: true,
  embed: {
    color: ORANGE, author: '⏳ Member Timed Out', authorIcon: icon('timeout'),
    thumbnail: icon('timeout'),
    fields: [userField, { name: '⏳ Duration', value: '1 hour' }, modField, reasonField],
    footer: 'Starry Moderation Engine • Case #1740'
  }
});

const svg = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${W}" height="${y}" viewBox="0 0 ${W} ${y}"><rect width="${W}" height="${y}" fill="${DISCORD_BG}"/>${parts.join('')}</svg>`;

// rasterize inline icon SVGs into data URIs so <image> renders reliably
const icons = new Map();
for (const n of ['ban', 'timeout']) {
  const buf = await sharp(await sharp(icon(n), { density: 300 }).resize(64, 64).png().toBuffer()).toBuffer();
  icons.set(n, `data:image/png;base64,${buf.toString('base64')}`);
}
let out = svg.replace(/href="([^"]+)"/g, (m, p) => {
  const name = path.basename(p, '.svg');
  return `xlink:href="${icons.get(name)}"`;
});

await sharp(Buffer.from(out)).png().toFile('/tmp/embed-preview.png');
console.log('rendered /tmp/embed-preview.png');

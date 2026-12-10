// Rasterize every Starry pack SVG into embed-ready PNGs (64px and 128px).
// Usage: npm run build:icons
import sharp from 'sharp';
import { readdirSync, mkdirSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const svgDir = path.join(here, '..', 'assets', 'icons', 'svg');
const pngDir = path.join(here, '..', 'assets', 'icons', 'png');
const SIZES = [64, 128];

const svgs = readdirSync(svgDir).filter(f => f.endsWith('.svg')).sort();
if (svgs.length === 0) {
    console.error(`No SVGs found in ${svgDir}`);
    process.exit(1);
}

for (const size of SIZES) {
    const dir = path.join(pngDir, String(size));
    if (!existsSync(dir)) mkdirSync(dir, { recursive: true });
}

let failures = 0;
for (const file of svgs) {
    const name = path.basename(file, '.svg');
    const source = path.join(svgDir, file);
    for (const size of SIZES) {
        const target = path.join(pngDir, String(size), `${name}.png`);
        try {
            await sharp(source, { density: 300 })
                .resize(size, size, { fit: 'contain', background: { r: 0, g: 0, b: 0, alpha: 0 } })
                .png()
                .toFile(target);
        } catch (error) {
            failures += 1;
            console.error(`✗ ${name} @${size}: ${error.message}`);
        }
    }
    console.log(`✓ ${name} (${SIZES.join('px, ')}px)`);
}

if (failures > 0) {
    console.error(`\n${failures} render(s) failed.`);
    process.exit(1);
}
console.log(`\nBuilt ${svgs.length} icons at ${SIZES.join('px and ')}px into ${pngDir}`);

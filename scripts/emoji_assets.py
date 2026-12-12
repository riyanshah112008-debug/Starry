#!/usr/bin/env python3
# ==========================================
# ⭐ STARRY EMOJI ASSET TOOLKIT
# Validates, packages and previews the Starry emoji/icon PNG assets.
# ==========================================
#
# Subcommands:
#   validate  Check every PNG variant: exact dimensions, RGBA transparency,
#             clean (transparent) icon edges and a caption-remnant metric.
#   zip       Build a fresh ZIP of the individual emoji files (proper names,
#             64px and 128px) plus a manifest.json with hashes.
#   preview   Generate a labeled contact sheet PNG. Labels are drawn ONLY on
#             the preview sheet — never baked into the individual PNGs.
#   extract   Extract individual emojis from a sprite sheet (starry_emoji_
#             sheet.png), removing the caption area beneath each cell,
#             making light backgrounds transparent and exporting centered
#             128x128 PNGs. Preserve the original artwork; nothing is
#             redesigned or stretched.
#
# Examples:
#   python3 scripts/emoji_assets.py validate
#   python3 scripts/emoji_assets.py zip --out starry-emoji-pack.zip
#   python3 scripts/emoji_assets.py preview --out starry-emoji-preview.png
#   python3 scripts/emoji_assets.py extract --sheet starry_emoji_sheet.png \
#       --out starry_clean_emojis --rows 5 --columns 8 --ratio 0.75

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PNG_ROOT = REPO_ROOT / "assets" / "icons" / "png"
EXPECTED_SIZES = {64: (64, 64), 128: (128, 128)}

# Extract defaults — adjust to match the actual source sheet.
DEFAULT_ROWS = 5
DEFAULT_COLUMNS = 8
DEFAULT_RATIO = 0.75
EXTRACT_SIZE = (128, 128)


def load_rgba(path):
    with Image.open(path) as img:
        return img.convert("RGBA")


def validate_file(path, expected):
    problems = []
    img = load_rgba(path)
    if img.size != expected:
        problems.append(f"size {img.size[0]}x{img.size[1]}, expected {expected[0]}x{expected[1]}")

    pixels = img.load()
    width, height = img.size

    transparent = any(
        pixels[x, y][3] == 0
        for y in range(0, height, max(1, height // 32))
        for x in range(0, width, max(1, width // 32))
    )
    if not transparent:
        problems.append("no transparency found (background is opaque)")

    corners = [pixels[0, 0], pixels[width - 1, 0], pixels[0, height - 1], pixels[width - 1, height - 1]]
    if any(c[3] > 32 for c in corners):
        problems.append("icon edges not clean: corner pixels are not transparent")

    # Caption-remnant metric: share of opaque pixels in the bottom 12% rows.
    bottom_start = int(height * 0.88)
    opaque_bottom = sum(
        1
        for y in range(bottom_start, height)
        for x in range(0, width, 2)
        if pixels[x, y][3] > 200
    )
    bottom_total = max(1, (height - bottom_start) * (width // 2))
    caption_ratio = opaque_bottom / bottom_total

    return problems, caption_ratio


def cmd_validate(args):
    png_root = Path(args.png_dir) if args.png_dir else PNG_ROOT
    total = 0
    failures = 0
    for size_dir in sorted(png_root.iterdir()):
        if not size_dir.is_dir():
            continue
        expected = EXPECTED_SIZES.get(int(size_dir.name))
        if expected is None:
            continue
        for png in sorted(size_dir.glob("*.png")):
            total += 1
            problems, caption_ratio = validate_file(png, expected)
            status = "OK" if not problems else "FAIL"
            if problems:
                failures += 1
            caption_note = ""
            if caption_ratio > 0.5:
                caption_note = " [caption-like bottom strip — verify manually]"
            print(f"{status:4} {size_dir.name}px {png.name} caption-metric={caption_ratio:.2f}{caption_note}")
            for problem in problems:
                print(f"     - {problem}")
    print(f"\nValidated {total} PNG variants, {failures} failures.")
    return 1 if failures else 0


def cmd_zip(args):
    png_root = Path(args.png_dir) if args.png_dir else PNG_ROOT
    out_path = Path(args.out)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "assets/icons/png (individual emoji files, transparent backgrounds)",
        "variants": [],
    }
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for size_dir in sorted(png_root.iterdir()):
            if not size_dir.is_dir():
                continue
            for png in sorted(size_dir.glob("*.png")):
                arcname = f"starry_emojis/{size_dir.name}px/{png.stem}.png"
                zf.write(png, arcname)
                data = png.read_bytes()
                with Image.open(png) as img:
                    width, height = img.size
                manifest["variants"].append(
                    {
                        "name": png.stem,
                        "size_px": int(size_dir.name),
                        "file": arcname,
                        "dimensions": f"{width}x{height}",
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "bytes": len(data),
                    }
                )
        manifest_json = json.dumps(manifest, indent=2)
        zf.writestr("starry_emojis/manifest.json", manifest_json)
    print(f"Wrote {out_path} with {len(manifest['variants'])} emoji files + manifest.json")
    return 0


def cmd_preview(args):
    png_root = Path(args.png_dir) if args.png_dir else PNG_ROOT
    tiles = []
    for size_dir in sorted(png_root.iterdir()):
        if size_dir.is_dir() and size_dir.name == str(args.size):
            tiles = sorted(size_dir.glob("*.png"))
    if not tiles:
        raise SystemExit(f"no PNGs found at {png_root}/{args.size}")

    columns = args.columns
    rows = (len(tiles) + columns - 1) // columns
    cell = args.cell
    label_height = 18
    sheet = Image.new("RGBA", (columns * cell, rows * (cell + label_height)), (24, 24, 28, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(12)
    except TypeError:
        font = ImageFont.load_default()

    for index, png in enumerate(tiles):
        col = index % columns
        row = index // columns
        x0 = col * cell
        y0 = row * (cell + label_height)
        with Image.open(png) as img:
            icon = img.convert("RGBA").resize((cell - 16, cell - 16), Image.LANCZOS)
        sheet.alpha_composite(icon, (x0 + 8, y0 + 8))
        draw.text((x0 + 8, y0 + cell - 2), png.stem, fill=(235, 235, 235, 255), font=font)

    sheet.convert("RGB").save(args.out)
    print(f"Wrote labeled preview sheet {args.out} ({len(tiles)} icons, labels on sheet only)")
    return 0


def remove_light_background(image):
    """Make near-white background pixels transparent (original artwork kept)."""
    image = image.convert("RGBA")
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, a = pixels[x, y]
            if r > 242 and g > 242 and b > 242:
                pixels[x, y] = (255, 255, 255, 0)
    return image


def cmd_extract(args):
    sheet_path = Path(args.sheet)
    if not sheet_path.exists():
        raise SystemExit(f"Input image not found: {sheet_path}")

    sheet = load_rgba(sheet_path)
    width, height = sheet.size
    cell_width = width // args.columns
    cell_height = height // args.rows

    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=True)

    emoji_number = 0
    for row in range(args.rows):
        for col in range(args.columns):
            left = col * cell_width
            top = row * cell_height
            # Extract the emoji area only, discarding the caption strip below.
            emoji = sheet.crop((left, top, right := left + cell_width, top + int(cell_height * args.ratio)))
            emoji = remove_light_background(emoji)
            emoji.thumbnail(EXTRACT_SIZE)  # preserve proportions; never stretch
            canvas = Image.new("RGBA", EXTRACT_SIZE, (0, 0, 0, 0))
            canvas.alpha_composite(emoji, ((EXTRACT_SIZE[0] - emoji.width) // 2, (EXTRACT_SIZE[1] - emoji.height) // 2))
            emoji_number += 1
            canvas.save(output / f"starry_emoji_{emoji_number:02d}.png")

    print(f"Completed: {emoji_number} emojis exported (no captions, transparent, {EXTRACT_SIZE[0]}x{EXTRACT_SIZE[1]}).")
    print(f"Output folder: {output.resolve()}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Starry emoji asset toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="validate PNG variants")
    p_validate.add_argument("--png-dir", default=None)
    p_validate.set_defaults(func=cmd_validate)

    p_zip = sub.add_parser("zip", help="build ZIP + manifest from individual PNGs")
    p_zip.add_argument("--out", default="starry-emoji-pack.zip")
    p_zip.add_argument("--png-dir", default=None)
    p_zip.set_defaults(func=cmd_zip)

    p_preview = sub.add_parser("preview", help="labeled contact sheet (labels not embedded in PNGs)")
    p_preview.add_argument("--out", default="starry-emoji-preview.png")
    p_preview.add_argument("--png-dir", default=None)
    p_preview.add_argument("--size", type=int, default=128, choices=[64, 128])
    p_preview.add_argument("--columns", type=int, default=8)
    p_preview.add_argument("--cell", type=int, default=72)
    p_preview.set_defaults(func=cmd_preview)

    p_extract = sub.add_parser("extract", help="extract emojis from a sprite sheet")
    p_extract.add_argument("--sheet", default="starry_emoji_sheet.png")
    p_extract.add_argument("--out", default="starry_clean_emojis")
    p_extract.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    p_extract.add_argument("--columns", type=int, default=DEFAULT_COLUMNS)
    p_extract.add_argument("--ratio", type=float, default=DEFAULT_RATIO)
    p_extract.set_defaults(func=cmd_extract)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()

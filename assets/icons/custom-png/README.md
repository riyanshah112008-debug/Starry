# Starry custom PNG emoji pack

Upload the supplied `starry_emojis_ultra.zip` file into this directory using the exact name:

`assets/icons/custom-png/starry_emojis_ultra.zip`

The archive must contain the `starry_emojis/` folder and all 40 `starry_<name>.png` files from the supplied ZIP. Starry's icon loader validates each file's ZIP checksum, PNG signature, 128×128 dimensions, and RGBA alpha channel before making the images available.

The custom art takes precedence for 128px embed icons. The existing SVG icon set remains the fallback when the archive is missing or invalid. The normal `npm run build:icons` command does not overwrite this archive.

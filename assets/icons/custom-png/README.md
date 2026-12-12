# Starry custom PNG emoji pack

Upload the supplied `starry_emojis_ultra.zip` file into this directory using the exact name:

`assets/icons/custom-png/starry_emojis_ultra.zip`

The archive must contain the `starry_emojis/` folder and all 40 `starry_<name>.png` files from the supplied ZIP. Starry's icon loader validates each file's ZIP checksum, PNG signature, 128×128 dimensions, and RGBA alpha channel before making the images available.

The custom art takes precedence for 128px embed icons. The existing SVG icon set remains the fallback when the archive is missing or invalid. The normal `npm run build:icons` command does not overwrite this archive.

## Server moderation emojis

For moderation embeds, manually add these PNGs to the Discord server as custom emojis. Use the exact names below (Discord emoji names use underscores):

- `user_info` — User
- `security` — Moderator
- `edit` — Reason
- `timeout` — Duration
- `logs` — Case ID
- `ban` — Ban
- `kick` — Kick
- `unban` — Unban
- `warn` — Warning
- `untimeout` — Timeout removed
- `mod_action` — Warnings cleared / generic moderation action
- `delete` — Purge / message deletion
- `lockdown` — Channel locked
- `unlock` — Channel unlocked

The bot reads each emoji's ID from that server at command time and renders it as a Discord custom-emoji mention. It does **not** create, upload, or substitute Unicode/standard Discord emojis. If an emoji has not been added yet, its label appears as plain text until it is added. Adding emojis later does not require a bot restart.

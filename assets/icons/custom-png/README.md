# Starry custom PNG emoji pack

Upload the supplied `starry_emojis_ultra.zip` file into this directory using the exact name:

`assets/icons/custom-png/starry_emojis_ultra.zip`

The archive must contain the `starry_emojis/` folder and all 40 `starry_<name>.png` files from the supplied ZIP. Starry's icon loader validates each file's ZIP checksum, PNG signature, 128×128 dimensions, and RGBA alpha channel before making the images available.

The custom art takes precedence for 128px embed icons. The existing SVG icon set remains the fallback when the archive is missing or invalid. The normal `npm run build:icons` command does not overwrite this archive.

## Discord server emoji integration

The bot resolves the imported custom emojis from the current guild by their exact names. All 40 feature emojis use the `starry_` prefix, and the imported `preview` emoji is also recognized as a decorative asset.

- `starry_ban`, `starry_kick`, `starry_unban`
- `starry_mute`, `starry_unmute`, `starry_warn`, `starry_timeout`, `starry_untimeout`
- `starry_mod_action`, `starry_manage_user`, `starry_manage_roles`, `starry_manage_server`
- `starry_lockdown`, `starry_unlock`, `starry_delete`, `starry_edit`
- `starry_verify`, `starry_security`, `starry_logs`, `starry_announcement`
- `starry_giveaway`, `starry_starboard`, `starry_birthday`, `starry_confession`
- `starry_ticket`, `starry_premium`, `starry_music`, `starry_dj`
- `starry_reaction_roles`, `starry_leveling`, `starry_automod`, `starry_ai_features`
- `starry_features`, `starry_user_info`, `starry_help`, `starry_warn_user`
- `starry_link`, `starry_media`, `starry_gift`, `starry_magic`
- `preview` (decorative preview; not a feature icon)

Semantic moderation fields reuse the matching imported IDs: `starry_user_info` for User, `starry_security` for Moderator, `starry_edit` for Reason, `starry_timeout` for Duration, and `starry_logs` for Case ID.

Starry reads emoji IDs from each server at command time. It does **not** create, upload, or substitute Unicode/standard Discord emojis. If an emoji is missing from a server, its label appears as plain text until that emoji is added. Adding emojis later does not require a bot restart.

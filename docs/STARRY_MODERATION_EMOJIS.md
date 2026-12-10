# Starry moderation emoji pack

The matching PNG pack is supplied as `starry_custom_moderation_emojis.zip`.
Upload the nine PNG files to the **Starry Discord server** as server emojis, keeping
the filenames as their names (for example, `starry_shield.png` becomes
`starry_shield`). The bot must be able to use those server emojis in the
channels where moderation embeds are sent.

After uploading, copy each emoji's numeric Discord ID into the corresponding
private Render environment variable:

| PNG / Discord emoji name | Render variable |
| --- | --- |
| `starry_shield` | `STARRY_EMOJI_SHIELD_ID` |
| `starry_gavel` | `STARRY_EMOJI_BAN_ID` |
| `starry_user` | `STARRY_EMOJI_USER_ID` |
| `starry_identity` | `STARRY_EMOJI_IDENTITY_ID` |
| `starry_timeout` | `STARRY_EMOJI_TIMEOUT_ID` |
| `starry_kick` | `STARRY_EMOJI_KICK_ID` |
| `starry_approved` | `STARRY_EMOJI_APPROVED_ID` |
| `starry_denied` | `STARRY_EMOJI_DENIED_ID` |
| `starry_reason` | `STARRY_EMOJI_REASON_ID` |

The bot formats the IDs as Discord custom emoji markup and falls back to Unicode
when an ID is missing or invalid. Do not commit emoji IDs or bot secrets.

To copy an emoji ID in Discord, enable Developer Mode, open the emoji picker or
server emoji settings, copy the emoji ID, and add only the numeric ID to Render.
Restart/redeploy the bot after setting the variables.

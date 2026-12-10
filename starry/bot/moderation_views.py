"""discord.py adapter for the Wick-style moderation confirmation panel.

``starry/services/moderation_embeds.py`` defines the payloads and the
button-id grammar; this module binds them to live ``discord.ui`` components
for the gateway runtime. The view is intentionally small: it gates presses to
the commanding moderator, defers the interaction, and hands the verdict back
to the caller via ``on_save`` / ``on_cancel`` callbacks.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import discord

from starry.services import moderation_embeds

VerdictCallback = Callable[[discord.Interaction], Awaitable[None]]


class ModerationConfirmView(discord.ui.View):
    """Save/Cancel panel for a pending ban, kick or timeout."""

    def __init__(
        self,
        *,
        action: str,
        case_id: int | str,
        moderator_id: str | int,
        on_save: VerdictCallback,
        on_cancel: VerdictCallback,
        timeout: int = moderation_embeds.CONFIRMATION_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(timeout=timeout)
        self.action = action
        self.case_id = case_id
        self.moderator_id = str(moderator_id)
        self._on_save = on_save
        self._on_cancel = on_cancel

        expected = moderation_embeds.build_confirmation_components(case_id, action)[0]
        for spec in expected["components"]:
            button = discord.ui.Button(
                style=discord.ButtonStyle(spec["style"]),
                label=spec["label"],
                custom_id=spec["custom_id"],
            )
            button.callback = self._make_callback(spec["custom_id"])
            self.add_item(button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        parsed = moderation_embeds.parse_confirmation_custom_id(interaction.custom_id)
        if moderation_embeds.interaction_allowed(
            parsed,
            interaction_user_id=getattr(interaction.user, "id", None),
            moderator_id=self.moderator_id,
        ):
            return True
        await interaction.response.send_message(
            "\u274C Only the commanding moderator can use these buttons.",
            ephemeral=True,
        )
        return False

    def _make_callback(self, custom_id: str):
        parsed = moderation_embeds.parse_confirmation_custom_id(custom_id)
        verdict = (parsed or {}).get("verdict")

        async def callback(interaction: discord.Interaction) -> None:
            self.stop()
            await interaction.response.defer()
            if verdict == "save":
                await self._on_save(interaction)
            else:
                await self._on_cancel(interaction)

        return callback

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True


def _hex_color_to_int(color: str) -> int:
    """discord.py expects an int colour; payloads carry ``#RRGGBB`` strings."""
    return int(str(color).lstrip("#"), 16)


def confirmation_message(
    *,
    action: str,
    case_id: int | str,
    target: dict[str, Any] | None,
    moderator: dict[str, Any] | None,
    reason: str | None,
    moderator_id: str | int,
    on_save: VerdictCallback,
    on_cancel: VerdictCallback,
    duration: str | None = None,
    guild_icon_url: str | None = None,
) -> tuple[discord.Embed, ModerationConfirmView]:
    """Build the (embed, view) pair the gateway layer sends for a punishment."""
    payload = moderation_embeds.build_confirmation_embed(
        action=action,
        target=target,
        moderator=moderator,
        reason=reason,
        duration=duration,
        case_id=case_id,
        guild_icon_url=guild_icon_url,
    )
    payload = {**payload, "color": _hex_color_to_int(payload["color"])}
    embed = discord.Embed.from_dict(payload)
    view = ModerationConfirmView(
        action=action,
        case_id=case_id,
        moderator_id=moderator_id,
        on_save=on_save,
        on_cancel=on_cancel,
    )
    return embed, view

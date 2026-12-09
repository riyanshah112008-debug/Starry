"""Master command registry, ported from src/modules/commandHandler.js.

Node behaviour mirrored exactly:

- A command needs a name and an ``execute`` callable; anything else is
  silently rejected (``registerCommand`` returns false with no warning).
- Names are normalized with ``String(name).trim().toLowerCase()``.
- Duplicate names keep the FIRST registration: a warning is emitted and the
  later command is skipped (this is the historical source of the duplicate
  command warnings in production logs).
- Aliases are normalized the same way and map alias -> command name. An alias
  is skipped (with a warning) when it is empty, equals the command name, or
  collides with an existing command name or alias. Empty aliases are skipped
  silently.
- Commands are grouped by their ``category`` attribute.
- The summary line mirrors Node's startup log format.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any  # noqa: UP035 - Callable re-exported in annotations below

logger = logging.getLogger(__name__)

DUPLICATE_COMMAND_MESSAGE = (
    'Duplicate command "{name}" from {source}; keeping the first registration.'
)
ALIAS_COLLISION_MESSAGE = 'Alias collision "{alias}" on command "{name}" was skipped.'
SUMMARY_TEMPLATE = (
    "Loaded {commands} base commands ({total} with aliases) across "
    "{categories} categories!"
)


@dataclass
class CommandSpec:
    """A registered command (Node command module with ``name``/``execute``)."""

    name: str
    execute: Callable[..., Any]
    aliases: tuple[str, ...] = ()
    category: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


class CommandRegistry:
    """Single authoritative registry for slash + prefix dispatch."""

    def __init__(self) -> None:
        self.commands: dict[str, CommandSpec] = {}
        self.aliases: dict[str, str] = {}
        self.categories: dict[str, list[CommandSpec]] = {}
        self.duplicates_skipped: list[tuple[str, str]] = []
        self.alias_collisions_skipped: list[tuple[str, str]] = []
        self._registered: dict[str, list[str]] = {}

    @staticmethod
    def normalize(raw: Any) -> str:
        """Node: ``String(commandName).trim().toLowerCase()``."""
        return str(raw or "").strip().lower()

    def register(
        self,
        spec: CommandSpec | None,
        source: str = "bundle",
    ) -> bool:
        """Register one command; returns False when it was rejected or skipped.

        Rejections (missing name/execute) are silent, matching Node. Duplicate
        names and alias collisions warn and keep the first registration.
        """
        if spec is None or not callable(spec.execute) or not spec.name:
            return False
        name = self.normalize(spec.name)
        if not name:
            return False
        if name in self.commands:
            # Exact Node text: `\u26a0\ufe0f [Command Registry] Duplicate command
            # "X" from <source>; keeping the first registration.`
            logger.warning(
                "\u26a0\ufe0f [Command Registry] "
                + DUPLICATE_COMMAND_MESSAGE.format(name=name, source=source)
            )
            self.duplicates_skipped.append((name, source))
            return False

        self.commands[name] = spec
        self._registered.setdefault(name, []).append(source)
        if spec.category:
            self.categories.setdefault(spec.category, []).append(spec)

        for raw_alias in spec.aliases or ():
            alias = self.normalize(raw_alias)
            if (
                not alias
                or alias == name
                or alias in self.commands
                or alias in self.aliases
            ):
                if alias:
                    logger.warning(
                        "\u26a0\ufe0f [Command Registry] "
                        + ALIAS_COLLISION_MESSAGE.format(alias=alias, name=name)
                    )
                    self.alias_collisions_skipped.append((alias, name))
                continue
            self.aliases[alias] = name
        return True

    def register_all(self, specs: Iterable[CommandSpec]) -> None:
        for spec in specs:
            self.register(spec)

    def resolve(self, raw_name: str) -> CommandSpec | None:
        """Resolve a (case-insensitive) command name or alias."""
        name = self.normalize(raw_name)
        if name in self.commands:
            return self.commands[name]
        alias_target = self.aliases.get(name)
        if alias_target is not None:
            return self.commands[alias_target]
        return None

    @property
    def summary_line(self) -> str:
        """Node startup log: ``Loaded N base commands (N+A with aliases)...``"""
        return SUMMARY_TEMPLATE.format(
            commands=len(self.commands),
            total=len(self.commands) + len(self.aliases),
            categories=len(self.categories),
        )

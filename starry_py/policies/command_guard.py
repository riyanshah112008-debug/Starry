"""Prefix command execution guard."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def is_executable_command(command: Any) -> bool:
    """Return true only when a command exposes a callable execute handler."""
    if not command:
        return False
    if isinstance(command, Mapping):
        return callable(command.get("execute"))
    return callable(getattr(command, "execute", None))

"""Parity tests for the master command registry (Node commandHandler.js)."""

from __future__ import annotations

import logging

from starry.bot.registry import CommandRegistry, CommandSpec

REGISTRY_PREFIX = "\u26a0\ufe0f [Command Registry] "


def make_execute() -> object:
    calls: list[tuple] = []

    async def execute(*args: object) -> None:
        calls.append(args)

    execute.calls = calls  # type: ignore[attr-defined]
    return execute


def test_valid_command_registers() -> None:
    registry = CommandRegistry()
    assert registry.register(CommandSpec(name="Ping", execute=make_execute()))
    assert registry.resolve("ping") is not None
    assert registry.resolve("PING") is not None


def test_name_normalization_matches_node() -> None:
    # Node: String(commandName).trim().toLowerCase()
    registry = CommandRegistry()
    registry.register(CommandSpec(name="  Audit-Log  ", execute=make_execute()))
    assert registry.resolve("audit-log") is not None


def test_invalid_commands_rejected_silently() -> None:
    # Node: no execute function or no name -> return false, no warning.
    registry = CommandRegistry()
    assert not registry.register(None)
    assert not registry.register(CommandSpec(name="", execute=make_execute()))
    assert not registry.register(CommandSpec(name=None, execute=make_execute()))  # type: ignore[arg-type]
    assert not registry.register(CommandSpec(name="ok", execute=None))  # type: ignore[arg-type]
    assert not registry.commands
    assert not registry.duplicates_skipped


def test_duplicate_command_keeps_first_registration(caplog) -> None:
    caplog.set_level(logging.WARNING)
    registry = CommandRegistry()
    first = CommandSpec(name="ban", execute=make_execute())
    second = CommandSpec(name="BAN", execute=make_execute())
    assert registry.register(first, source="bundle")
    assert not registry.register(second, source="standalone/ban.js")
    assert registry.resolve("ban") is first
    assert registry.duplicates_skipped == [("ban", "standalone/ban.js")]
    # Exact Node warning text.
    assert any(
        REGISTRY_PREFIX
        + 'Duplicate command "ban" from standalone/ban.js; keeping the first registration.'
        in record.message
        for record in caplog.records
    )


def test_aliases_map_to_command_name() -> None:
    registry = CommandRegistry()
    registry.register(
        CommandSpec(name="timeout", execute=make_execute(), aliases=("mute", "TO "))
    )
    assert registry.resolve("mute") is registry.commands["timeout"]
    assert registry.resolve("to") is registry.commands["timeout"]
    assert registry.aliases == {"mute": "timeout", "to": "timeout"}


def test_alias_collision_skipped_with_warning(caplog) -> None:
    caplog.set_level(logging.WARNING)
    registry = CommandRegistry()
    registry.register(CommandSpec(name="ban", execute=make_execute()))
    # Alias equal to an existing command name is skipped.
    registry.register(
        CommandSpec(name="hammer", execute=make_execute(), aliases=("ban",))
    )
    assert registry.resolve("ban") is registry.commands["ban"]
    assert registry.alias_collisions_skipped == [("ban", "hammer")]
    assert any(
        REGISTRY_PREFIX + 'Alias collision "ban" on command "hammer" was skipped.'
        in record.message
        for record in caplog.records
    )


def test_alias_alias_collision_and_self_alias_skipped(caplog) -> None:
    caplog.set_level(logging.WARNING)
    registry = CommandRegistry()
    registry.register(CommandSpec(name="warn", execute=make_execute(), aliases=("w",)))
    # Second command reusing alias "w" is skipped; self-alias equals its name.
    registry.register(CommandSpec(name="warnx", execute=make_execute(), aliases=("w",)))
    registry.register(CommandSpec(name="warnz", execute=make_execute(), aliases=("warnz",)))
    assert registry.resolve("w") is registry.commands["warn"]
    assert ("w", "warnx") in registry.alias_collisions_skipped
    # Self-alias equals its name: Node skips it and warns (the `if (alias)`
    # guard only silences EMPTY aliases).
    assert ("warnz", "warnz") in registry.alias_collisions_skipped
    assert "warnz" not in registry.aliases


def test_empty_aliases_skipped_silently() -> None:
    registry = CommandRegistry()
    registry.register(CommandSpec(name="kick", execute=make_execute(), aliases=("", "  ")))
    assert registry.aliases == {}


def test_categories_grouping() -> None:
    registry = CommandRegistry()
    registry.register(CommandSpec(name="ban", execute=make_execute(), category="moderation"))
    registry.register(CommandSpec(name="kick", execute=make_execute(), category="moderation"))
    registry.register(CommandSpec(name="play", execute=make_execute(), category="music"))
    assert [spec.name for spec in registry.categories["moderation"]] == ["ban", "kick"]
    assert registry.categories["music"][0].name == "play"


def test_summary_line_matches_node_format() -> None:
    registry = CommandRegistry()
    registry.register(
        CommandSpec(
            name="ban", execute=make_execute(), aliases=("b",), category="moderation"
        )
    )
    registry.register(CommandSpec(name="kick", execute=make_execute(), category="moderation"))
    # Node: `Loaded 2 base commands (3 with aliases) across 1 categories!`
    assert registry.summary_line == (
        "Loaded 2 base commands (3 with aliases) across 1 categories!"
    )


def test_register_all_bulk() -> None:
    registry = CommandRegistry()
    registry.register_all(
        [
            CommandSpec(name="one", execute=make_execute()),
            CommandSpec(name="two", execute=make_execute()),
            CommandSpec(name="ONE", execute=make_execute()),
        ]
    )
    assert len(registry.commands) == 2
    assert len(registry.duplicates_skipped) == 1

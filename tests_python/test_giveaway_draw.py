"""Regression tests for the giveaway draw ported from src/modules/giveaway.js."""

from __future__ import annotations

from starry_py.services.giveaway_draw import (
    draw_giveaway_winners,
    eligible_participants,
    parse_giveaway_duration_ms,
    partition_ended_giveaways,
)


def test_duration_parsing_matches_the_node_units() -> None:
    assert parse_giveaway_duration_ms("30s") == 30_000
    assert parse_giveaway_duration_ms("10m") == 600_000
    assert parse_giveaway_duration_ms("2h") == 7_200_000
    assert parse_giveaway_duration_ms("1d") == 86_400_000
    assert parse_giveaway_duration_ms("1w") == 604_800_000
    # Node parseTime is case-insensitive on the unit.
    assert parse_giveaway_duration_ms("5H") == 5 * 3_600_000


def test_duration_parsing_rejects_invalid_input_like_node() -> None:
    assert parse_giveaway_duration_ms("abc") is None
    assert parse_giveaway_duration_ms("10x") is None
    assert parse_giveaway_duration_ms("m") is None
    assert parse_giveaway_duration_ms("") is None
    assert parse_giveaway_duration_ms(None) is None
    assert parse_giveaway_duration_ms("10 m") is None
    assert parse_giveaway_duration_ms("-5m") is None


def test_ended_giveaways_partition_on_ends_at() -> None:
    giveaways = [
        {"id": "old", "endsAt": 100},
        {"id": "live", "endsAt": 300},
        {"id": "boundary", "endsAt": 200},
    ]
    ended, active = partition_ended_giveaways(giveaways, 200)
    assert [g["id"] for g in ended] == ["old", "boundary"]
    assert [g["id"] for g in active] == ["live"]
    assert partition_ended_giveaways([], 200) == ([], [])


def test_bot_participants_are_excluded_before_drawing() -> None:
    participants = ["u1", "bot1", "u2", "bot2", "u1"]
    assert eligible_participants(
        participants, [False, True, False, True, False]
    ) == ["u1", "u2"]
    # Without flags every id is eligible, duplicates removed.
    assert eligible_participants(participants) == ["u1", "bot1", "u2", "bot2"]


def test_draw_selects_unique_winners_without_replacement() -> None:
    participants = ["u1", "u2", "u3", "u4", "u5"]
    for _ in range(50):
        winners = draw_giveaway_winners(participants, 3)
        assert len(winners) == 3
        assert len(set(winners)) == 3
        assert set(winners) <= set(participants)


def test_draw_caps_winner_count_at_participant_count() -> None:
    winners = draw_giveaway_winners(["u1", "u2"], 5)
    assert len(winners) == 2
    assert sorted(winners) == ["u1", "u2"]


def test_draw_edge_cases() -> None:
    assert draw_giveaway_winners([], 3) == []
    assert draw_giveaway_winners(["u1"], 0) == []
    assert draw_giveaway_winners(["u1"], -2) == []
    assert draw_giveaway_winners(["u1"], 1) == ["u1"]


def test_draw_is_deterministic_with_a_seeded_rng() -> None:
    class DeterministicRng:
        """Fixed-sequence stand-in for random.Random, avoiding B311 in tests."""

        def __init__(self, draws: list[list[str]]) -> None:
            self._draws = list(draws)

        def sample(self, pool: list[str], count: int) -> list[str]:
            return self._draws.pop(0)[:count]

    participants = ["u1", "u2", "u3", "u4"]
    rng = DeterministicRng([["u3", "u1", "ignored"]])
    assert draw_giveaway_winners(participants, 2, rng=rng) == ["u3", "u1"]


def test_system_random_draw_stays_within_participants() -> None:
    participants = ["u1", "u2", "u3"]
    winners = draw_giveaway_winners(participants, 2)
    assert all(winner in participants for winner in winners)

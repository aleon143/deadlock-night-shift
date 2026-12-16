"""Tests for the Team0/Team1 → amber/sapphire side mapping."""

from __future__ import annotations

import pytest

from dlns.domain import Side, side_of_team


def test_team_numbers_map_to_sides() -> None:
    assert side_of_team(0) is Side.AMBER
    assert side_of_team(1) is Side.SAPPHIRE


@pytest.mark.parametrize("side", list(Side))
def test_side_round_trips_and_has_opponent(side: Side) -> None:
    assert side_of_team(side.team_number) is side
    assert side.opponent is not side
    assert side.opponent.opponent is side


@pytest.mark.parametrize("team", [-1, 2, 3])
def test_unknown_team_number_raises(team: int) -> None:
    with pytest.raises(ValueError, match="unknown team number"):
        side_of_team(team)

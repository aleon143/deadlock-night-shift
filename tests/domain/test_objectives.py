"""Tests for the frozen objective table and objective-derived facts."""

from __future__ import annotations

import pytest

from dlns.api import MatchMetadata, Objective
from dlns.domain import (
    ObjectiveKind,
    Side,
    UnknownObjectiveError,
    first_guardian,
    objective_spec,
    taken_objectives,
)
from dlns.domain.objectives import OBJECTIVE_SPECS

G, W, B = ObjectiveKind.GUARDIAN, ObjectiveKind.WALKER, ObjectiveKind.BASE_GUARDIAN
EXPECTED_TABLE = {
    0: ("Core", ObjectiveKind.PATRON, None),
    1: ("Tier1Lane1", G, 1),
    3: ("Tier1Lane3", G, 3),
    4: ("Tier1Lane4", G, 4),
    5: ("Tier2Lane1", W, 1),
    7: ("Tier2Lane3", W, 3),
    8: ("Tier2Lane4", W, 4),
    9: ("Titan", ObjectiveKind.PATRON_PHASE, None),
    10: ("TitanShieldGenerator1", ObjectiveKind.SHRINE, None),
    11: ("TitanShieldGenerator2", ObjectiveKind.SHRINE, None),
    12: ("BarrackBossLane1", B, 1),
    14: ("BarrackBossLane3", B, 3),
    15: ("BarrackBossLane4", B, 4),
}


def _objective(raw_id: int, team: int, destroyed: int) -> Objective:
    return Objective.model_validate(
        {
            "team_objective_id": raw_id,
            "team": team,
            "destroyed_time_s": destroyed,
            "first_damage_time_s": 0,
            "creep_damage": 0,
            "player_damage": 0,
            "player_spirit_damage": None,
            "creep_damage_mitigated": None,
            "player_damage_mitigated": None,
        }
    )


def test_table_is_frozen() -> None:
    actual = {k: (s.name, s.kind, s.lane) for k, s in OBJECTIVE_SPECS.items()}
    assert actual == EXPECTED_TABLE
    assert all(raw_id == spec.raw_id for raw_id, spec in OBJECTIVE_SPECS.items())
    with pytest.raises(TypeError):
        OBJECTIVE_SPECS[2] = OBJECTIVE_SPECS[1]  # type: ignore[index]


@pytest.mark.parametrize("raw_id", [-1, 2, 6, 13, 16, 99])
def test_unknown_ids_raise(raw_id: int) -> None:
    with pytest.raises(UnknownObjectiveError, match=str(raw_id)):
        objective_spec(raw_id)


def test_every_fixture_objective_decodes(matches: dict[int, MatchMetadata]) -> None:
    for meta in matches.values():
        pairs = sorted((o.team, o.team_objective_id) for o in meta.match_info.objectives)
        assert pairs == sorted((team, raw_id) for team in (0, 1) for raw_id in EXPECTED_TABLE)


def test_first_guardian_regression_152324662(matches: dict[int, MatchMetadata]) -> None:
    """Plan §11 fixture: Team1 lost Tier1Lane1 at 442 s, so amber took the first guardian."""
    first = first_guardian(matches[152324662].match_info.objectives)
    assert first is not None
    assert (first.spec.name, first.destroyed_s) == ("Tier1Lane1", 442)
    assert (first.lost_by, first.taken_by) == (Side.SAPPHIRE, Side.AMBER)


@pytest.mark.parametrize(
    ("match_id", "name", "seconds", "taken_by"),
    [(152343093, "Tier1Lane3", 465, Side.AMBER), (38787362, "Tier1Lane3", 271, Side.AMBER)],
)
def test_first_guardian_other_fixtures(
    matches: dict[int, MatchMetadata], match_id: int, name: str, seconds: int, taken_by: Side
) -> None:
    first = first_guardian(matches[match_id].match_info.objectives)
    assert first is not None
    assert (first.spec.name, first.destroyed_s, first.taken_by) == (name, seconds, taken_by)


def test_zero_destroyed_time_means_not_destroyed() -> None:
    objectives = [_objective(1, 0, 0), _objective(5, 1, 300), _objective(3, 1, 500)]
    first = first_guardian(objectives)
    assert first is not None
    assert (first.spec.raw_id, first.taken_by) == (3, Side.AMBER)
    assert first_guardian([_objective(1, 0, 0), _objective(4, 1, 0)]) is None


def test_first_guardian_is_undecided_when_both_sides_take_one_in_the_same_second() -> None:
    assert first_guardian([_objective(4, 0, 300), _objective(1, 1, 300)]) is None


def test_two_guardians_by_one_side_in_the_same_second_still_count() -> None:
    first = first_guardian([_objective(4, 1, 300), _objective(1, 1, 300)])
    assert first is not None
    assert (first.spec.raw_id, first.taken_by) == (1, Side.AMBER)


def test_taken_objectives_are_time_ordered(matches: dict[int, MatchMetadata]) -> None:
    taken = taken_objectives(matches[152324662].match_info.objectives)
    assert len(taken) == 20
    assert [t.destroyed_s for t in taken] == sorted(t.destroyed_s for t in taken)
    assert all(t.taken_by is t.lost_by.opponent for t in taken)
    core = taken[-1]
    assert (core.spec.kind, core.lost_by, core.destroyed_s) == (
        ObjectiveKind.PATRON,
        Side.AMBER,
        2591,
    )


def test_unknown_id_in_payload_fails_loudly() -> None:
    with pytest.raises(UnknownObjectiveError):
        taken_objectives([_objective(13, 0, 100)])

"""Tests for observing a player's lane from ``match_paths`` positions."""

from __future__ import annotations

from collections import Counter, defaultdict

import pytest

from dlns.api import MatchMetadata, MatchPaths
from dlns.domain import CanonicalLane, observed_lane
from dlns.domain.lane_geometry import (
    CENTER_RIGHT_BOUNDARY_X,
    LEFT_CENTER_BOUNDARY_X,
    dominant_lane,
    lane_at_x,
)

L, C, R = CanonicalLane.LEFT, CanonicalLane.CENTER, CanonicalLane.RIGHT
# Slots 1..12 in order; established in docs/research/lane-mapping.md.
EXPECTED_OBSERVED = {
    152324662: (R, R, L, C, C, L, C, L, R, C, L, R),
    38787362: (L, R, C, C, R, L, R, C, L, R, L, C),
    152343093: (L, C, C, R, L, R, L, C, R, C, L, R),
}


def _paths(meta: MatchMetadata) -> MatchPaths:
    paths = meta.match_info.match_paths
    assert paths is not None
    return paths


def test_boundaries_are_midpoints_between_guardians() -> None:
    boundaries = (LEFT_CENTER_BOUNDARY_X, CENTER_RIGHT_BOUNDARY_X)
    assert boundaries == pytest.approx((-4883.5, 2717.0))


@pytest.mark.parametrize(
    ("x", "lane"), [(-9000.0, L), (-4884.0, L), (-4883.0, C), (0.0, C), (2717.0, C), (2718.0, R)]
)
def test_lane_at_x(x: float, lane: CanonicalLane) -> None:
    assert lane_at_x(x) is lane


def test_dominant_lane_share_threshold() -> None:
    result = dominant_lane([-8000.0, -8000.0, 0.0])
    assert result is not None
    assert result[0] is L
    assert result[1] == pytest.approx(2 / 3)
    assert dominant_lane([-8000.0, 0.0, 8000.0]) is None
    assert dominant_lane([]) is None


@pytest.mark.parametrize("match_id", sorted(EXPECTED_OBSERVED))
def test_observed_lanes_on_fixtures(matches: dict[int, MatchMetadata], match_id: int) -> None:
    meta = matches[match_id]
    paths = _paths(meta)
    observed = tuple(observed_lane(paths, slot) for slot in range(1, 13))
    assert observed == EXPECTED_OBSERVED[match_id]
    for team_slots in (range(1, 7), range(7, 13)):
        assert Counter(observed[s - 1] for s in team_slots) == {L: 2, C: 2, R: 2}


def test_observed_lane_none_when_window_is_empty(matches: dict[int, MatchMetadata]) -> None:
    assert observed_lane(_paths(matches[152324662]), 1, window_s=(400.0, 500.0)) is None


def test_assigned_lane_does_not_predict_observed_lane(
    matches: dict[int, MatchMetadata],
) -> None:
    """The evidence behind leaving ``assigned_lane`` unmapped (lane-mapping.md)."""
    seen: dict[int, set[CanonicalLane]] = defaultdict(set)
    for match_id, meta in matches.items():
        for player in meta.match_info.players:
            seen[player.assigned_lane].add(EXPECTED_OBSERVED[match_id][player.player_slot - 1])
    assert set(seen) == {1, 4, 6}
    assert all(lanes == {L, C, R} for lanes in seen.values())

"""Tests for canonical lanes and the two raw lane numberings."""

from __future__ import annotations

import pytest

from dlns.domain import (
    CanonicalLane,
    LaneMappingUnverifiedError,
    UnknownLaneError,
    lane_of_assigned_lane,
    lane_of_objective,
    objective_spec,
)
from dlns.domain.lane_geometry import GUARDIAN_WORLD_X, lane_at_x
from dlns.domain.lanes import ASSIGNED_LANE_VERIFIED, OBJECTIVE_LANES


@pytest.mark.parametrize(
    ("raw", "lane"),
    [(1, CanonicalLane.LEFT), (3, CanonicalLane.CENTER), (4, CanonicalLane.RIGHT)],
)
def test_objective_lanes(raw: int, lane: CanonicalLane) -> None:
    assert lane_of_objective(raw) is lane


@pytest.mark.parametrize("raw", [0, 2, 5, 6])
def test_unknown_objective_lane_raises(raw: int) -> None:
    with pytest.raises(UnknownLaneError):
        lane_of_objective(raw)


def test_objective_lanes_agree_with_map_geometry() -> None:
    """Each lane's guardians (both teams) sit inside that lane's x band."""
    for raw, lane in OBJECTIVE_LANES.items():
        assert objective_spec(raw).lane == raw
        assert all(lane_at_x(x) is lane for x in GUARDIAN_WORLD_X[lane])


@pytest.mark.parametrize("raw", [1, 4, 6])
def test_assigned_lane_is_not_translated(raw: int) -> None:
    assert not ASSIGNED_LANE_VERIFIED
    with pytest.raises(LaneMappingUnverifiedError, match=f"assigned_lane {raw}"):
        lane_of_assigned_lane(raw)


def test_overlapping_raw_value_four() -> None:
    """Raw 4 is ``right`` as an objective lane but is not translated as an assigned lane."""
    assert lane_of_objective(4) is CanonicalLane.RIGHT
    with pytest.raises(LaneMappingUnverifiedError):
        lane_of_assigned_lane(4)


@pytest.mark.parametrize("raw", [0, 2, 3, 5])
def test_unknown_assigned_lane_raises(raw: int) -> None:
    with pytest.raises(UnknownLaneError):
        lane_of_assigned_lane(raw)

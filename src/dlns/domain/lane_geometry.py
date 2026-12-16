"""A player's played lane, observed from early-game positions in ``match_paths``.

World coordinates have the origin at the map centre, ``+x`` towards the right of the minimap
and ``+y`` towards its top (Team1). The minimap asset (``GET /v1/assets/map``) relates the two
exactly: ``left_relative = 0.5 + x / 21504`` and ``top_relative = 0.5 - y / 21504`` (checked on
all 51 neutral camps, which carry both). Lanes are separated by vertical boundaries halfway
between the lanes' guardian (Tier 1) positions; lanes are far apart in ``x`` during laning,
so ``x`` alone classifies a position.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from statistics import fmean
from types import MappingProxyType

from dlns.api.paths import MatchPaths
from dlns.domain.lanes import CanonicalLane

GUARDIAN_WORLD_X: Mapping[CanonicalLane, tuple[float, float]] = MappingProxyType(
    {
        CanonicalLane.LEFT: (-9268.0, -8116.0),
        CanonicalLane.CENTER: (-1075.0, -1075.0),
        CanonicalLane.RIGHT: (5965.0, 7053.0),
    }
)
"""World ``x`` of (Team0, Team1) guardians per lane, from the map asset's objective positions."""

_LANE_X = {lane: fmean(xs) for lane, xs in GUARDIAN_WORLD_X.items()}
LEFT_CENTER_BOUNDARY_X = (_LANE_X[CanonicalLane.LEFT] + _LANE_X[CanonicalLane.CENTER]) / 2
CENTER_RIGHT_BOUNDARY_X = (_LANE_X[CanonicalLane.CENTER] + _LANE_X[CanonicalLane.RIGHT]) / 2

LANING_WINDOW_S = (60.0, 300.0)
"""Game-time window used to observe lanes: after the walk out, before rotations start."""

MIN_SHARE = 0.6
"""Smallest share of window samples in one lane for that lane to count as observed."""


def lane_at_x(x: float) -> CanonicalLane:
    """Classify a world ``x`` coordinate into a canonical lane band."""
    if x < LEFT_CENTER_BOUNDARY_X:
        return CanonicalLane.LEFT
    if x > CENTER_RIGHT_BOUNDARY_X:
        return CanonicalLane.RIGHT
    return CanonicalLane.CENTER


def dominant_lane(
    xs: Iterable[float], min_share: float = MIN_SHARE
) -> tuple[CanonicalLane, float] | None:
    """Return the lane holding most positions and its share, or ``None`` below ``min_share``."""
    counts = Counter(lane_at_x(x) for x in xs)
    total = counts.total()
    if total == 0:
        return None
    lane, hits = counts.most_common(1)[0]
    share = hits / total
    return (lane, share) if share >= min_share else None


def observed_lane(
    paths: MatchPaths,
    player_slot: int,
    window_s: tuple[float, float] = LANING_WINDOW_S,
    min_share: float = MIN_SHARE,
) -> CanonicalLane | None:
    """The lane a player spent most of the laning window in, or ``None`` if not clear-cut."""
    positions = paths.world_positions(player_slot, *window_s)
    result = dominant_lane((x for x, _ in positions), min_share)
    return result[0] if result else None

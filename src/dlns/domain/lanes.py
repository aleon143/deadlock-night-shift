"""Canonical lanes: ``left``, ``center`` and ``right`` as seen on the broadcast minimap.

The minimap has amber (Team0) at the bottom. Two raw numberings exist in the API:

* objective lanes (``Tier1Lane1`` …): 1 = left, 3 = center, 4 = right (verified);
* player ``assigned_lane`` (1/4/6): **not a played-lane indicator** in Night Shift lobbies.
  On three matches the value did not predict where players laned, and players sharing a
  value split across lanes, so no relabelling can fix it (``docs/research/lane-mapping.md``).
  :func:`lane_of_assigned_lane` therefore always raises; use
  ``dlns.domain.lane_geometry.observed_lane`` to get a player's lane from positions.

Note the overlap: raw ``4`` is ``right`` as an objective lane but means nothing usable as a
player ``assigned_lane``.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType


class CanonicalLane(StrEnum):
    """A lane as seen on the broadcast minimap (amber at the bottom)."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class UnknownLaneError(ValueError):
    """Raised for a raw lane number outside the known numbering."""


class LaneMappingUnverifiedError(LookupError):
    """Raised when asked to translate a raw value whose meaning is not established."""


OBJECTIVE_LANES: Mapping[int, CanonicalLane] = MappingProxyType(
    {1: CanonicalLane.LEFT, 3: CanonicalLane.CENTER, 4: CanonicalLane.RIGHT}
)
"""Raw objective lane → canonical lane (hand labels on Shift #06 map 2, map asset geometry)."""

ASSIGNED_LANE_VALUES = frozenset({1, 4, 6})
"""Raw ``assigned_lane`` values seen in payloads; known values, unknown meaning."""

ASSIGNED_LANE_VERIFIED = False
"""Whether a player ``assigned_lane`` → canonical lane mapping is established (it is not)."""


def lane_of_objective(raw_lane: int) -> CanonicalLane:
    """Translate a raw objective lane (1/3/4) to its canonical lane."""
    try:
        return OBJECTIVE_LANES[raw_lane]
    except KeyError:
        raise UnknownLaneError(f"unknown objective lane {raw_lane!r}") from None


def lane_of_assigned_lane(raw_lane: int) -> CanonicalLane:
    """Translate a player ``assigned_lane``; always raises until a mapping is verified.

    Raises :class:`UnknownLaneError` for values never seen and
    :class:`LaneMappingUnverifiedError` for the known values 1, 4 and 6.
    """
    if raw_lane not in ASSIGNED_LANE_VALUES:
        raise UnknownLaneError(f"unknown assigned_lane {raw_lane!r}")
    raise LaneMappingUnverifiedError(
        f"assigned_lane {raw_lane} does not identify a played lane; "
        "use dlns.domain.lane_geometry.observed_lane instead"
    )

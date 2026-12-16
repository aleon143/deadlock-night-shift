"""Decoding of numeric ``team_objective_id`` values and objective-derived facts.

The per-match metadata endpoint gives objectives as numbers; the bulk endpoint
(``/v1/matches/metadata?include_objectives=true``) gives the same objectives by name. The table
below was built by matching the two on (team, destroyed_time_s, first_damage_time_s,
player_damage) for matches 152324662, 152343093 and 38787362; every id resolved to exactly one
name in at least one match and no match contradicted it (see
``docs/research/lane-mapping.md``). Ids 2, 6 and 13 never occur on the current three-lane map
(presumably the retired lane 2) and are deliberately unknown.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from dlns.api.match import Objective
from dlns.domain.sides import Side, side_of_team


class ObjectiveKind(StrEnum):
    """What an objective is, in broadcast vocabulary."""

    GUARDIAN = "guardian"
    WALKER = "walker"
    BASE_GUARDIAN = "base_guardian"
    SHRINE = "shrine"
    PATRON_PHASE = "patron_phase"
    PATRON = "patron"


@dataclass(frozen=True, slots=True)
class ObjectiveSpec:
    """Decoded meaning of one raw ``team_objective_id``.

    ``lane`` is the raw objective lane number (1, 3 or 4) or ``None`` for base objectives;
    translate it with ``dlns.domain.lanes.lane_of_objective``.
    """

    raw_id: int
    name: str
    kind: ObjectiveKind
    lane: int | None


class UnknownObjectiveError(ValueError):
    """Raised for a ``team_objective_id`` that is not in the frozen table."""


def _spec(raw_id: int, name: str, kind: ObjectiveKind, lane: int | None = None) -> ObjectiveSpec:
    return ObjectiveSpec(raw_id=raw_id, name=name, kind=kind, lane=lane)


_K = ObjectiveKind
OBJECTIVE_SPECS: Mapping[int, ObjectiveSpec] = MappingProxyType(
    {
        spec.raw_id: spec
        for spec in (
            _spec(0, "Core", _K.PATRON),
            _spec(1, "Tier1Lane1", _K.GUARDIAN, 1),
            _spec(3, "Tier1Lane3", _K.GUARDIAN, 3),
            _spec(4, "Tier1Lane4", _K.GUARDIAN, 4),
            _spec(5, "Tier2Lane1", _K.WALKER, 1),
            _spec(7, "Tier2Lane3", _K.WALKER, 3),
            _spec(8, "Tier2Lane4", _K.WALKER, 4),
            _spec(9, "Titan", _K.PATRON_PHASE),
            _spec(10, "TitanShieldGenerator1", _K.SHRINE),
            _spec(11, "TitanShieldGenerator2", _K.SHRINE),
            _spec(12, "BarrackBossLane1", _K.BASE_GUARDIAN, 1),
            _spec(14, "BarrackBossLane3", _K.BASE_GUARDIAN, 3),
            _spec(15, "BarrackBossLane4", _K.BASE_GUARDIAN, 4),
        )
    }
)
"""Frozen ``team_objective_id`` → :class:`ObjectiveSpec` table."""


def objective_spec(raw_id: int) -> ObjectiveSpec:
    """Decode a raw ``team_objective_id``; raise :class:`UnknownObjectiveError` if unmapped."""
    try:
        return OBJECTIVE_SPECS[raw_id]
    except KeyError:
        raise UnknownObjectiveError(f"unknown team_objective_id {raw_id!r}") from None


@dataclass(frozen=True, slots=True)
class ObjectiveTaken:
    """An objective destroyed during a match, seen from the side that took it."""

    spec: ObjectiveSpec
    lost_by: Side
    taken_by: Side
    destroyed_s: int


def taken_objectives(objectives: Iterable[Objective]) -> list[ObjectiveTaken]:
    """Destroyed objectives in time order; ``destroyed_time_s == 0`` (not destroyed) is skipped.

    The raw ``team`` is the owner, so the side that took the objective is its opponent.
    """
    taken = [
        ObjectiveTaken(
            spec=objective_spec(o.team_objective_id),
            lost_by=side_of_team(o.team),
            taken_by=side_of_team(o.team).opponent,
            destroyed_s=o.destroyed_time_s,
        )
        for o in objectives
        if o.destroyed
    ]
    return sorted(taken, key=lambda t: (t.destroyed_s, t.spec.raw_id))


def first_guardian(objectives: Iterable[Objective]) -> ObjectiveTaken | None:
    """The first destroyed objective of kind ``guardian`` (plan §11), or ``None`` if undecided.

    Undecided means that no guardian fell, or that both sides took one in the same second (times
    are whole seconds, so nobody was first). The SQL view ``v_first_guardian`` uses the same rule.
    """
    guardians = [t for t in taken_objectives(objectives) if t.spec.kind is ObjectiveKind.GUARDIAN]
    earliest = [t for t in guardians if t.destroyed_s == guardians[0].destroyed_s]
    return earliest[0] if len({t.taken_by for t in earliest}) == 1 else None

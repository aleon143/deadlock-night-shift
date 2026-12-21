"""Win-probability series of a match and its key moments (the largest swings).

The series starts at the model's prior (50 %) at 0:00 and has one point per snapshot the model
may see. Souls are only sampled at the snapshots (3:00, 6:00, 9:00, 12:00, 15:00, then every five
minutes), so a **moment** is the stretch between two consecutive points: the change in amber's
probability over it is the **swing**, credited to the side it favours. The key moments of a
match are its largest swings of at least :data:`MIN_SWING` (at most :data:`MAX_MOMENTS`), each
with what happened in that stretch: kills per side, structures destroyed and Mid Boss claims.
The model sees all of it together, so a moment names what happened, not which event caused the
swing.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

from dlns.winprob.model import FrozenModel
from dlns.winprob.timeline import MidBossClaim, Structure, Timeline, iter_states

#: Smallest swing (as a probability) that counts as a key moment: 10 percentage points.
MIN_SWING = 0.10
#: Key moments listed per match.
MAX_MOMENTS = 3


@dataclass(frozen=True)
class Point:
    """Amber's win probability at a game time, and the soul lead then (0 at 0:00)."""

    t_s: int
    p_amber: float
    lead: int


@dataclass(frozen=True)
class Moment:
    """One stretch ``(from_s, to_s]`` between two consecutive points."""

    rank: int
    start: Point
    end: Point
    kills: dict[str, int]  # side -> kills its players made in the stretch (not non-hero units)
    structures: tuple[Structure, ...]
    mid_boss: tuple[MidBossClaim, ...]  # claims credited in the stretch

    @property
    def swing(self) -> float:
        """Change in amber's probability; negative favours sapphire."""
        return self.end.p_amber - self.start.p_amber

    @property
    def side(self) -> str:
        """The side the swing favours."""
        return "amber" if self.swing > 0 else "sapphire"


def series(model: FrozenModel, timeline: Timeline) -> tuple[Point, ...]:
    """The prior at 0:00, then amber's probability at every snapshot the model may see."""
    points = [Point(0, model.prior_amber, 0)]
    for index, state in iter_states(timeline):
        points.append(
            Point(timeline.sample_times[index], model.p_amber(state), timeline.lead_at(index))
        )
    return tuple(points)


#: Digits a swing is rounded to before it is compared, so float noise (0.6 - 0.5 is
#: 0.09999999999999998) neither drops an exact 10-point swing nor reorders equal ones.
SWING_DIGITS = 9


def _swing(a: Point, b: Point) -> float:
    return round(abs(b.p_amber - a.p_amber), SWING_DIGITS)


def largest_swing(points: tuple[Point, ...]) -> float | None:
    """The largest absolute swing between consecutive points, or ``None`` with one point."""
    # Pick by the normalised swing, return the raw one: the record and the key moment then
    # round the same number (Codex F18 r2).
    pairs = list(pairwise(points))
    if not pairs:
        return None
    a, b = max(pairs, key=lambda ab: _swing(*ab))
    return abs(b.p_amber - a.p_amber)


def key_moments(points: tuple[Point, ...], timeline: Timeline) -> list[Moment]:
    """The largest swings of at least :data:`MIN_SWING`, largest first (ties: earlier first)."""
    stretches = [
        (_swing(a, b), a.t_s, a, b) for a, b in pairwise(points) if _swing(a, b) >= MIN_SWING
    ]
    stretches.sort(key=lambda s: (-s[0], s[1]))
    moments = []
    for rank, (_, _, start, end) in enumerate(stretches[:MAX_MOMENTS], start=1):
        moments.append(
            Moment(
                rank=rank,
                start=start,
                end=end,
                kills={
                    side: sum(
                        1
                        for d in timeline.deaths
                        if d.killer_side == side != d.side and start.t_s < d.t_s <= end.t_s
                    )
                    for side in ("amber", "sapphire")
                },
                structures=tuple(s for s in timeline.structures if start.t_s < s.t_s <= end.t_s),
                mid_boss=tuple(c for c in timeline.mid_boss if start.t_s < c.credited_s <= end.t_s),
            )
        )
    return moments

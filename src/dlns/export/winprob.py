"""Win probability and key moments for the match pages, and each match's largest swing.

Computed once per export from the database with the frozen model (``dlns.winprob``) and read by
the match pages (``win_probability``, ``key_moments``) and the leaderboards (record
``biggest_swing``). Probabilities are written with :data:`DIGITS` decimals; swings are computed
from the unrounded values and written in whole percentage points.
"""

from __future__ import annotations

import duckdb

from dlns.export.common import JsonObject, maybe
from dlns.export.refs import Refs
from dlns.winprob.credit import Credits, PlayerCredit
from dlns.winprob.model import FrozenModel
from dlns.winprob.moments import Moment, Point, key_moments, largest_swing, series
from dlns.winprob.timeline import Timeline, load_timelines

#: Decimals of a probability in the payload.
DIGITS = 4


def percentage_points(swing: float) -> int:
    """``|swing|`` in whole percentage points, halves rounded up (0.105 -> 11)."""
    return int(abs(swing) * 100 + 0.5)


def _point(point: Point) -> JsonObject:
    return {"t_s": point.t_s, "amber": round(point.p_amber, DIGITS), "lead": point.lead}


def _player(credit: PlayerCredit, refs: Refs) -> JsonObject:
    return {
        "player": refs.player(credit.account_id),
        "hero": refs.hero(credit.hero_id),
        "kills": credit.kills,
        "assists": credit.assists,
        "souls": credit.souls,
    }


def _moment(moment: Moment, players: list[PlayerCredit], refs: Refs) -> JsonObject:
    return {
        "rank": moment.rank,
        "side": moment.side,
        "swing_pp": percentage_points(moment.swing),
        "start": _point(moment.start),
        "end": _point(moment.end),
        "kills": dict(moment.kills),
        "objectives": [
            {
                "kind": s.kind,
                "lane": maybe(s.lane, "not_applicable"),
                "taken_by_side": s.taken_by_side,
                "t_s": s.t_s,
            }
            for s in moment.structures
        ],
        "mid_boss": [{"claimed_by_side": c.claimed_by_side, "t_s": c.t_s} for c in moment.mid_boss],
        "top_players": [_player(p, refs) for p in players],
    }


class WinProbabilities:
    """Series and key moments of every counted match whose timeline is complete."""

    def __init__(self, con: duckdb.DuckDBPyConnection, model: FrozenModel | None = None) -> None:
        self.model = model or FrozenModel.load()
        self._series: dict[int, tuple[Point, ...]] = {}
        self._moments: dict[int, list[Moment]] = {}
        self._credits = Credits(con)
        for match_id, timeline in load_timelines(con).items():
            if isinstance(timeline, Timeline):
                points = series(self.model, timeline)
                self._series[match_id] = points
                self._moments[match_id] = key_moments(points, timeline)

    def win_probability(self, match_id: int) -> JsonObject:
        """The ``win_probability`` section: the series, or ``not_recorded``."""
        points = self._series.get(match_id)
        if points is None:
            return maybe(None, "not_recorded")
        return maybe(
            {
                "model": {"name": self.model.name, "version": self.model.version},
                "points": [_point(p) for p in points],
            },
            "not_recorded",
        )

    def key_moments(self, match_id: int, refs: Refs) -> list[JsonObject]:
        """The ``key_moments`` section (empty without a series or a large enough swing)."""
        return [
            _moment(m, self._credits.top_players(match_id, m), refs)
            for m in self._moments.get(match_id, [])
        ]

    @property
    def series_by_match(self) -> dict[int, tuple[Point, ...]]:
        """Every match's series (prior and snapshots), by match id."""
        return self._series

    def largest_swing_pp(self, match_id: int) -> int | None:
        """The match's largest swing in percentage points, or ``None`` without a series."""
        points = self._series.get(match_id)
        swing = None if points is None else largest_swing(points)
        return None if swing is None else percentage_points(swing)

    def largest_swings_pp(self) -> dict[int, int | None]:
        """:meth:`largest_swing_pp` of every match with a series."""
        return {match_id: self.largest_swing_pp(match_id) for match_id in sorted(self._series)}

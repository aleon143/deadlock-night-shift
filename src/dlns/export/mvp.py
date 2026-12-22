"""The MVP of a match and of a series.

A match's MVP is the game's own pick when it made one (every counted match since January 2026),
else our estimate; the SQL view ``v_match_mvp`` decides, and ``source`` says which it is.

A series' MVP is one player of the team that won it, chosen among that team's match MVPs:

1. the most match MVPs in the series;
2. then the most second places, then third places, in the game's own ranking;
3. then the most takedowns (kills + assists) for the team over the series;
4. then the most souls, then the lower account id, so the answer never depends on row order.

A series without a counted result has none, nor has one with a played game that is not
``eligible`` (its players or its teams are unknown): the missing game could change the answer.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import duckdb

from dlns.export.common import JsonObject, fetch_dicts
from dlns.export.refs import Refs

PICKS_SQL = "SELECT * FROM v_match_mvp ORDER BY match_id"

LINES_SQL = """
SELECT pm.match_id, pm.account_id, pm.team_id, pm.kills + pm.assists AS takedowns,
    pm.net_worth, pm.mvp_rank
FROM player_match AS pm
WHERE pm.team_id IS NOT NULL AND pm.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY pm.match_id, pm.player_slot
"""


@dataclass(frozen=True)
class MatchMvp:
    """The MVP of one match; ``team_id`` is ``None`` when the registry does not know the sides."""

    match_id: int
    account_id: int
    hero_id: int
    side: str
    team_id: str | None
    source: str

    def as_json(self, refs: Refs) -> JsonObject:
        """``page-match.mvp``."""
        return {
            "player": refs.player(self.account_id),
            "hero": refs.hero(self.hero_id),
            "side": self.side,
            "source": self.source,
        }


@dataclass(frozen=True)
class PlayerLine:
    """What the series tie-breaks read of one player's match."""

    account_id: int
    team_id: str
    takedowns: int
    souls: int
    mvp_rank: int | None


@dataclass(frozen=True)
class SeriesMvp:
    """The MVP of one series: how many of its counted games they were MVP of."""

    account_id: int
    team_id: str
    match_mvps: int
    games: int
    estimated: bool

    def as_json(self, refs: Refs) -> JsonObject:
        """``defs.schema.json#/$defs/series_mvp``."""
        return {
            "player": refs.player(self.account_id),
            "team": refs.team(self.team_id),
            "match_mvps": self.match_mvps,
            "games": self.games,
            "estimated": self.estimated,
        }


@dataclass(frozen=True)
class Mvps:
    """Every match MVP and player line, read once."""

    by_match: Mapping[int, MatchMvp]
    lines: Mapping[int, list[PlayerLine]]

    @classmethod
    def load(cls, con: duckdb.DuckDBPyConnection) -> Mvps:
        """Read the picks and lines of every counted match."""
        lines: dict[int, list[PlayerLine]] = defaultdict(list)
        for row in fetch_dicts(con, LINES_SQL):
            lines[row["match_id"]].append(
                PlayerLine(
                    row["account_id"],
                    row["team_id"],
                    row["takedowns"],
                    row["net_worth"],
                    row["mvp_rank"],
                )
            )
        picks = {row["match_id"]: MatchMvp(**row) for row in fetch_dicts(con, PICKS_SQL)}
        return cls(picks, dict(lines))

    def of_series(self, winner: str | None, match_ids: Iterable[int]) -> SeriesMvp | None:
        """The MVP of a series won by ``winner`` over these counted games (rule above)."""
        matches = list(match_ids)
        if winner is None:
            return None
        picks = [self.by_match[m] for m in matches]
        mvps: dict[int, int] = defaultdict(int)
        for pick in picks:
            if pick.team_id == winner:
                mvps[pick.account_id] += 1
        if not mvps:
            return None
        lines = [line for m in matches for line in self.lines[m] if line.team_id == winner]

        def merit(account: int) -> tuple[int, ...]:
            own = [line for line in lines if line.account_id == account]
            return (
                mvps[account],
                sum(line.mvp_rank == 2 for line in own),
                sum(line.mvp_rank == 3 for line in own),
                sum(line.takedowns for line in own),
                sum(line.souls for line in own),
                -account,
            )

        best = max(mvps, key=merit)
        # Estimated as soon as one game's MVP is: that game took part in the choice.
        estimated = any(pick.source == "estimated" for pick in picks)
        return SeriesMvp(best, winner, mvps[best], len(matches), estimated)


def player_mvps(
    rows: Iterable[JsonObject], series: Iterable[SeriesMvp], account_id: int
) -> JsonObject:
    """``page-player.mvps``: match and series MVPs of one player, and how many are estimates."""
    own = list(rows)
    won = [s for s in series if s.account_id == account_id]
    return {
        "match": sum(row["mvp"] for row in own),
        "match_estimated": sum(row["mvp_estimated"] for row in own),
        "series": len(won),
        "series_estimated": sum(s.estimated for s in won),
    }

"""Series scores, results and game strips, from the registry rule applied to database rows.

The result rule lives in :mod:`dlns.registry.series_result`; this module rebuilds the registry
models from the curated tables so the exporter applies exactly that rule instead of a second
copy in SQL.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import duckdb

from dlns.domain.sides import Side
from dlns.export.common import JsonObject, fetch_dicts
from dlns.export.refs import Refs
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game, Series
from dlns.registry.series_result import (
    SeriesResult,
    eligible_game_winners,
    missing_game_numbers,
    series_result,
)


@dataclass(frozen=True)
class SeriesRecord:
    """One series with its registered games and the API outcome of their matches."""

    series: Series
    games: list[Game] = field(default_factory=list)
    winning_side: dict[int, Side] = field(default_factory=dict)
    duration_s: dict[int, int] = field(default_factory=dict)

    def score(self) -> tuple[int, int]:
        """Eligible game wins of team A and team B."""
        wins = Counter(eligible_game_winners(self.games, self.winning_side))
        return wins[self.series.team_a], wins[self.series.team_b]

    def result(self) -> SeriesResult:
        """The plan section 11 result: awarded, inferred or unresolved with a reason."""
        winners = eligible_game_winners(self.games, self.winning_side)
        return series_result(self.series, winners, missing_game_numbers(self.games))

    def strip(self, refs: Refs) -> list[JsonObject]:
        """Every game of the series as ``defs.schema.json#/$defs/game_summary``.

        A winner needs both teams, so only ``eligible`` games name one; a game without match
        data has no winning side either.
        """
        return [self._summary(game, refs) for game in self.games]

    def _summary(self, game: Game, refs: Refs) -> JsonObject:
        summary: JsonObject = {
            "game_key": game.game_key,
            "game_number": game.game_number,
            "match_id": game.match_id,
            "status": str(game.status),
            "winning_side": None,
            "winner": None,
            "duration_s": None,
        }
        match_id = game.match_id
        if match_id is None or match_id not in self.winning_side:
            return summary
        side = self.winning_side[match_id]
        if game.status in (GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES):
            summary["winning_side"] = str(side)
        if game.status is GameStatus.ELIGIBLE:
            summary["winner"] = refs.team(game.team_on(side))
            summary["duration_s"] = self.duration_s[match_id]
        return summary


def load_series(con: duckdb.DuckDBPyConnection) -> dict[str, SeriesRecord]:
    """Every series keyed by id, games in game-number order."""
    records = {
        row["series_id"]: SeriesRecord(
            Series(
                series_id=row["series_id"],
                event_id=row["event_id"],
                region=row["region"],
                stage=row["stage"],
                team_a=row["team_a"],
                team_b=row["team_b"],
                format=row["format"],
                status=row["status"],
                awarded_winner=row["awarded_winner"],
                vod=row["vod_url"],
            )
        )
        for row in fetch_dicts(con, "SELECT * FROM series ORDER BY series_id")
    }
    games = fetch_dicts(
        con,
        """
        SELECT g.*, m.winning_side, m.duration_s
        FROM game AS g
        LEFT JOIN match AS m ON m.match_id = g.match_id
        WHERE g.series_id IS NOT NULL
        ORDER BY g.series_id, g.game_number, g.game_key
        """,
    )
    for row in games:
        record = records[row["series_id"]]
        record.games.append(_game(row))
        if row["winning_side"] is not None:
            record.winning_side[row["match_id"]] = Side(row["winning_side"])
            record.duration_s[row["match_id"]] = row["duration_s"]
    return records


def _game(row: JsonObject) -> Game:
    return Game(
        game_key=row["game_key"],
        event_id=row["event_id"],
        series_id=row["series_id"],
        game_number=row["game_number"],
        match_id=row["match_id"],
        amber_team=row["amber_team_id"],
        sapphire_team=row["sapphire_team_id"],
        status=row["status"],
        source=row["source"],
        source_ref=row["source_ref"],
        vod=row["vod_url"],
        reported_winner=row["reported_winner"],
        note=row["note"],
    )

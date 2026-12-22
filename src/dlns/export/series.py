"""Series scores, results and game strips, from the registry rule applied to database rows.

The result rule lives in :mod:`dlns.registry.series_result`; this module rebuilds the registry
models from the curated tables so the exporter applies exactly that rule instead of a second
copy in SQL.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field

import duckdb

from dlns.domain.sides import Side
from dlns.export.common import JsonObject, fetch_dicts, utc_sql
from dlns.export.mvp import Mvps, SeriesMvp
from dlns.export.refs import Refs
from dlns.registry.enums import GameStatus, SeriesStatus
from dlns.registry.models import Game, Series
from dlns.registry.series_result import (
    ResultBasis,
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
    #: RFC 3339 UTC start time of each match that has data.
    start_time: dict[int, str] = field(default_factory=dict)
    #: Match MVPs of the whole database, shared by every record; ``None`` in hand-built records.
    mvps: Mvps | None = None

    def score(self) -> tuple[int, int]:
        """Eligible game wins of team A and team B."""
        wins = Counter(eligible_game_winners(self.games, self.winning_side))
        return wins[self.series.team_a], wins[self.series.team_b]

    def result(self) -> SeriesResult:
        """The plan section 11 result: awarded, inferred or unresolved with a reason."""
        winners = eligible_game_winners(self.games, self.winning_side)
        return series_result(self.series, winners, missing_game_numbers(self.games))

    def counted_match_ids(self) -> list[int] | None:
        """Matches of the played games; ``None`` when one of them is not ``eligible``."""
        unplayed = (GameStatus.FORFEIT, GameStatus.REJECTED)
        played = [g for g in self.games if g.status not in unplayed]
        if any(g.status is not GameStatus.ELIGIBLE for g in played):
            return None
        return [g.match_id for g in played if g.match_id is not None]

    def mvp(self) -> SeriesMvp | None:
        """The series' MVP (:mod:`dlns.export.mvp`); ``None`` when a played game is not eligible."""
        matches = self.counted_match_ids()
        if self.mvps is None or matches is None:
            return None
        return self.mvps.of_series(self.result().winner, matches)

    def strip(self, refs: Refs) -> list[JsonObject]:
        """Every game of the series as ``defs.schema.json#/$defs/game_summary``.

        A winner needs both teams, so only ``eligible`` games name one; a game without match
        data has no winning side either.
        """
        return [game_summary(game, self.winning_side, self.duration_s, refs) for game in self.games]

    def first_start_time(self) -> str | None:
        """Start of the earliest game with match data, ``None`` before any game was played."""
        return min(self.start_time.values(), default=None)

    def as_of(self, cutoff: str | None) -> SeriesRecord:
        """The series as it stood at ``cutoff``: only games that started before it.

        A series with every game started before ``cutoff`` (or a ``None`` cutoff) is returned
        unchanged. Otherwise it was still being played at the cutoff: games starting at or
        after it are dropped, and so are games without match data numbered after the first
        dropped game (games without data numbered before it stay in the strip). The series is
        then ``in_progress`` with no awarded winner, so it has no counted result
        (:func:`series_result`), and its score, strip and result use the kept games only.
        """
        if cutoff is None:
            return self
        later = {m for m, start in self.start_time.items() if start >= cutoff}
        if not later:
            return self
        cut_numbers = [
            g.game_number for g in self.games if g.match_id in later and g.game_number is not None
        ]
        first_cut = min(cut_numbers, default=None)

        def kept(game: Game) -> bool:
            if game.match_id is not None and game.match_id in self.start_time:
                return game.match_id not in later
            return (
                first_cut is not None
                and game.game_number is not None
                and game.game_number < first_cut
            )

        games = [g for g in self.games if kept(g)]
        ids = {g.match_id for g in games if g.match_id is not None}
        return SeriesRecord(
            self.series.model_copy(
                update={"status": SeriesStatus.IN_PROGRESS, "awarded_winner": None}
            ),
            games,
            {m: s for m, s in self.winning_side.items() if m in ids},
            {m: d for m, d in self.duration_s.items() if m in ids},
            {m: t for m, t in self.start_time.items() if m in ids},
            self.mvps,
        )

    def summary(self, refs: Refs) -> JsonObject:
        """``defs.schema.json#/$defs/series_summary``: teams, score, counted result, games.

        ``result_source`` is ``none`` for an unresolved series, which then counts in no series
        record, standings or head-to-head (plan section 11).
        """
        result = self.result()
        team_a, team_b = self.score()
        mvp = self.mvp()
        source = {
            ResultBasis.AWARDED: "awarded",
            ResultBasis.INFERRED: "inferred",
            ResultBasis.UNRESOLVED: "none",
        }[result.basis]
        return {
            "series_id": self.series.series_id,
            "event": refs.event(self.series.event_id),
            "region": None if self.series.region is None else str(self.series.region),
            "stage": str(self.series.stage),
            "format": str(self.series.format),
            "status": str(self.series.status),
            "team_a": refs.team(self.series.team_a),
            "team_b": refs.team(self.series.team_b),
            "score": {"team_a": team_a, "team_b": team_b},
            "winner": refs.team(result.winner),
            "result_source": source,
            "mvp": None if mvp is None else mvp.as_json(refs),
            "first_start_time": self.first_start_time(),
            "games": self.strip(refs),
        }


def game_summary(
    game: Game, winning_side: Mapping[int, Side], duration_s: Mapping[int, int], refs: Refs
) -> JsonObject:
    """``defs.schema.json#/$defs/game_summary`` of one game, grouped or not.

    A winner needs both teams, so only ``eligible`` games name one; a game without match
    data has no winning side either.
    """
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
    if match_id is None or match_id not in winning_side:
        return summary
    side = winning_side[match_id]
    if game.status in (GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES):
        summary["winning_side"] = str(side)
    if game.status is GameStatus.ELIGIBLE:
        summary["winner"] = refs.team(game.team_on(side))
        summary["duration_s"] = duration_s[match_id]
    return summary


def load_series(con: duckdb.DuckDBPyConnection) -> dict[str, SeriesRecord]:
    """Every series keyed by id, games in game-number order."""
    mvps = Mvps.load(con)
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
            ),
            mvps=mvps,
        )
        for row in fetch_dicts(con, "SELECT * FROM series ORDER BY series_id")
    }
    games = fetch_dicts(
        con,
        f"""
        SELECT g.*, m.winning_side, m.duration_s, {utc_sql("m.start_time")} AS start_time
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
            record.start_time[row["match_id"]] = row["start_time"]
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


def ungrouped_games(con: duckdb.DuckDBPyConnection, refs: Refs) -> dict[str, list[JsonObject]]:
    """``game_summary`` of every game without a series, by event, in start order.

    Games without match data have no start and come last, by game key.
    """
    rows = fetch_dicts(
        con,
        """
        SELECT g.*, m.winning_side, m.duration_s
        FROM game AS g
        LEFT JOIN match AS m ON m.match_id = g.match_id
        WHERE g.series_id IS NULL
        ORDER BY g.event_id, m.start_time NULLS LAST, g.game_key
        """,
    )
    games: dict[str, list[JsonObject]] = {}
    for row in rows:
        side = {} if row["winning_side"] is None else {row["match_id"]: Side(row["winning_side"])}
        duration = {} if row["duration_s"] is None else {row["match_id"]: row["duration_s"]}
        summary = game_summary(_game(row), side, duration, refs)
        games.setdefault(row["event_id"], []).append(summary)
    return games

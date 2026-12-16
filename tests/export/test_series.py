"""Series scores, results and strips follow dlns.registry.series_result."""

from __future__ import annotations

import duckdb
from db.conftest import M1, M2

from dlns.domain.sides import Side
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord, load_series
from dlns.registry.models import Game, Series
from dlns.registry.series_result import ResultBasis

SERIES = "shift06-finals-auskr-focus"


def _series(status: str, awarded: str | None = None) -> Series:
    return Series(
        series_id=SERIES,
        event_id="shift06",
        stage="finals",
        team_a="auskr",
        team_b="team-focus",
        format="bo3",
        status=status,
        awarded_winner=awarded,
    )


def _game(number: int, match_id: int | None, status: str, amber: str | None) -> Game:
    sapphire = {"auskr": "team-focus", "team-focus": "auskr"}.get(amber or "")
    return Game(
        game_key=f"{SERIES}-g{number}",
        event_id="shift06",
        series_id=SERIES,
        game_number=number,
        match_id=match_id,
        amber_team=amber,
        sapphire_team=sapphire,
        status=status,
        source="manual",
    )


def test_toy_series_is_loaded_from_the_database(toy_db: duckdb.DuckDBPyConnection) -> None:
    record = load_series(toy_db)[SERIES]
    assert [g.match_id for g in record.games] == [M1, M2]
    assert record.winning_side == {M1: Side.SAPPHIRE, M2: Side.AMBER}
    assert record.score() == (0, 2)
    result = record.result()
    assert (result.winner, result.basis) == (None, ResultBasis.UNRESOLVED)


def test_completed_series_is_inferred() -> None:
    games = [_game(1, M1, "eligible", "auskr"), _game(2, M2, "eligible", "team-focus")]
    record = SeriesRecord(
        _series("completed"), games, {M1: Side.SAPPHIRE, M2: Side.AMBER}, {M1: 2591, M2: 1800}
    )
    result = record.result()
    assert (result.winner, result.basis) == ("team-focus", ResultBasis.INFERRED)


def test_awarded_forfeit_counts_no_games() -> None:
    record = SeriesRecord(_series("completed", awarded="auskr"), [_game(1, None, "forfeit", None)])
    assert record.score() == (0, 0)
    assert record.result().basis is ResultBasis.AWARDED


def test_strip_names_winners_of_eligible_games_only(toy_db: duckdb.DuckDBPyConnection) -> None:
    games = [
        _game(1, M1, "eligible_no_sides", None),
        _game(2, M2, "pending_api", "team-focus"),
        _game(3, None, "forfeit", None),
    ]
    record = SeriesRecord(_series("in_progress"), games, {M1: Side.SAPPHIRE}, {M1: 2591})
    strip = record.strip(Refs(toy_db, {}))
    assert [(g["winning_side"], g["winner"], g["duration_s"]) for g in strip] == [
        ("sapphire", None, None),
        (None, None, None),
        (None, None, None),
    ]

"""The MVP of a match (view ``v_match_mvp``) and of a series (``dlns.export.mvp``)."""

from __future__ import annotations

import json
import runpy
from dataclasses import replace
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import M1, M1_PLAYERS, M2, M3, M4

from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.leaderboards import BOARDS
from dlns.export.mvp import MatchMvp, Mvps, PlayerLine, SeriesMvp, player_mvps
from dlns.export.series import load_series
from dlns.registry.enums import GameStatus, SeriesStatus

from .conftest import GENERATED_AT

agreement = runpy.run_path(str(Path(__file__).parents[2] / "tools/mvp_agreement.py"))["agreement"]
SERIES = "shift06-finals-auskr-focus"
SLOT = {slot: account for account, slot, *_ in M1_PLAYERS}


def _picks(con: duckdb.DuckDBPyConnection) -> dict[int, tuple[int, str]]:
    return {m: (p.account_id, p.source) for m, p in Mvps.load(con).by_match.items()}


def _set(con: duckdb.DuckDBPyConnection, match_id: int, slot: int, change: str) -> None:
    con.execute(
        f"UPDATE player_match SET {change} WHERE match_id = ? AND player_slot = ?",
        [match_id, slot],
    )


# ── A match's MVP ───────────────────────────────────────────────────────────


def test_estimate_is_the_winners_best_player_by_mvp_points(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    picks = _picks(toy_db)
    # M1 (sapphire won), slot 11: 10/1/13 and 64,405 souls.
    assert picks[M1] == (SLOT[11], "estimated")
    # M2 and M3: everyone has the same line, so the lowest slot of the winning side.
    assert picks[M2] == (SLOT[7], "estimated")
    assert picks[M3] == (SLOT[1], "estimated")
    assert M4 not in picks  # rejected: not a counted match


@pytest.mark.parametrize(
    ("better", "worse"),
    [
        ("kills = 2", "assists = 3"),  # a kill is worth two assists
        ("assists = 4", "deaths = 0"),  # two assists are worth more than one death
        ("deaths = 0", "assists = 3"),  # a death costs more than one assist
        ("net_worth = 34001", "kills = 2"),  # 4,000 souls are worth one kill
        ("kills = 2", "net_worth = 34000"),  # level on points: more kills
        ("kills = 2, assists = 0", "net_worth = 30000"),  # level again: more kills
    ],
)
def test_estimate_weights_and_ties(
    toy_db: duckdb.DuckDBPyConnection, better: str, worse: str
) -> None:
    _set(toy_db, M2, 9, better)
    _set(toy_db, M2, 8, worse)
    assert _picks(toy_db)[M2] == (SLOT[9], "estimated")


def test_estimate_never_names_a_loser(toy_db: duckdb.DuckDBPyConnection) -> None:
    _set(toy_db, M2, 2, "kills = 50")
    assert _picks(toy_db)[M2] == (SLOT[7], "estimated")


def test_the_games_own_pick_beats_the_estimate(toy_db: duckdb.DuckDBPyConnection) -> None:
    _set(toy_db, M2, 12, "mvp_rank = 1")
    _set(toy_db, M2, 7, "mvp_rank = 2")
    assert _picks(toy_db)[M2] == (SLOT[12], "game")
    row = toy_db.execute(
        "SELECT SUM(mvp), SUM(mvp_estimated) FROM v_player_match_facts WHERE match_id = ?", [M2]
    ).fetchone()
    assert row == (1, 0)


def test_facts_flag_one_mvp_per_counted_match(toy_db: duckdb.DuckDBPyConnection) -> None:
    rows = toy_db.execute(
        "SELECT match_id, SUM(mvp), SUM(mvp_estimated) FROM v_player_match_facts GROUP BY 1"
    ).fetchall()
    assert sorted(rows) == sorted([(M1, 1, 1), (M2, 1, 1), (M3, 1, 1)])


def test_agreement_tool_scores_the_estimate_not_the_pick(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    _set(toy_db, M1, 11, "mvp_rank = 1")  # the estimate agrees
    _set(toy_db, M2, 12, "mvp_rank = 1")  # it says slot 7, the game's second
    _set(toy_db, M2, 7, "mvp_rank = 2")
    assert agreement(toy_db) == (2, 1, 2, 1)


# ── A series' MVP ───────────────────────────────────────────────────────────


def _mvps(
    picks: list[tuple[int, str]],
    lines: dict[int, list[tuple[int, int, int, int | None]]] | None = None,
    source: str = "game",
) -> Mvps:
    """Games 1..n with these (MVP, team) picks; lines are (account, takedowns, souls, rank)."""
    by_match = {
        n: MatchMvp(n, account, 1, "amber", team, source)
        for n, (account, team) in enumerate(picks, start=1)
    }
    given = lines or {}
    return Mvps(
        by_match,
        {n: [PlayerLine(a, "w", t, s, r) for a, t, s, r in given.get(n, [])] for n in by_match},
    )


def _winner(mvps: Mvps) -> int:
    best = mvps.of_series("w", sorted(mvps.by_match))
    assert best is not None
    return best.account_id


def test_series_mvp_has_the_most_match_mvps_of_the_winning_team() -> None:
    # The loser's player has as many MVPs, and player 2 far more takedowns: neither matters.
    mvps = _mvps(
        [(9, "l"), (1, "w"), (9, "l"), (2, "w"), (1, "w")],
        {4: [(2, 99, 99, None)]},
    )
    best = mvps.of_series("w", [1, 2, 3, 4, 5])
    assert best is not None
    assert (best.account_id, best.match_mvps, best.games, best.estimated) == (1, 2, 5, False)


@pytest.mark.parametrize(
    ("one", "two"),
    [
        ((5, 5, 3), (9, 9, None)),  # a third place beats takedowns
        ((5, 5, 2), (9, 9, 3)),  # a second place beats a third
        ((6, 5, None), (5, 9, None)),  # takedowns beat souls
        ((5, 6, None), (5, 5, None)),  # souls
        ((5, 5, None), (5, 5, None)),  # all level: the lower account id
    ],
)
def test_series_mvp_tie_breaks(
    one: tuple[int, int, int | None], two: tuple[int, int, int | None]
) -> None:
    picks = [(1, "w"), (2, "w")]
    assert _winner(_mvps(picks, {1: [(2, *two)], 2: [(1, *one)]})) == 1


def test_series_mvp_is_estimated_when_any_game_is() -> None:
    mvps = _mvps([(1, "w"), (1, "w")])
    mixed = Mvps({**mvps.by_match, 2: MatchMvp(2, 1, 1, "amber", "w", "estimated")}, mvps.lines)
    best = mixed.of_series("w", [1, 2])
    assert best is not None
    assert best.estimated


def test_no_series_mvp_without_a_winner_or_a_winning_mvp() -> None:
    mvps = _mvps([(1, "w"), (2, "l")])
    assert mvps.of_series(None, [1, 2]) is None
    assert mvps.of_series("w", [2]) is None  # an awarded series whose only game was lost
    assert mvps.of_series("w", []) is None  # decided by forfeit


def test_toy_series_mvp_needs_a_result_and_known_games(toy_db: duckdb.DuckDBPyConnection) -> None:
    record = load_series(toy_db)[SERIES]
    assert record.mvp() is None  # still in progress
    completed = replace(
        record, series=record.series.model_copy(update={"status": SeriesStatus.COMPLETED})
    )
    best = completed.mvp()
    assert best is not None
    # One MVP each for slots 11 and 7; slot 11 has the more takedowns.
    assert (best.account_id, best.team_id, best.match_mvps, best.games) == (
        SLOT[11],
        "team-focus",
        1,
        2,
    )
    # A third game was played but its teams are unknown: the answer could change, so none.
    for status in (GameStatus.ELIGIBLE_NO_SIDES, GameStatus.PENDING_API, GameStatus.UNAVAILABLE):
        unknown = record.games[0].model_copy(
            update={"game_number": 3, "match_id": M3, "status": status}
        )
        assert replace(completed, games=[*record.games, unknown]).mvp() is None
    # A forfeited game was not played, so it takes nothing away.
    forfeit = record.games[0].model_copy(
        update={"game_number": 3, "match_id": None, "status": GameStatus.FORFEIT}
    )
    assert replace(completed, games=[*record.games, forfeit]).mvp() == best


# ── Counts ──────────────────────────────────────────────────────────────────


def test_player_mvps_count_their_own_and_their_estimates() -> None:
    rows = [
        {"mvp": 1, "mvp_estimated": 1},
        {"mvp": 1, "mvp_estimated": 0},
        {"mvp": 1, "mvp_estimated": 0},
        {"mvp": 0, "mvp_estimated": 0},
    ]
    series = [
        SeriesMvp(1, "w", 2, 3, estimated=True),
        SeriesMvp(1, "w", 1, 1, estimated=False),
        SeriesMvp(1, "w", 2, 2, estimated=False),
        SeriesMvp(2, "l", 2, 2, estimated=True),
    ]
    assert player_mvps(rows, series, 1) == {
        "match": 3,
        "match_estimated": 1,
        "series": 3,
        "series_estimated": 1,
    }


def _complete_toy_series(con: duckdb.DuckDBPyConnection) -> None:
    """Mark the toy series completed; its games are detached meanwhile (foreign key)."""
    keys = con.execute(
        "SELECT game_number, game_key FROM game WHERE series_id = ?", [SERIES]
    ).fetchall()
    con.execute(
        "UPDATE game SET series_id = NULL, game_number = NULL WHERE series_id = ?", [SERIES]
    )
    con.execute("UPDATE series SET status = 'completed' WHERE series_id = ?", [SERIES])
    con.executemany(
        "UPDATE game SET series_id = ?, game_number = ? WHERE game_key = ?",
        [(SERIES, number, key) for number, key in keys],
    )


def test_export_counts_picks_and_estimates(
    toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, tmp_path: Path
) -> None:
    # M1: slot 11, estimated. M2: slot 11, the game's pick. M3: slot 1, estimated.
    _set(toy_db, M2, 11, "mvp_rank = 1")
    _complete_toy_series(toy_db)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)

    def page(path: str) -> Any:
        return json.loads((tmp_path / "pages" / path).read_text(encoding="utf-8"))

    board = next(b for b in page("leaderboards.json")["boards"] if b["metric_id"] == "mvps")
    assert board["average"] is None
    assert [
        (e["player"]["account_id"], e["value"], e["estimated"]) for e in board["total"]["entries"]
    ] == [(SLOT[11], 2, 1), (SLOT[1], 1, 1)]  # nobody without an MVP
    assert page(f"player/{SLOT[11]}.json")["mvps"] == {
        "match": 2,
        "match_estimated": 1,
        "series": 1,
        "series_estimated": 1,
    }
    best = page(f"series/{SERIES}.json")["series"]["mvp"]
    assert (best["player"]["account_id"], best["match_mvps"], best["games"], best["estimated"]) == (
        SLOT[11],
        2,
        2,
        True,
    )
    assert [page(f"match/{m}.json")["mvp"]["source"] for m in (M1, M2)] == ["estimated", "game"]


def test_mvp_board_has_only_a_total() -> None:
    assert next(board for board in BOARDS if board[0] == "mvps")[2] is None

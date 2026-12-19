"""Team Elo ratings (``pages/ratings.json``), hand-checked.

Elo: ``expected = 1 / (1 + 10 ** ((opponent - rating) / 400))``; a game moves the winner up and
the loser down by ``32 * (1 - expected_winner)``. Every team starts at 1500.

Toy recap (tests/db/conftest.py): M1 (2026-12-11 10:31:37) and M2 (11:30) are ``eligible``
games that Team Focus wins against AUSKR; M3 is ``eligible_no_sides`` and never counts for
teams.
"""

from __future__ import annotations

from dataclasses import replace

import duckdb
import pytest
from db.conftest import M1, M2

from dlns.export.context import PageContext
from dlns.export.elo import (
    RatedGame,
    expected_score,
    rank_teams,
    rated_games,
    ratings_page,
    replay,
    updated,
)
from dlns.export.facts import load_fact_rows, scope_dimensions
from dlns.export.refs import Refs
from dlns.export.series import load_series

from .conftest import GENERATED_AT, Loader

T1, T2, T3 = "2026-01-01T10:00:00Z", "2026-01-01T11:00:00Z", "2026-01-02T10:00:00Z"


def _game(match_id: int, start: str, winner: str, loser: str) -> RatedGame:
    return RatedGame(match_id, start, winner, loser, "ev", None)


# Three games: A beats B, B beats C (C's first game), C beats A.
TOY = [_game(1, T1, "a", "b"), _game(2, T2, "b", "c"), _game(3, T3, "c", "a")]


def test_expected_score_and_update() -> None:
    assert expected_score(1500, 1500) == 0.5
    # 400 points apart: 1 / (1 + 10) for the underdog.
    assert expected_score(1500, 1900) == pytest.approx(1 / 11)
    assert updated(1500, 1500, won=True) == 1516
    assert updated(1500, 1500, won=False) == 1484


def test_three_game_toy_history() -> None:
    steps = replay(TOY)
    # Game 1: equal ratings, expected 0.5, so +16 / -16.
    # Game 2: B 1484 vs C 1500 (first game): E_B = 1 / (1 + 10^(16/400)) = 1 / 2.0964782
    #   = 0.4769904; B gains 32 * 0.5230096 = 16.7363 -> 1500.7363, C 1483.2637.
    # Game 3: C 1483.2637 vs A 1516: E_C = 1 / (1 + 10^(32.7363/400)) = 1 / 2.2073710
    #   = 0.4530276; C gains 32 * 0.5469724 = 17.5031 -> 1500.7668, A 1498.4969.
    approx = lambda x: pytest.approx(x, abs=1e-4)  # noqa: E731
    a, b, c = steps["a"], steps["b"], steps["c"]
    assert [(s.before, s.after) for s in a] == [(1500, 1516), (1516, approx(1498.4969))]
    assert [(s.before, s.after) for s in b] == [(1500, 1484), (1484, approx(1500.7363))]
    assert [(s.before, s.after) for s in c] == [
        (1500, approx(1483.2637)),
        (approx(1483.2637), approx(1500.7668)),
    ]
    assert [s.won for s in c] == [False, True]
    assert (c[1].opponent, c[1].opponent_before) == ("a", 1516)
    # No margin of victory: every game is zero-sum.
    finals = (a[-1].after, b[-1].after, c[-1].after)
    assert sum(finals) == pytest.approx(3 * 1500)


def test_games_replay_in_start_time_order_then_match_id() -> None:
    shuffled = [TOY[2], TOY[0], TOY[1]]
    assert replay(shuffled) == replay(TOY)
    # Same start time: the lower match id goes first, whatever the input order.
    tied = [_game(9, T1, "b", "a"), _game(8, T1, "a", "b")]
    steps = replay(tied)
    assert [s.game.match_id for s in steps["a"]] == [8, 9]
    assert (steps["a"][0].before, steps["a"][0].won) == (1500, True)


def test_rated_games_need_one_winner_and_one_loser() -> None:
    row = {"match_id": 5, "team_id": "a", "wins": 1, "event_id": "ev", "series_id": None}
    other = row | {"team_id": "b", "wins": 0}
    assert rated_games([row, other], {5: T1}) == [RatedGame(5, T1, "a", "b", "ev", None)]
    with pytest.raises(ValueError, match="match 5"):
        rated_games([row, other | {"wins": 1}], {5: T1})
    with pytest.raises(ValueError, match="match 5"):
        rated_games([row], {5: T1})


def test_ratings_page_on_the_toy_database(load: Loader) -> None:
    page = load("pages/ratings.json")
    assert page["page"] == "ratings"
    # M3 (eligible_no_sides) is not replayed.
    assert page["method"] == {"initial_rating": 1500, "k_factor": 32, "games": 2}
    focus, auskr = page["teams"]
    # M2: Focus 1516 vs AUSKR 1484: E_F = 1 / (1 + 10^(-32/400)) = 1 / 1.8317638 = 0.5459219;
    # Focus gains 32 * 0.4540781 = 14.5305.
    assert (focus["team"]["team_id"], focus["rank"], focus["rating"]) == ("team-focus", 1, 1530.53)
    assert (focus["games"], focus["wins"], focus["peak"], focus["last_change"]) == (
        2,
        2,
        1530.53,
        14.53,
    )
    assert (auskr["team"]["team_id"], auskr["rank"], auskr["rating"]) == ("auskr", 2, 1469.47)
    # A team that never won peaks at its starting rating.
    assert (auskr["games"], auskr["wins"], auskr["peak"], auskr["last_change"]) == (
        2,
        0,
        1500,
        -14.53,
    )
    assert auskr["last_played"] == "2026-12-11T11:30:00Z"
    assert auskr["history"] == [
        {
            "match_id": M1,
            "start_time": "2026-12-11T10:31:37Z",
            "event": {"event_id": "shift06", "name": "Night Shift #06"},
            "series_id": "shift06-finals-auskr-focus",
            "opponent": {"team_id": "team-focus", "name": "Team Focus", "logo": None},
            "won": False,
            "before": 1500,
            "after": 1484,
            "opponent_before": 1500,
        },
        {
            "match_id": M2,
            "start_time": "2026-12-11T11:30:00Z",
            "event": {"event_id": "shift06", "name": "Night Shift #06"},
            "series_id": "shift06-finals-auskr-focus",
            "opponent": {"team_id": "team-focus", "name": "Team Focus", "logo": None},
            "won": False,
            "before": 1484,
            "after": 1469.47,
            "opponent_before": 1516,
        },
    ]


def _context(con: duckdb.DuckDBPyConnection, keep: set[int]) -> PageContext:
    facts = load_fact_rows(con)
    facts = replace(facts, team=[r for r in facts.team if r["match_id"] in keep])
    return PageContext.load(con, Refs(con, {}), facts, load_series(con), scope_dimensions(con))


def test_teams_with_one_game(toy_db: duckdb.DuckDBPyConnection) -> None:
    page = ratings_page(_context(toy_db, {M1}), GENERATED_AT)
    assert page["method"]["games"] == 1
    summary = [
        (t["rank"], t["team"]["team_id"], t["rating"], t["games"], t["peak"], t["last_change"])
        for t in page["teams"]
    ]
    assert summary == [(1, "team-focus", 1516, 1, 1516, 16), (2, "auskr", 1484, 1, 1500, -16)]
    assert [len(t["history"]) for t in page["teams"]] == [1, 1]


def test_no_eligible_game_gives_no_teams(toy_db: duckdb.DuckDBPyConnection) -> None:
    page = ratings_page(_context(toy_db, set()), GENERATED_AT)
    assert (page["teams"], page["method"]["games"]) == ([], 0)


def test_equal_ratings_share_a_rank() -> None:
    # Two separate first games: both winners 1516, both losers 1484.
    finals = {
        team: steps[-1].after
        for team, steps in replay([_game(1, T1, "c", "d"), _game(2, T2, "a", "b")]).items()
    }
    teams = [{"team": {"team_id": t}, "rating": r} for t, r in finals.items()]
    rank_teams(teams)
    assert [(t["rank"], t["team"]["team_id"], t["rating"]) for t in teams] == [
        (1, "a", 1516),
        (1, "c", 1516),
        (3, "b", 1484),
        (3, "d", 1484),
    ]

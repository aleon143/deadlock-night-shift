"""Comebacks and throws (dlns.export.comebacks): hand-computed rules and the exported toy pages."""

from __future__ import annotations

from typing import Any

import duckdb
import pytest
from db.conftest import M1, M2, M3

from dlns.export.comebacks import (
    COMEBACK_MAX_CHANCE,
    THROW_MIN_CHANCE,
    Range,
    TeamGame,
    match_comebacks,
    side_ranges,
    team_summary,
)
from dlns.export.winprob import WinProbabilities
from dlns.winprob.moments import Point

from .conftest import Loader


def _series(*amber: float) -> tuple[Point, ...]:
    return tuple(Point(t_s=60 * i, p_amber=p, lead=0) for i, p in enumerate(amber))


def _ref(team_id: str) -> dict[str, Any]:
    return {"team_id": team_id}


def test_side_ranges_round_amber_once_and_mirror_sapphire() -> None:
    # Amber 0.235 -> 24 (halves up from 23.5), 0.876 -> 88; sapphire is 100 - amber at each point.
    ranges = side_ranges(_series(0.5, 0.235, 0.876))
    assert ranges == {"amber": Range(24, 88), "sapphire": Range(12, 76)}


def test_percent_rounds_the_exported_probability_like_the_match_page() -> None:
    # Match 117083573 (Codex r1 F1): the payload has 0.795, which the page shows as 80 / 20.
    ranges = side_ranges(_series(0.5, 0.7949535196096218))
    assert ranges == {"amber": Range(50, 80), "sapphire": Range(20, 50)}


def test_side_ranges_include_the_prior() -> None:
    # A side that led all game still has the 0:00 point at 50 %.
    assert side_ranges(_series(0.5, 0.7, 0.9))["amber"] == Range(50, 90)


def test_comeback_and_throw_lines_are_inclusive() -> None:
    assert (COMEBACK_MAX_CHANCE, THROW_MIN_CHANCE) == (25, 75)
    series = {
        1: _series(0.5, 0.25),  # amber at 25: a win is a comeback
        2: _series(0.5, 0.26),  # amber at 26: not
        3: _series(0.5, 0.75),  # amber at 75: a loss is a throw
        4: _series(0.5, 0.74),  # amber at 74: not
    }
    games = [
        TeamGame(1, "amber", True, "a", "b"),
        TeamGame(2, "amber", True, "a", "b"),
        TeamGame(3, "amber", False, "a", "c"),
        TeamGame(4, "amber", False, "a", "c"),
    ]
    summary = team_summary(series, games, _ref)
    assert (summary["games"], summary["comebacks"], summary["throws"]) == (4, 1, 1)


def test_team_summary_picks_the_lowest_win_and_the_highest_loss() -> None:
    series = {
        10: _series(0.5, 0.2),  # a win from 20 % (as amber)
        11: _series(0.5, 0.9),  # sapphire here: a win from 10 %, the biggest comeback
        12: _series(0.5, 0.1),  # sapphire peaked at 90 % (amber 10 %)
        13: _series(0.5, 0.95),  # amber, lost from 95 %: the biggest throw
        14: _series(0.5, 0.6),  # amber, lost from 60 %
    }
    games = [
        TeamGame(10, "amber", True, "a", "x"),
        TeamGame(11, "sapphire", True, "a", "y"),
        TeamGame(12, "sapphire", False, "a", "z"),  # sapphire peaked at 90 %: a throw too
        TeamGame(13, "amber", False, "a", "w"),
        TeamGame(14, "amber", False, "a", "v"),
        TeamGame(15, "amber", True, "a", "u"),  # no series: not counted
    ]
    summary = team_summary(series, games, _ref)
    assert summary == {
        "games": 5,
        "comebacks": 2,
        "throws": 2,
        "biggest_comeback": {"match_id": 11, "chance": 10, "opponent": {"team_id": "y"}},
        "biggest_throw": {"match_id": 13, "chance": 95, "opponent": {"team_id": "w"}},
    }


def test_team_summary_ties_go_to_the_earlier_match_and_empty_sides_are_null() -> None:
    series = {20: _series(0.5, 0.3), 21: _series(0.5, 0.3)}
    games = [TeamGame(21, "amber", True, "a", "late"), TeamGame(20, "amber", True, "a", "early")]
    summary = team_summary(series, games, _ref)
    assert summary["biggest_comeback"] == {
        "match_id": 20,
        "chance": 30,
        "opponent": {"team_id": "early"},
    }
    assert summary["biggest_throw"] is None
    assert team_summary({}, games, _ref) == {
        "games": 0,
        "comebacks": 0,
        "throws": 0,
        "biggest_comeback": None,
        "biggest_throw": None,
    }


def test_match_comebacks_rank_by_the_losers_peak_and_name_both_teams() -> None:
    series = {30: _series(0.5, 0.97, 0.2), 31: _series(0.5, 0.4)}
    games = [
        TeamGame(30, "sapphire", True, "comeback-kids", "throwers"),
        TeamGame(30, "amber", False, "throwers", "comeback-kids"),
        TeamGame(31, "amber", True, "winners", "losers"),
        TeamGame(32, "amber", True, "no-series", "other"),
    ]
    assert match_comebacks(series, games) == [
        {"match_id": 30, "value": 97, "came_back": "comeback-kids", "threw": "throwers"},
        # Amber won from 40 %: sapphire peaked at 60 %.
        {"match_id": 31, "value": 60, "came_back": "winners", "threw": "losers"},
    ]


@pytest.fixture
def leaderboards(load: Loader) -> dict[str, Any]:
    page: dict[str, Any] = load("pages/leaderboards.json")
    return page


def test_biggest_comeback_record(
    leaderboards: dict[str, Any], toy_db: duckdb.DuckDBPyConnection
) -> None:
    record = next(r for r in leaderboards["records"] if r["record_id"] == "biggest_comeback")
    assert (record["name"], record["unit"]) == ("Biggest comeback", "percent")
    # M1: Team Focus (sapphire) won, so the value is amber's (AUSKR's) highest chance.
    points = WinProbabilities(toy_db).series_by_match[M1]
    peak = side_ranges(points)["amber"].high
    assert [(e["match_id"], e["value"], e["player"], e["hero"]) for e in record["entries"]] == [
        (M1, peak, None, None)
    ]
    teams = record["entries"][0]["teams"]
    assert (teams["came_back"]["team_id"], teams["threw"]["team_id"]) == ("team-focus", "auskr")
    # M2 has no series and M3 no sides: unrecorded, never ranked.
    assert record["unrecorded"] == 2
    assert [(c["match_id"], c["value"]) for c in leaderboards["match_comebacks"]] == [(M1, peak)]
    assert M2 not in {c["match_id"] for c in leaderboards["match_comebacks"]}
    assert M3 not in {c["match_id"] for c in leaderboards["match_comebacks"]}


def test_other_records_have_no_teams(leaderboards: dict[str, Any]) -> None:
    for record in leaderboards["records"]:
        if record["record_id"] != "biggest_comeback":
            assert all(e["teams"] is None for e in record["entries"])


def test_team_pages_carry_comebacks_and_throws(
    load: Loader, toy_db: duckdb.DuckDBPyConnection
) -> None:
    points = WinProbabilities(toy_db).series_by_match[M1]
    ranges = side_ranges(points)
    focus = load("pages/team/team-focus.json")["comebacks_and_throws"]
    auskr = load("pages/team/auskr.json")["comebacks_and_throws"]
    # Only M1 has a series; Team Focus won it as sapphire, AUSKR lost it as amber.
    assert focus["games"] == auskr["games"] == 1
    assert focus["biggest_comeback"]["match_id"] == M1
    assert focus["biggest_comeback"]["chance"] == ranges["sapphire"].low
    assert focus["biggest_throw"] is None
    assert auskr["biggest_throw"]["chance"] == ranges["amber"].high
    assert auskr["biggest_comeback"] is None

"""Win probability, key moments and the biggest-swing record in the exported toy pages."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import duckdb
from db.conftest import M1, M2, M3

from dlns.export.refs import Refs
from dlns.export.winprob import WinProbabilities, percentage_points
from dlns.winprob.model import FrozenModel
from dlns.winprob.moments import MIN_SWING, series
from dlns.winprob.timeline import Timeline, load_timelines

from .conftest import Loader


def _record(page: dict[str, Any], record_id: str) -> dict[str, Any]:
    return next(r for r in page["records"] if r["record_id"] == record_id)


def test_percentage_points_round_half_up() -> None:
    assert [percentage_points(s) for s in (0.104, 0.105, -0.875, 0.0)] == [10, 11, 88, 0]


def test_match_page_has_the_series_with_the_model_version(load: Loader) -> None:
    section = load(f"pages/match/{M1}.json")["win_probability"]
    model = FrozenModel.load()
    assert section["value"]["model"] == {"name": model.name, "version": model.version}
    points = section["value"]["points"]
    assert [(p["t_s"], p["lead"]) for p in points] == [(0, 0), (720, 1750), (1800, 16789)]
    assert points[0]["amber"] == 0.5
    assert all(len(str(p["amber"]).split(".")[-1]) <= 4 for p in points)


def test_series_values_are_the_model_values(toy_db: duckdb.DuckDBPyConnection) -> None:
    timeline = load_timelines(toy_db)[M1]
    assert isinstance(timeline, Timeline)
    expected = [round(p.p_amber, 4) for p in series(FrozenModel.load(), timeline)]
    section = WinProbabilities(toy_db).win_probability(M1)
    assert [p["amber"] for p in section["value"]["points"]] == expected


def test_incomplete_timeline_is_not_recorded_and_has_no_moments(load: Loader) -> None:
    for match_id in (M2, M3):
        page = load(f"pages/match/{match_id}.json")
        assert page["win_probability"] == {"value": None, "unavailable_reason": "not_recorded"}
        assert page["key_moments"] == []


def test_key_moments_and_the_record_agree(toy_db: duckdb.DuckDBPyConnection) -> None:
    timeline = load_timelines(toy_db)[M1]
    assert isinstance(timeline, Timeline)
    points = series(FrozenModel.load(), timeline)
    largest = max(abs(b.p_amber - a.p_amber) for a, b in pairwise(points))
    win = WinProbabilities(toy_db)
    assert win.largest_swing_pp(M1) == percentage_points(largest)
    moments = win.key_moments(M1, Refs(toy_db, {}))
    assert [m["rank"] for m in moments] == list(range(1, len(moments) + 1))
    if largest >= MIN_SWING:
        assert moments[0]["swing_pp"] == percentage_points(largest)
    for moment in moments:
        players = moment["top_players"]
        assert len(players) == 3
        assert sum(p["kills"] for p in players) <= moment["kills"][moment["side"]]
        assert set(players[0]) == {"player", "hero", "kills", "assists", "souls"}
    assert win.largest_swing_pp(M2) is None
    assert win.largest_swings_pp() == {M1: percentage_points(largest)}


def test_biggest_swing_record(load: Loader, toy_db: duckdb.DuckDBPyConnection) -> None:
    record = _record(load("pages/leaderboards.json"), "biggest_swing")
    assert (record["name"], record["unit"]) == ("Biggest swing", "percentage_points")
    swing = WinProbabilities(toy_db).largest_swing_pp(M1)
    assert [(e["match_id"], e["value"], e["player"], e["hero"]) for e in record["entries"]] == [
        (M1, swing, None, None)
    ]
    # Counted matches without a series (M2, M3) are unrecorded, never ranked as 0.
    assert record["unrecorded"] == 2
    page = load("pages/leaderboards.json")
    assert page["match_swings"] == [{"match_id": M1, "value": swing}]

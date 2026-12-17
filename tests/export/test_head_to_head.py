"""Head-to-head and series pages, hand-checked on the toy matches.

Toy recap (tests/db/conftest.py): M1 (shift06, 2026-12-11 10:31:37) AUSKR amber vs Team Focus
sapphire, Team Focus wins. M2 (shift06, later that day) sides swapped, Team Focus (amber) wins.
M3 (open1, 2025-10-01) is ``eligible_no_sides``: it counts for players, never for teams. Both
eligible games belong to the in-progress bo3 ``shift06-finals-auskr-focus``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from db.conftest import M1, M2

from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.context import PageContext
from dlns.export.facts import load_fact_rows, scope_dimensions
from dlns.export.head_to_head import Matchups, pair_key
from dlns.export.refs import Refs
from dlns.export.series import load_series

from .conftest import GENERATED_AT, Loader

AUSKR = {"team_id": "auskr", "name": "AUSKR"}
FOCUS = {"team_id": "team-focus", "name": "Team Focus"}
SERIES = "shift06-finals-auskr-focus"
M1_START = "2026-12-11T10:31:37Z"
POCKET = 1810436837  # Team Focus, hero 50 (Pocket) in every match
FOCUS_PLAYERS = [257532919, 348149028, 685742997, 896290672, POCKET, 1920728237]
REMATCH = "shift06-rematch-focus-auskr"


def test_pair_key_sorts_ids() -> None:
    assert pair_key("team-focus", "auskr") == ("auskr", "team-focus")
    assert pair_key("auskr", "team-focus") == ("auskr", "team-focus")


def test_head_to_head_record_and_series(load: Loader) -> None:
    page = load("pages/h2h/auskr--team-focus.json")
    assert (page["page"], page["team_a"], page["team_b"]) == ("head-to-head", AUSKR, FOCUS)
    # Team Focus won M1 and M2; the series is in progress, so no counted series result.
    assert page["record"] == {
        "series": {"team_a": 0, "team_b": 0, "unresolved": 1},
        "games": {"team_a": 0, "team_b": 2},
    }
    assert [s["series_id"] for s in page["series"]] == [SERIES]


def test_head_to_head_comparison(load: Loader) -> None:
    comparison = load("pages/h2h/auskr--team-focus.json")["comparison"]
    auskr, focus = comparison["team_a"], comparison["team_b"]
    assert (auskr["games"], auskr["wins"], focus["games"], focus["wins"]) == (2, 0, 2, 2)
    assert (focus["win_rate"]["numerator"], focus["win_rate"]["denominator"]) == (2, 2)
    # AUSKR took the first guardian in both games; 2 of M1's 4 mid boss claims each.
    assert (
        auskr["first_guardian_rate"]["numerator"],
        auskr["first_guardian_rate"]["denominator"],
    ) == (2, 2)
    assert (auskr["mid_boss_control"]["numerator"], auskr["mid_boss_control"]["denominator"]) == (
        2,
        4,
    )
    # Soul lead at 12:00 is the mirror of Team Focus's (-1750 - 18000) / 2.
    assert auskr["soul_lead_720"] == {"value": (1750 + 18000) / 2, "n": 2}
    assert focus["soul_lead_720"] == {"value": (-1750 - 18000) / 2, "n": 2}


def test_series_page_of_a_first_meeting(load: Loader) -> None:
    page = load(f"pages/series/{SERIES}.json")
    assert page["series"]["series_id"] == SERIES
    assert page["cutoff"] == M1_START
    # Nothing between the two started before the first game.
    assert page["head_to_head"] == {
        "record": {
            "series": {"team_a": 0, "team_b": 0, "unresolved": 0},
            "games": {"team_a": 0, "team_b": 0},
        },
        "series": [],
    }
    focus = page["team_b"]
    assert focus["team"] == FOCUS
    assert focus["recent_form"] == []
    assert focus["window"] == {"from": None, "to": M1_START}
    # Roster from this series' games; no recent form, so the window is empty (not zero).
    assert focus["roster_source"] == "series"
    assert [p["player"]["account_id"] for p in focus["roster"]] == FOCUS_PLAYERS
    pocket = next(p for p in focus["roster"] if p["player"]["account_id"] == POCKET)
    assert pocket["games"] == 0
    assert pocket["hero_pool"] == []
    assert pocket["souls_per_min"] == {"value": None, "n": 0, "unavailable_reason": "no_games"}
    assert pocket["win_rate"]["unavailable_reason"] == "no_games"


def _with_rematch(toy_db: duckdb.DuckDBPyConnection) -> None:
    toy_db.execute(
        f"INSERT INTO series VALUES ('{REMATCH}', 'shift06', 'APAC', 'finals', "
        "'team-focus', 'auskr', 'bo3', 'scheduled', NULL, NULL)"
    )


def test_unplayed_series_previews_form_and_rosters(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    _with_rematch(toy_db)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)

    def read(relative: str) -> Any:
        return json.loads((tmp_path / relative).read_text(encoding="utf-8"))

    page = read(f"pages/series/{REMATCH}.json")
    assert page["cutoff"] is None
    # team_a is Team Focus here: the record follows this series' team order.
    assert page["head_to_head"]["record"] == {
        "series": {"team_a": 0, "team_b": 0, "unresolved": 1},
        "games": {"team_a": 2, "team_b": 0},
    }
    assert [s["series_id"] for s in page["head_to_head"]["series"]] == [SERIES]
    focus = page["team_a"]
    assert focus["recent_form"] == [
        {
            "series_id": SERIES,
            "event": {"event_id": "shift06", "name": "Night Shift #06"},
            "stage": "finals",
            "first_start_time": M1_START,
            "opponent": AUSKR,
            "score": {"team": 2, "opponent": 0},
            "result": "unresolved",
        }
    ]
    assert page["team_b"]["recent_form"][0]["score"] == {"team": 0, "opponent": 2}
    assert focus["window"] == {"from": M1_START, "to": None}
    # Unplayed: the roster is the team's latest eligible game (M2).
    assert focus["roster_source"] == "latest_game"
    assert [p["player"]["account_id"] for p in focus["roster"]] == FOCUS_PLAYERS
    pocket = next(p for p in focus["roster"] if p["player"]["account_id"] == POCKET)
    # Window from M1 on: M1 and M2 (M3, in 2025, is before the window).
    assert (pocket["games"], pocket["wins"]) == (2, 2)
    assert pocket["hero_pool"] == [
        {"hero": {"hero_id": 50, "name": "Pocket", "portrait": None}, "games": 2, "wins": 2}
    ]
    assert pocket["souls_per_min"]["n"] == 2
    # The head-to-head page lists the played series first, then the unplayed one.
    h2h = read("pages/h2h/auskr--team-focus.json")
    assert [s["series_id"] for s in h2h["series"]] == [SERIES, REMATCH]
    assert h2h["record"]["series"]["unresolved"] == 2


def test_pair_record_counts_only_games_before_the_cutoff(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    facts = load_fact_rows(toy_db)
    series = load_series(toy_db)
    ctx = PageContext.load(toy_db, Refs(toy_db, {}), facts, series, scope_dimensions(toy_db))
    m = Matchups(ctx)
    assert m.pairs() == [("auskr", "team-focus")]
    m2_start = ctx.start_time[M2]
    assert ctx.start_time[M1] < m2_start
    record = m.pair_record("team-focus", "auskr", [], m2_start)
    assert record["games"] == {"team_a": 1, "team_b": 0}
    assert record["series"] == {"team_a": 0, "team_b": 0, "unresolved": 0}

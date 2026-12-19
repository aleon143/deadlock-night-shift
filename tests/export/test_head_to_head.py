"""Head-to-head and series pages, hand-checked on the toy matches.

Toy recap (tests/db/conftest.py): M1 (shift06, 2026-12-11 10:31:37) AUSKR amber vs Team Focus
sapphire, Team Focus wins. M2 (shift06, later that day) sides swapped, Team Focus (amber) wins.
M3 (open1, 2025-10-01) is ``eligible_no_sides``: it counts for players, never for teams. Both
eligible games belong to the in-progress bo3 ``shift06-finals-auskr-focus``.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import GAME, M1, M2

from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.context import PageContext
from dlns.export.facts import load_fact_rows, scope_dimensions
from dlns.export.head_to_head import Matchups, pair_key, series_pages
from dlns.export.refs import Refs
from dlns.export.series import load_series
from dlns.export.standings import series_winner_loser
from dlns.registry.enums import SeriesStatus

from .conftest import GENERATED_AT, Loader

AUSKR = {"team_id": "auskr", "name": "AUSKR", "logo": None}
FOCUS = {"team_id": "team-focus", "name": "Team Focus", "logo": None}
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


PAST = "open1-past-focus-auskr"
M3_START = "2025-10-01T18:00:00Z"  # earliest game of open1, before its registry date


@pytest.mark.parametrize(
    ("status", "game"),
    [("completed", True), ("scheduled", False)],
    ids=["completed-without-match-data", "never-played-in-an-old-event"],
)
def test_past_series_without_timestamps_use_the_event_start(
    tmp_path: Path,
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    status: str,
    game: bool,
) -> None:
    """Regression (phase 4 r1 P1): a past series without match data must not see later games.

    The series is in open1 (2026-11-28, older than shift06), so it is not upcoming: its cutoff
    is the earlier of open1's first game start (M3, 2025-10-01) and its registry date. The
    shift06 meetings (M1, M2) come later and must not count.
    """
    toy_db.execute(
        f"INSERT INTO series VALUES ('{PAST}', 'open1', 'EU', 'finals', "
        f"'team-focus', 'auskr', 'bo1', '{status}', NULL, NULL)"
    )
    if game:
        toy_db.execute(
            f"INSERT INTO {GAME} VALUES ('{PAST}-g1', 'open1', '{PAST}', 1, NULL, "
            "'team-focus', 'auskr', 'unavailable', NULL, 'manual', NULL, NULL)"
        )
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)
    page = json.loads((tmp_path / f"pages/series/{PAST}.json").read_text(encoding="utf-8"))
    assert page["cutoff"] == M3_START
    assert page["head_to_head"] == {
        "record": {
            "series": {"team_a": 0, "team_b": 0, "unresolved": 0},
            "games": {"team_a": 0, "team_b": 0},
        },
        "series": [],
    }
    for side in ("team_a", "team_b"):
        assert page[side]["recent_form"] == []
        assert page[side]["window"] == {"from": None, "to": M3_START}
        assert page[side]["roster_source"] == "none"


def test_earlier_series_count_only_games_before_the_cutoff(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    """Regression (phase 4 r1 P2): a cutoff between M1 and M2 of an earlier series.

    The earlier series is made ``completed`` so that, whole, it would be a counted 2-0 Team
    Focus win. Cut at M2's start it has played only M1 (Team Focus won): 1-0, in progress,
    no counted result, and its strip holds game 1 only.
    """
    toy_db.execute(
        f"INSERT INTO series VALUES ('{REMATCH}', 'shift06', 'APAC', 'finals', "
        "'team-focus', 'auskr', 'bo3', 'in_progress', NULL, NULL)"
    )
    facts = load_fact_rows(toy_db)
    series = load_series(toy_db)
    whole = series[SERIES]
    series[SERIES] = replace(
        whole, series=whole.series.model_copy(update={"status": SeriesStatus.COMPLETED})
    )
    ctx = PageContext.load(toy_db, Refs(toy_db, {}), facts, series, scope_dimensions(toy_db))
    m2_start = ctx.start_time[M2]
    # The rematch started exactly when M2 did (a match id with no rows of its own).
    series[REMATCH].start_time[1] = m2_start
    assert series_winner_loser(series[SERIES]) == ("team-focus", "auskr")  # whole: counted
    page = dict(series_pages(ctx, GENERATED_AT))[REMATCH]
    assert page["cutoff"] == m2_start
    assert page["head_to_head"]["record"] == {
        "series": {"team_a": 0, "team_b": 0, "unresolved": 1},
        "games": {"team_a": 1, "team_b": 0},
    }
    (earlier,) = page["head_to_head"]["series"]
    assert earlier["score"] == {"team_a": 0, "team_b": 1}
    assert earlier["status"] == "in_progress"
    assert earlier["result_source"] == "none"
    assert earlier["winner"] is None
    assert [g["game_number"] for g in earlier["games"]] == [1]
    (form,) = page["team_a"]["recent_form"]
    assert (form["score"], form["result"]) == ({"team": 1, "opponent": 0}, "unresolved")
    # The roster window ends at the cutoff: Pocket played M1 only.
    pocket = next(p for p in page["team_a"]["roster"] if p["player"]["account_id"] == POCKET)
    assert (pocket["games"], pocket["wins"]) == (1, 1)


def test_as_of_keeps_data_less_games_numbered_before_the_first_cut_game() -> None:
    """Game 2 has no match data: it stays before the cut game 3, game 4 (no data) goes."""
    from dlns.domain.sides import Side
    from dlns.export.series import SeriesRecord
    from dlns.registry.models import Game, Series

    series = Series(
        series_id="s",
        event_id="e",
        stage="finals",
        team_a="a",
        team_b="b",
        format="bo5",
        status="completed",
        awarded_winner="a",
    )

    def game(number: int, match_id: int | None, status: str) -> Game:
        return Game(
            game_key=f"s-g{number}",
            event_id="e",
            series_id="s",
            game_number=number,
            match_id=match_id,
            amber_team="a",
            sapphire_team="b",
            status=status,
            source="manual",
        )

    record = SeriesRecord(
        series,
        [
            game(1, 11, "eligible"),
            game(2, None, "unavailable"),
            game(3, 13, "eligible"),
            game(4, None, "unavailable"),
        ],
        {11: Side.AMBER, 13: Side.AMBER},
        {11: 1800, 13: 1800},
        {11: "2026-01-01T10:00:00Z", 13: "2026-01-01T12:00:00Z"},
    )
    assert record.as_of(None) is record
    assert record.as_of("2026-01-02T00:00:00Z") is record
    cut = record.as_of("2026-01-01T11:00:00Z")
    assert [g.game_number for g in cut.games] == [1, 2]
    assert cut.score() == (1, 0)
    assert (cut.series.status, cut.series.awarded_winner) == ("in_progress", None)
    assert cut.result().winner is None
    assert cut.first_start_time() == "2026-01-01T10:00:00Z"

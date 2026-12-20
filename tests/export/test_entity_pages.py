"""Home, event, players, player, teams and team pages, hand-checked on the toy matches.

Toy recap (tests/db/conftest.py): M1 (shift06, 2026-12-11 10:31) AUSKR amber vs Team Focus
sapphire, sapphire wins in 2591 s. M2 (shift06, 11:30) sides swapped, amber (Team Focus) wins in
1800 s. M3 (open1, 2025-10-01) ``eligible_no_sides``, the M1 sapphire players on amber, sapphire
wins in 1500 s. M4 is rejected. The series is ``in_progress`` (bo3), so it has no counted result.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import M1, M2, M3, M4

from dlns.contracts import Contracts
from dlns.export import export, pipeline
from dlns.export.events import newest_week
from dlns.export.facts import scope_dimensions
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord, load_series
from dlns.export.standings import Record, standings_rows
from dlns.registry.enums import SeriesStatus

from .conftest import GENERATED_AT, Loader

AUSKR = {"team_id": "auskr", "name": "AUSKR", "logo": None}
FOCUS = {"team_id": "team-focus", "name": "Team Focus", "logo": None}
POCKET = 1810436837  # slot 11, Team Focus, hero 50 (Pocket) in every match
FOCUS_PLAYERS = [257532919, 348149028, 685742997, 896290672, POCKET, 1920728237]


# Player ---------------------------------------------------------------------------------------


def test_player_record_and_averages(load: Loader) -> None:
    page = load(f"pages/player/{POCKET}.json")
    # Denominator: 3 counted games (M1, M2 eligible; M3 eligible_no_sides counts for players).
    # Won M1 (sapphire) and M2 (amber); lost M3 (amber, sapphire won).
    record = page["record"]
    assert (record["games"], record["wins"], record["losses"]) == (3, 2, 1)
    assert record["win_rate"]["value"] == pytest.approx(2 / 3)
    assert record["win_rate"]["interval"]["low"] == pytest.approx(0.207660, abs=1e-6)
    assert record["win_rate"]["low_sample"] is True
    averages = page["averages"]
    # KDA = (10 + 13 + 1 + 2 + 2 + 0) / max(1, 1 + 1 + 0) = 28 / 2.
    assert averages["kda"] == {"value": 14.0, "n": 3}
    # Souls/min = (64405 + 30000 + 20000) / ((2591 + 1800 + 1500) / 60).
    assert averages["souls_per_min"]["value"] == pytest.approx(114405 / (5891 / 60))
    assert averages["damage_per_min"] == {"value": pytest.approx(121775 / (5891 / 60)), "n": 3}
    assert averages["kills_per_game"] == {"value": pytest.approx(13 / 3), "n": 3}


def test_player_hero_pool_form_and_history(load: Loader) -> None:
    page = load(f"pages/player/{POCKET}.json")
    [hero] = page["hero_pool"]
    assert (hero["hero"]["hero_id"], hero["games"], hero["wins"]) == (50, 3, 2)
    assert hero["kda"] == {"value": 14.0, "n": 3}
    # Form: oldest event first; open1 holds M3 only.
    assert [
        (f["event"]["event_id"], f["games"], f["win_rate"]["numerator"]) for f in page["form"]
    ] == [
        ("open1", 1, 0),
        ("shift06", 2, 2),
    ]
    history = page["match_history"]
    assert [h["match_id"] for h in history] == [M2, M1, M3]  # newest first
    assert (history[0]["team"], history[0]["opponent"], history[0]["side"]) == (
        FOCUS,
        AUSKR,
        "amber",
    )
    # No team identity in an eligible_no_sides game, even though the side is known.
    assert (history[2]["team"], history[2]["opponent"], history[2]["side"]) == (None, None, "amber")
    assert history[1] | {"event": None, "hero": None} == {
        "match_id": M1,
        "start_time": "2026-12-11T10:31:37Z",
        "event": None,
        "team": FOCUS,
        "opponent": AUSKR,
        "side": "sapphire",
        "hero": None,
        "won": True,
        "kills": 10,
        "deaths": 1,
        "assists": 13,
        "net_worth": 64405,
        "duration_s": 2591,
    }


def test_player_teams_and_teammates(load: Loader) -> None:
    page = load(f"pages/player/{POCKET}.json")
    assert page["current_team"] == FOCUS
    # One spell: M1 and M2 (M3 has no team, so it neither extends nor breaks the spell).
    assert page["teams"] == [
        {
            "team": FOCUS,
            "first_start": "2026-12-11T10:31:37Z",
            "last_start": "2026-12-11T11:30:00Z",
            "games": 2,
        }
    ]
    # Same side in all three matches (M3 included: teammates need sides, not team names).
    mates = page["teammates"]
    assert [m["player"]["account_id"] for m in mates] == sorted(
        a for a in FOCUS_PLAYERS if a != POCKET
    )
    assert {(m["games"], m["wins"]) for m in mates} == {(3, 2)}


def test_players_list(load: Loader) -> None:
    page = load("pages/players.json")
    assert page["min_games_default"] == 10
    rows = page["rows"]
    assert len(rows) == 12
    # Most games first (all 3), then most wins (Focus players: 2), then account id.
    assert [r["player"]["account_id"] for r in rows[:6]] == FOCUS_PLAYERS
    pocket = next(r for r in rows if r["player"]["account_id"] == POCKET)
    player = load(f"pages/player/{POCKET}.json")
    assert pocket["win_rate"] == player["record"]["win_rate"]
    assert pocket["kda"] == player["averages"]["kda"]
    assert (pocket["current_team"], pocket["games"], pocket["low_sample"]) == (FOCUS, 3, True)


def test_player_with_missing_damage_and_abandon(load: Loader) -> None:
    # 446919781 (slot 1): no damage recorded in M2 -> damage/min over M1 and M3 only.
    page = load("pages/player/446919781.json")
    assert page["averages"]["damage_per_min"] == {
        "value": pytest.approx((50707 + 10000) / ((2591 + 1500) / 60)),
        "n": 2,
    }
    # 348149028 (slot 12) abandoned M2 -> per-minute rates leave M2 out of both terms.
    page = load("pages/player/348149028.json")
    assert page["averages"]["souls_per_min"] == {
        "value": pytest.approx((45809 + 20000) / ((2591 + 1500) / 60)),
        "n": 2,
    }
    assert page["record"]["games"] == 3  # but the game still counts in the record


# Team -----------------------------------------------------------------------------------------


def test_team_record_and_side_split(load: Loader) -> None:
    page = load("pages/team/team-focus.json")
    # Eligible games only: M1 (sapphire, won) and M2 (amber, won); M3 has no teams.
    record = page["record"]
    assert (record["games"], record["wins"], record["losses"]) == (2, 2, 0)
    # The series is in progress: no counted result, so no series record.
    assert (record["series_wins"], record["series_losses"]) == (0, 0)
    split = page["side_split"]
    assert (split["amber"]["numerator"], split["amber"]["denominator"]) == (1, 1)
    assert (split["sapphire"]["numerator"], split["sapphire"]["denominator"]) == (1, 1)
    habits = page["objective_habits"]
    # AUSKR took the first guardian in M1 (amber, 442 s) and in M2 (sapphire, 500 s).
    fg = habits["first_guardian_rate"]
    assert (fg["numerator"], fg["denominator"]) == (0, 2)
    # Mid boss: 2 of M1's 4 claims; M2 had none, so it leaves the denominator.
    mid = habits["mid_boss_control"]
    assert (mid["numerator"], mid["denominator"], mid["interval"]) == (2, 4, None)
    # Soul lead at 12:00: M1 sapphire 56132 - amber 57882 = -1750; M2 amber 36000 - 54000.
    assert habits["soul_lead_720"] == {"value": (-1750 - 18000) / 2, "n": 2}


def test_team_roster_series_and_head_to_head(load: Loader) -> None:
    page = load("pages/team/team-focus.json")
    assert [r["player"]["account_id"] for r in page["current_roster"]] == FOCUS_PLAYERS
    assert {r["games"] for r in page["current_roster"]} == {2}
    assert len(page["roster_history"]) == 6
    [series] = page["series"]
    assert (series["series_id"], series["result_source"], series["winner"]) == (
        "shift06-finals-auskr-focus",
        "none",
        None,
    )
    assert series["score"] == {"team_a": 0, "team_b": 2}
    assert series["first_start_time"] == "2026-12-11T10:31:37Z"
    assert page["head_to_head"] == [
        {"opponent": AUSKR, "series_wins": 0, "series_losses": 0, "game_wins": 2, "game_losses": 0}
    ]
    # Team hero pool: picks in eligible games only (M3 is not counted for teams).
    assert {(h["hero"]["hero_id"], h["picks"], h["wins"]) for h in page["hero_pool"]} == {
        (hero, 2, 2) for hero in (14, 31, 50, 52, 65, 67)
    }


def test_teams_list(load: Loader) -> None:
    rows = load("pages/teams.json")["rows"]
    assert [r["team"] for r in rows] == [AUSKR, FOCUS]  # by name
    auskr = rows[0]
    assert (auskr["record"]["games"], auskr["record"]["wins"]) == (2, 0)
    assert auskr["last_played"] == "2026-12-11T11:30:00Z"
    assert auskr["aliases"] == []


# Event and home -------------------------------------------------------------------------------


def test_event_standings_and_series(load: Loader) -> None:
    page = load("pages/event/shift06.json")
    assert page["scope"]["event_id"] == "shift06"
    assert page["scope"]["label"] == "Night Shift #06"
    [group] = page["standings"]
    assert group["region"] == "APAC"
    # Unresolved series: no series wins, but its eligible games count (2-0 Team Focus).
    assert [(r["rank"], r["team"], r["game_wins"], r["game_diff"]) for r in group["rows"]] == [
        (1, FOCUS, 2, 2),
        (2, AUSKR, 0, -2),
    ]
    assert [s["series_id"] for s in page["series"]] == ["shift06-finals-auskr-focus"]
    assert page["ungrouped_games"] == []


def test_event_top_performers_and_hero_picks(load: Loader) -> None:
    page = load("pages/event/shift06.json")
    kda = [p for p in page["top_performers"] if p["metric_id"] == "kda"]
    # Over M1 + M2: 1810436837 (26 / 2 = 13), 446919781 (20 / 2 = 10), 348149028 (25 / 5 = 5).
    assert [(p["player"]["account_id"], p["stat"]["value"]) for p in kda] == [
        (POCKET, 13.0),
        (446919781, 10.0),
        (348149028, 5.0),
    ]
    assert kda[0]["team"] == FOCUS  # last team in the event (M2)
    # 12 heroes, each in both of the event's 2 matches.
    picks = page["hero_picks"]
    assert len(picks) == 12
    assert {(p["pick_rate"]["numerator"], p["pick_rate"]["denominator"]) for p in picks} == {(2, 2)}


def test_event_lists_ungrouped_games(load: Loader) -> None:
    page = load("pages/event/open1.json")
    assert page["standings"] == []
    assert [
        (g["match_id"], g["status"], g["winning_side"], g["winner"])
        for g in page["ungrouped_games"]
    ] == [
        (M3, "eligible_no_sides", "sapphire", None),
        (M4, "rejected", None, None),
    ]
    # Every open1 player has one game: under the top-performer threshold of two.
    assert page["top_performers"] == []


def test_home(load: Loader) -> None:
    page = load("pages/home.json")
    assert [s["series_id"] for s in page["latest_series"]] == ["shift06-finals-auskr-focus"]
    assert page["current_event"]["event"]["event_id"] == "shift06"
    assert page["current_event"]["standings"] == load("pages/event/shift06.json")["standings"]
    # open1 (2026-11-28, ISO week 48) is not in shift06's week (2026-W50): only shift06 shows.
    assert page["current_events"] == [page["current_event"]]
    assert page["top_performers"] == load("pages/event/shift06.json")["top_performers"]
    assert page["coverage"] == {
        "eligible_games": 2,
        "eligible_no_sides_games": 1,
        "events_covered": 2,
        "pending_games": 0,
    }
    # Every hero is in all 3 counted matches; Focus heroes won 2, AUSKR heroes 1. Top 10.
    leaders = page["hero_pick_leaders"]
    assert [h["hero"]["hero_id"] for h in leaders] == [14, 31, 50, 52, 65, 67, 10, 16, 19, 25]
    assert leaders[0]["pick_rate"]["value"] == 1.0
    assert leaders[0]["pick_rate"]["low_sample"] is False
    assert leaders[0]["win_rate"]["numerator"] == 2


def test_home_standings_cover_every_event_of_the_newest_week(
    tmp_path: Path,
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Move open1 into shift06's ISO week (2026-W50); the event order stays oldest first.
    def same_week(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
        dims = scope_dimensions(con)
        for event in dims["events"]:
            if event["event_id"] == "open1":
                event["start_date"] = "2026-12-09"
        return dims

    monkeypatch.setattr(pipeline, "scope_dimensions", same_week)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)
    page = json.loads((tmp_path / "pages/home.json").read_text(encoding="utf-8"))
    shift06 = json.loads((tmp_path / "pages/event/shift06.json").read_text(encoding="utf-8"))
    assert [e["event"]["event_id"] for e in page["current_events"]] == ["shift06", "open1"]
    assert page["current_events"][0]["standings"] == shift06["standings"]
    assert page["current_events"][1]["standings"] == []  # open1 has no series
    assert page["current_event"] == page["current_events"][0]
    # Top performers stay on the newest event.
    assert page["top_performers"] == shift06["top_performers"]


def _events(*dates: str | None) -> list[dict[str, Any]]:
    return [{"event_id": f"e{i}", "start_date": d} for i, d in enumerate(dates)]


def test_newest_week_keeps_the_newest_events_iso_week_newest_first() -> None:
    # 2026-12-07 is the Monday of 2026-W50, 2026-12-06 the Sunday of W49.
    events = _events("2026-12-06", "2026-12-07", "2026-12-09", "2026-12-11")
    assert newest_week(events) == ["e3", "e2", "e1"]
    # Weeks across a year boundary: 2026-12-31 and 2027-01-01 are both 2026-W53.
    assert newest_week(_events("2026-12-27", "2026-12-31", "2027-01-01")) == ["e2", "e1"]
    # Same week number, different ISO year: not the same week.
    assert newest_week(_events("2025-12-10", "2026-12-09")) == ["e1"]


def test_newest_week_falls_back_to_the_newest_event() -> None:
    assert newest_week([]) == []
    assert newest_week(_events("2026-12-09", None)) == ["e1"]
    # An undated older event is left out of a dated week.
    assert newest_week(_events(None, "2026-12-09", "2026-12-11")) == ["e2", "e1"]
    assert newest_week(_events("2026-12-09")) == ["e0"]


# Series results and ranks ---------------------------------------------------------------------


def test_completed_series_counts_in_records_and_standings(
    tmp_path: Path,
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Mark the series completed (DuckDB cannot UPDATE a row other tables reference).
    def completed(con: duckdb.DuckDBPyConnection) -> dict[str, SeriesRecord]:
        return {
            key: replace(
                record,
                series=record.series.model_copy(update={"status": SeriesStatus.COMPLETED}),
            )
            for key, record in load_series(con).items()
        }

    monkeypatch.setattr(pipeline, "load_series", completed)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)

    def read(relative: str) -> Any:
        return json.loads((tmp_path / relative).read_text(encoding="utf-8"))

    # Team Focus reached 2 wins in a bo3: inferred, from the registry rule.
    focus = read("pages/team/team-focus.json")
    assert (focus["record"]["series_wins"], focus["record"]["series_losses"]) == (1, 0)
    assert focus["series"][0]["result_source"] == "inferred"
    assert focus["series"][0]["winner"] == FOCUS
    assert focus["head_to_head"][0]["series_wins"] == 1
    assert read("pages/teams.json")["rows"][0]["record"]["series_losses"] == 1  # AUSKR
    rows = read("pages/event/shift06.json")["standings"][0]["rows"]
    assert [(r["team"], r["series_wins"], r["series_losses"]) for r in rows] == [
        (FOCUS, 1, 0),
        (AUSKR, 0, 1),
    ]


def test_tied_teams_share_a_rank(toy_db: duckdb.DuckDBPyConnection) -> None:
    refs = Refs(toy_db, {})
    table = {"team-focus": Record(1, 0, 2, 1), "auskr": Record(1, 0, 2, 1)}
    rows = standings_rows(table, refs)
    assert [(r["rank"], r["team"]) for r in rows] == [(1, AUSKR), (1, FOCUS)]  # tie: by name
    table["auskr"] = Record(1, 0, 3, 2)  # same series wins and diff, more game wins
    assert [r["team"] for r in standings_rows(table, refs)] == [AUSKR, FOCUS]

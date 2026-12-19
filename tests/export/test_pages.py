"""Exported values, hand-checked against the toy matches described in tests/db/conftest.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from db.conftest import M1, M2, M3, M4

from dlns.contracts import Contracts
from dlns.export import export

from .conftest import GENERATED_AT, Loader

SERIES = "shift06-finals-auskr-focus"
AUSKR = {"team_id": "auskr", "name": "AUSKR", "logo": None}
FOCUS = {"team_id": "team-focus", "name": "Team Focus", "logo": None}


def _player(page: dict[str, Any], slot: int) -> dict[str, Any]:
    players = (p for side in page["sides"] for p in side["players"])
    return next(p for p in players if p["player_slot"] == slot)


# Facts ----------------------------------------------------------------------------------------


def test_facts_copy_the_views(load: Loader, toy_db: duckdb.DuckDBPyConnection) -> None:
    for kind, view in (
        ("player_match", "v_player_match_facts"),
        ("team_match", "v_team_match_facts"),
        ("hero_match", "v_hero_match_facts"),
    ):
        rows = load(f"facts/{kind}.json")["rows"]
        (count,) = toy_db.execute(f"SELECT COUNT(*) FROM {view}").fetchone() or (0,)
        assert len(rows) == count, kind
    assert {r["match_id"] for r in load("facts/player_match.json")["rows"]} == {M1, M2, M3}


def test_player_facts_keep_nulls_and_abandons(load: Loader) -> None:
    rows = {(r["match_id"], r["account_id"]): r for r in load("facts/player_match.json")["rows"]}
    no_damage = rows[(M2, 446919781)]  # slot 1 in M2
    assert no_damage["damage"] is None
    assert no_damage["healing"] == 1000
    assert rows[(M2, 348149028)]["abandoned"] == 1  # slot 12 in M2
    assert rows[(M3, 446919781)]["team_id"] is None


def test_team_facts_cover_eligible_matches_only(load: Loader) -> None:
    rows = load("facts/team_match.json")["rows"]
    assert [(r["match_id"], r["side"], r["team_id"]) for r in rows] == [
        (M1, "amber", "auskr"),
        (M1, "sapphire", "team-focus"),
        (M2, "amber", "team-focus"),
        (M2, "sapphire", "auskr"),
    ]


def test_hero_facts_list_scope_matches(load: Loader) -> None:
    doc = load("facts/hero_match.json")
    assert [(m["match_id"], m["status"], m["region"]) for m in doc["scope_matches"]] == [
        (M1, "eligible", "APAC"),
        (M2, "eligible", "APAC"),
        (M3, "eligible_no_sides", None),
    ]


def test_dimensions_offer_values_of_counted_matches(load: Loader) -> None:
    dimensions = load("facts/player_match.json")["dimensions"]
    assert [(e["event_id"], e["order"]) for e in dimensions["events"]] == [
        ("open1", 0),
        ("shift06", 1),
    ]
    assert dimensions["regions"] == ["APAC"]
    assert dimensions["stages"] == ["finals"]
    assert dimensions["patches"] == []
    assert load("pages/matches.json")["dimensions"] == dimensions


# Match page -----------------------------------------------------------------------------------


def test_match_header_and_scoreboard(load: Loader) -> None:
    page = load(f"pages/match/{M1}.json")
    header = page["header"]
    assert header["start_time"] == "2026-12-11T10:31:37Z"
    assert (header["duration_s"], header["winning_side"], header["game_number"]) == (
        2591,
        "sapphire",
        1,
    )
    assert header["patch"] == {"value": None, "unavailable_reason": "patch_unknown"}
    amber, sapphire = page["sides"]
    assert (amber["side"], amber["team"], amber["won"]) == ("amber", AUSKR, False)
    assert (sapphire["side"], sapphire["team"], sapphire["won"]) == ("sapphire", FOCUS, True)
    assert amber["totals"] == {
        "kills": 27,
        "deaths": 30,
        "assists": 71,
        "net_worth": 274382,
        # Damage to the sapphire-owned objectives: three guardians and the undamaged core.
        "objective_damage": 3901 + 3674 + 4257 + 0,
    }
    assert [p["player_slot"] for p in amber["players"]] == [1, 2, 3, 4, 5, 6]
    assert _player(page, 11) == {
        "player": {"account_id": 1810436837, "name": "1810436837", "name_source": "account_id"},
        "player_slot": 11,
        "hero": {"hero_id": 50, "name": "Pocket", "portrait": None},
        "lane": {"value": None, "unavailable_reason": "lane_unclear"},
        "raw_assigned_lane": 6,
        "kills": 10,
        "deaths": 1,
        "assists": 13,
        "net_worth": 64405,
        "damage": {"value": 91775},
        "healing": {"value": 1882},
        "last_hits": 304,
        "denies": 0,
        "level": 36,
        "abandoned_s": None,
    }


def test_missing_damage_and_abandon_in_match_page(load: Loader) -> None:
    page = load(f"pages/match/{M2}.json")
    assert _player(page, 1)["damage"] == {"value": None, "unavailable_reason": "no_snapshot"}
    assert _player(page, 12)["abandoned_s"] == 900


def test_souls_lead_is_amber_minus_sapphire(load: Loader) -> None:
    points = load(f"pages/match/{M1}.json")["souls_lead"]["points"]
    assert points == [
        {"t_s": 720, "amber_net_worth": 57882, "sapphire_net_worth": 56132, "lead": 1750},
        {"t_s": 1800, "amber_net_worth": 185410, "sapphire_net_worth": 168621, "lead": 16789},
        {"t_s": 2591, "amber_net_worth": 274382, "sapphire_net_worth": 305509, "lead": -31127},
    ]
    # M2: amber (slots 7-12 after the swap) trailed 36k to 54k at 12:00.
    assert load(f"pages/match/{M2}.json")["souls_lead"]["points"] == [
        {"t_s": 720, "amber_net_worth": 36000, "sapphire_net_worth": 54000, "lead": -18000},
    ]


def test_objectives_in_destruction_order(load: Loader) -> None:
    objectives = load(f"pages/match/{M1}.json")["objectives"]
    assert [(o["name"], o["lost_by_side"], o["destroyed_s"]) for o in objectives] == [
        ("Tier1Lane1", "sapphire", {"value": 442}),
        ("Tier1Lane4", "sapphire", {"value": 534}),
        ("Tier1Lane3", "sapphire", {"value": 587}),
        ("Tier1Lane4", "amber", {"value": 631}),
        ("Tier1Lane1", "amber", {"value": 696}),
        ("Tier1Lane3", "amber", {"value": 794}),
        ("Core", "amber", {"value": 2591}),
        ("Core", "sapphire", {"value": None, "unavailable_reason": "not_destroyed"}),
    ]
    core = objectives[-1]
    assert core["lane"] == {"value": None, "unavailable_reason": "not_applicable"}
    assert core["first_damage_s"] == {"value": None, "unavailable_reason": "not_damaged"}
    assert core["taken_by_side"] == "amber"


def test_first_guardian(load: Loader) -> None:
    assert load(f"pages/match/{M1}.json")["first_guardian"] == {
        "value": {"side": "amber", "t_s": 442, "lane": {"value": "left"}}
    }
    # M2: the amber-owned left guardian fell at 500 s, so sapphire took the first one.
    assert load(f"pages/match/{M2}.json")["first_guardian"] == {
        "value": {"side": "sapphire", "t_s": 500, "lane": {"value": "left"}}
    }
    assert load(f"pages/match/{M3}.json")["first_guardian"] == {
        "value": None,
        "unavailable_reason": "not_destroyed",
    }


def test_mid_boss_and_pauses(load: Loader) -> None:
    page = load(f"pages/match/{M1}.json")
    assert [(m["t_s"], m["claimed_by_side"]) for m in page["mid_boss"]] == [
        (1115, "amber"),
        (1691, "amber"),
        (2068, "sapphire"),
        (2436, "sapphire"),
    ]
    assert [(p["t_s"], p["duration_s"], p["player"]["account_id"]) for p in page["pauses"]] == [
        (9, 0, 24362522),
        (9, 240, 24362522),
        (739, 0, 1810436837),
        (739, 10, 24362522),
    ]


def test_series_strip_lists_every_game(load: Loader) -> None:
    strip = load(f"pages/match/{M2}.json")["series_strip"]
    assert strip == [
        {
            "game_key": f"{SERIES}-g1",
            "game_number": 1,
            "match_id": M1,
            "status": "eligible",
            "winning_side": "sapphire",
            "winner": FOCUS,
            "duration_s": 2591,
        },
        {
            "game_key": f"{SERIES}-g2",
            "game_number": 2,
            "match_id": M2,
            "status": "eligible",
            "winning_side": "amber",
            "winner": FOCUS,
            "duration_s": 1800,
        },
    ]


def test_no_sides_match_has_no_team_info(load: Loader) -> None:
    page = load(f"pages/match/{M3}.json")
    assert page["header"]["status"] == "eligible_no_sides"
    assert [s["team"] for s in page["sides"]] == [None, None]
    assert page["series_strip"] == []
    assert page["souls_lead"]["points"] == []
    row = next(r for r in load("pages/matches.json")["rows"] if r["match_id"] == M3)
    assert (row["amber"], row["sapphire"], row["series"]) == (None, None, None)


# Matches page ---------------------------------------------------------------------------------


def test_matches_rows_newest_first_with_series_score(load: Loader) -> None:
    rows = load("pages/matches.json")["rows"]
    assert [r["match_id"] for r in rows] == [M2, M1, M3]
    m1 = rows[1]
    assert (m1["amber"], m1["sapphire"], m1["winning_side"]) == (AUSKR, FOCUS, "sapphire")
    # Team Focus (team_b) won both eligible games: 0-2 by the series_result winners.
    assert m1["series"] == {
        "series_id": SERIES,
        "game_number": 1,
        "team_a": AUSKR,
        "team_b": FOCUS,
        "score": {"team_a": 0, "team_b": 2},
    }
    assert m1["heroes"] == {"amber": [85, 72, 19, 10, 16, 25], "sapphire": [52, 31, 65, 14, 50, 67]}
    assert M4 not in [r["match_id"] for r in rows]


def test_series_score_names_its_teams_when_amber_is_team_b(load: Loader) -> None:
    """M2 swaps sides: amber is Team Focus, the registry's team B, so side order would mislead."""
    m2 = next(r for r in load("pages/matches.json")["rows"] if r["match_id"] == M2)
    assert (m2["amber"], m2["sapphire"], m2["winning_side"]) == (FOCUS, AUSKR, "amber")
    series = m2["series"]
    assert (series["team_a"], series["team_b"]) == (AUSKR, FOCUS)
    assert series["score"] == {"team_a": 0, "team_b": 2}


# Coverage page --------------------------------------------------------------------------------


def test_coverage_counts_and_reasons(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.execute(
        """
        INSERT INTO game (game_key, event_id, series_id, game_number, match_id, amber_team_id,
            sapphire_team_id, status, note, source, last_fetch_error) VALUES
          ('open1-m900000010', 'open1', NULL, NULL, 900000010, NULL, NULL, 'pending_api', NULL,
           'dlns_repo', 'HTTP 404'),
          ('shift06-finals-auskr-focus-g3', 'shift06', 'shift06-finals-auskr-focus', 3, NULL,
           NULL, NULL, 'forfeit', NULL, 'manual', NULL),
          ('open1-m900000011', 'open1', NULL, NULL, 900000011, 'auskr', 'team-focus',
           'eligible', NULL, 'dlns_repo', NULL)
        """
    )
    out = tmp_path / "data"
    export(toy_db, out, GENERATED_AT, contracts=contracts)
    page = json.loads((out / "pages/coverage.json").read_text(encoding="utf-8"))
    assert page["last_sync_utc"] is None
    assert page["totals"] == {
        "pending_api": 1,
        "eligible": 3,
        "eligible_no_sides": 1,
        "forfeit": 1,
        "unavailable": 0,
        "rejected": 1,
        "drafted": 0,
    }
    events = {e["event"]["event_id"]: e for e in page["events"]}
    assert list(events) == ["shift06", "open1"]  # newest first
    assert events["open1"]["counts"] == {
        "pending_api": 1,
        "eligible": 1,
        "eligible_no_sides": 1,
        "forfeit": 0,
        "unavailable": 0,
        "rejected": 1,
    }
    assert events["shift06"]["diagnostics"] == [
        f"series {SERIES}: unresolved (series is in_progress, not completed)"
    ]
    assert events["open1"]["diagnostics"] == []
    reasons = {g["game_key"]: (g["status"], g["reason"]) for g in page["games_not_in_stats"]}
    assert reasons == {
        f"{SERIES}-g3": ("forfeit", "forfeit: no match was played"),
        "open1-m900000003": ("rejected", "not 12 players"),
        "open1-m900000010": (
            "pending_api",
            "match not yet served by deadlock-api (last fetch error: HTTP 404)",
        ),
        "open1-m900000011": ("eligible", "match data missing from the build"),
    }


# Glossary -------------------------------------------------------------------------------------


def test_glossary_sources_name_real_facts_columns(load: Loader, contracts: Contracts) -> None:
    columns = {
        kind: set(
            contracts.schemas[f"facts-{kind.replace('_', '-')}"]["properties"]["rows"]["items"][
                "properties"
            ]
        )
        for kind in ("player_match", "team_match", "hero_match")
    }
    columns["hero_match"].add("scope_matches")
    entries = load("pages/glossary.json")["entries"]
    for entry in entries:
        for source in entry["facts_source"]:
            kind, _, column = source.partition(".")
            # A bare kind names the whole facts file (ban_rate: its ban rows and scope matches).
            assert column in ("", "*") or column in columns[kind], source
            assert kind in columns, source
    ban_rate = next(e for e in entries if e["metric_id"] == "ban_rate")
    assert (ban_rate["available"], ban_rate["unavailable_reason"]) == (True, None)
    assert ban_rate["facts_source"] == ["hero_match"]


def test_first_guardian_tie_has_no_first(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    # M3: both sides lose a guardian in the same second, so nobody was first.
    toy_db.execute(
        "INSERT INTO objective VALUES "
        "(?, 1, 0, 'amber', 'sapphire', 'guardian', 1, 'left', 600, 100, 1000, 0), "
        "(?, 4, 1, 'sapphire', 'amber', 'guardian', 4, 'right', 600, 90, 1200, 0)",
        [M3, M3],
    )
    out = tmp_path / "data"
    export(toy_db, out, GENERATED_AT, contracts=contracts)
    page = json.loads((out / f"pages/match/{M3}.json").read_text(encoding="utf-8"))
    assert page["first_guardian"] == {"value": None, "unavailable_reason": "not_applicable"}
    assert [o["first_damage_s"]["value"] for o in page["objectives"]] == [90, 100]

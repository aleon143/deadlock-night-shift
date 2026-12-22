"""End-to-end values of the three real fixture matches, checked against the payloads."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from dlns.db import TABLES

from .conftest import M1, M2, WEEK1, Query


def test_match_row_of_m1(query: Query) -> None:
    assert query(
        "SELECT start_time, duration_s, raw_winning_team, winning_side, match_mode, game_mode,"
        " patch_id, has_pauses FROM match WHERE match_id = ?",
        M1,
    ) == [(datetime(2026, 12, 11, 10, 31, 37, tzinfo=UTC), 2591, 1, "sapphire", 2, 1, None, True)]


def test_amber_took_the_first_guardian_of_m1_at_442_s(query: Query) -> None:
    assert query("SELECT taken_by_side, t_s FROM v_first_guardian WHERE match_id = ?", M1) == [
        ("amber", 442)
    ]
    assert query(
        "SELECT side, team_id, wins, first_guardian, first_guardian_decided"
        " FROM v_team_match_facts WHERE match_id = ? ORDER BY side",
        M1,
    ) == [("amber", "auskr", 0, 1, 1), ("sapphire", "team-focus", 1, 0, 1)]


@pytest.mark.parametrize(
    ("match_id", "lanes"),
    [
        (M1, "RRLCCLCLRCLR"),
        (M2, "LCCRLRLCRCLR"),
        (WEEK1, "LRCCRLRCLRLC"),
    ],
)
def test_observed_lanes_by_slot(query: Query, match_id: int, lanes: str) -> None:
    rows = query(
        "SELECT upper(lane[1]) FROM player_match WHERE match_id = ? ORDER BY player_slot", match_id
    )
    assert "".join(row[0] for row in rows) == lanes


def test_the_games_mvp_ranks_are_stored(query: Query) -> None:
    ranks = "SELECT mvp_rank, player_slot FROM player_match WHERE match_id = ? AND mvp_rank > 0"
    assert sorted(query(ranks, M1)) == [(1, 11), (2, 3), (3, 1)]
    # The payload says 0 for everyone else, which is not a rank.
    assert query(
        "SELECT COUNT(*) FROM player_match WHERE match_id = ? AND mvp_rank IS NULL", M1
    ) == [(9,)]
    assert query("SELECT source FROM v_match_mvp WHERE match_id = ?", M1) == [("game",)]


def test_every_side_splits_two_per_lane(query: Query) -> None:
    assert query("SELECT DISTINCT COUNT(*) FROM player_match GROUP BY match_id, side, lane") == [
        (2,)
    ]


def test_raw_assigned_lane_is_kept_but_is_not_the_lane(query: Query) -> None:
    rows = query(
        "SELECT raw_assigned_lane, COUNT(DISTINCT lane) FROM player_match WHERE match_id = ?"
        " GROUP BY raw_assigned_lane ORDER BY 1",
        M1,
    )
    assert [raw for raw, _ in rows] == [1, 4, 6]
    assert any(lanes > 1 for _, lanes in rows)


@pytest.mark.parametrize(
    ("match_id", "objectives", "destroyed", "kda"),
    [(M1, 26, 20, (57, 57, 171)), (M2, 26, 16, (52, 52, 140)), (WEEK1, 26, 14, (38, 38, 92))],
)
def test_objective_and_kda_totals(
    query: Query, match_id: int, objectives: int, destroyed: int, kda: tuple[int, int, int]
) -> None:
    assert query(
        "SELECT COUNT(*), COUNT(destroyed_s) FROM objective WHERE match_id = ?", match_id
    ) == [(objectives, destroyed)]
    assert query(
        "SELECT SUM(kills), SUM(deaths), SUM(assists) FROM player_match WHERE match_id = ?",
        match_id,
    ) == [kda]


def test_player_rows_use_top_level_totals_and_the_last_sample(query: Query) -> None:
    # Slot 1 and slot 12 of M1. Slot 12 has 4 deaths at top level but 6 in its last sample.
    assert query(
        "SELECT account_id, side, team_id, hero_id, kills, deaths, assists, net_worth, last_hits,"
        " denies, level, damage, healing, abandoned_s FROM player_match"
        " WHERE match_id = ? AND player_slot IN (1, 12) ORDER BY player_slot",
        M1,
    ) == [
        (446919781, "amber", "auskr", 85, 4, 1, 13, 46066, 210, 7, 35, 50707, 203, None),
        (348149028, "sapphire", "team-focus", 67, 0, 4, 22, 45809, 230, 7, 35, 24877, 6509, None),
    ]
    assert query(
        "SELECT deaths FROM snapshot WHERE match_id = ? AND account_id = 348149028 AND t_s = 2591",
        M1,
    ) == [(6,)]


def test_deaths_match_the_top_level_death_count(query: Query) -> None:
    assert query(
        "SELECT COUNT(*) FROM player_match AS pm WHERE deaths <> (SELECT COUNT(*) FROM death AS d"
        " WHERE d.match_id = pm.match_id AND d.account_id = pm.account_id)"
    ) == [(0,)]
    assert query(
        "SELECT death_index, t_s FROM death WHERE match_id = ? AND account_id = 446919781", M1
    ) == [(1, 1542)]


def test_snapshots_keep_every_sample_time(query: Query) -> None:
    assert query(
        "SELECT t_s, COUNT(*), SUM(net_worth) FROM snapshot WHERE match_id = ?"
        " GROUP BY t_s ORDER BY t_s",
        M1,
    ) == [
        (180, 12, 21344),
        (360, 12, 44676),
        (540, 12, 73649),
        (720, 12, 114014),
        (900, 12, 147379),
        (2591, 12, 579891),
    ]
    assert query(
        "SELECT side, soul_lead_720 FROM v_team_match_facts WHERE match_id = ? ORDER BY side", M1
    ) == [("amber", 1750), ("sapphire", -1750)]


def test_sentinel_zeros_become_null(query: Query) -> None:
    # Sapphire's patron (Core, id 0) survived M1 and was never damaged.
    assert query(
        "SELECT kind, lost_by_side, taken_by_side, destroyed_s, first_damage_s FROM objective"
        " WHERE match_id = ? AND raw_team = 1 AND raw_objective_id = 0",
        M1,
    ) == [("patron", "sapphire", "amber", None, None)]
    assert query("SELECT COUNT(*) FROM objective WHERE destroyed_s = 0 OR first_damage_s = 0") == [
        (0,)
    ]
    # The week 1 payload has abandon_match_time_s = null, the newer ones 0: both mean "stayed".
    assert query("SELECT COUNT(abandoned_s) FROM player_match") == [(0,)]


def test_objective_lanes_and_kinds(query: Query) -> None:
    assert query(
        "SELECT kind, COUNT(*), COUNT(lane) FROM objective WHERE match_id = ? GROUP BY kind"
        " ORDER BY kind",
        M1,
    ) == [
        ("base_guardian", 6, 6),
        ("guardian", 6, 6),
        ("patron", 2, 0),
        ("patron_phase", 2, 0),
        ("shrine", 4, 0),
        ("walker", 6, 6),
    ]


def test_mid_boss_and_pauses_of_m1(query: Query) -> None:
    assert query(
        "SELECT kill_index, t_s, killed_by_side, claimed_by_side FROM mid_boss WHERE match_id = ?"
        " ORDER BY kill_index",
        M1,
    ) == [
        (1, 1115, "amber", "amber"),
        (2, 1691, "amber", "amber"),
        (3, 2068, "sapphire", "sapphire"),
        (4, 2436, "sapphire", "sapphire"),
    ]
    assert query(
        "SELECT pause_index, t_s, duration_s, player_slot FROM pause WHERE match_id = ?"
        " ORDER BY pause_index",
        M1,
    ) == [(1, 9, 0, 2), (2, 9, 240, 2), (3, 739, 0, 11), (4, 739, 10, 2)]
    # M2: sapphire killed the first mid boss but amber claimed it.
    assert query(
        "SELECT killed_by_side, claimed_by_side FROM mid_boss"
        " WHERE match_id = ? AND kill_index = 1",
        M2,
    ) == [("sapphire", "amber")]


def test_fact_views_have_no_fan_out(query: Query) -> None:
    assert query("SELECT COUNT(*) FROM v_match_scope") == [(3,)]
    for view in ("v_player_match_facts", "v_hero_match_facts"):
        assert query(f"SELECT match_id, COUNT(*) FROM {view} GROUP BY match_id ORDER BY 1") == [
            (WEEK1, 12),
            (M1, 12),
            (M2, 12),
        ]
    assert query(
        "SELECT match_id, COUNT(*), SUM(games), SUM(wins) FROM v_team_match_facts"
        " GROUP BY match_id ORDER BY 1"
    ) == [(M1, 2, 2, 1), (M2, 2, 2, 1)]
    # Team totals equal the sum of their player rows: nothing is counted twice.
    assert query(
        "SELECT SUM(kills), SUM(net_worth), SUM(objectives_taken) FROM v_team_match_facts"
        " WHERE match_id = ?",
        M1,
    ) == [(57, 579891, 20)]


def test_game_without_sides_has_no_team_identity(query: Query) -> None:
    assert query(
        "SELECT side, raw_team, team_id FROM match_side WHERE match_id = ? ORDER BY side", WEEK1
    ) == [("amber", 0, None), ("sapphire", 1, None)]
    assert query("SELECT COUNT(team_id) FROM player_match WHERE match_id = ?", WEEK1) == [(0,)]
    assert query("SELECT COUNT(*) FROM v_team_match_facts WHERE match_id = ?", WEEK1) == [(0,)]
    assert query(
        "SELECT status, COUNT(*), SUM(wins) FROM v_player_match_facts WHERE match_id = ?"
        " GROUP BY status",
        WEEK1,
    ) == [("eligible_no_sides", 12, 6)]


def test_roster_spells_span_both_finals_games(query: Query) -> None:
    assert query(
        "SELECT team_id, COUNT(*), MIN(games), MAX(games), MIN(first_match_id), MAX(last_match_id)"
        " FROM roster_spell GROUP BY team_id ORDER BY team_id"
    ) == [("auskr", 6, 2, 2, M1, M2), ("team-focus", 6, 2, 2, M1, M2)]


def test_reference_tables_are_filled(query: Query) -> None:
    assert query("SELECT COUNT(*) FROM objective_kind") == [(13,)]
    assert query("SELECT name, class_name, image_small_url FROM hero WHERE hero_id = 25") == [
        ("Warden", "hero_warden", None)
    ]
    assert query(
        "SELECT COUNT(*) FROM player_match AS pm JOIN hero AS h ON h.hero_id = pm.hero_id"
    ) == [(36,)]


def test_every_schema_table_exists_in_the_file(built_path: Path) -> None:
    with duckdb.connect(str(built_path), read_only=True) as con:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert set(TABLES) <= tables

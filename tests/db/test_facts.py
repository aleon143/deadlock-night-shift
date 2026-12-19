"""Additive fact views give the hand-computed sums for the toy matches (see conftest)."""

from __future__ import annotations

from typing import Any

import duckdb
import pytest

from .conftest import M1, M1_PLAYERS, M2, M3, M4


def _one(con: duckdb.DuckDBPyConnection, sql: str, *params: object) -> dict[str, Any]:
    cursor = con.execute(sql, list(params))
    row = cursor.fetchone()
    assert row is not None
    return dict(zip([d[0] for d in cursor.description], row, strict=True))


def test_scope_keeps_only_eligible_statuses(toy_db: duckdb.DuckDBPyConnection) -> None:
    rows = toy_db.execute(
        "SELECT match_id, status, region, stage FROM v_match_scope ORDER BY match_id"
    ).fetchall()
    assert rows == [
        (M1, "eligible", "APAC", "finals"),
        (M2, "eligible", "APAC", "finals"),
        # Ungrouped game of a two-region event: region and stage are unknown.
        (M3, "eligible_no_sides", None, None),
    ]


def test_player_facts_exclude_rejected_games(toy_db: duckdb.DuckDBPyConnection) -> None:
    row = _one(toy_db, "SELECT COUNT(*) AS n FROM v_player_match_facts WHERE match_id = ?", M4)
    assert row["n"] == 0
    assert _one(toy_db, "SELECT COUNT(*) AS n FROM v_player_match_facts")["n"] == 36


def test_player_facts_sum_across_matches(toy_db: duckdb.DuckDBPyConnection) -> None:
    row = _one(
        toy_db,
        """
        SELECT SUM(games) AS games, SUM(wins) AS wins, SUM(kills) AS kills,
               SUM(damage) AS damage, COUNT(damage) AS damage_games,
               SUM(duration_s) AS duration_s, SUM(abandoned) AS abandoned
        FROM v_player_match_facts WHERE account_id = 446919781
        """,
    )
    # M1 amber loss (4 kills), M2 sapphire loss (1 kill, no damage), M3 sapphire win (2 kills).
    assert row == {
        "games": 3,
        "wins": 1,
        "kills": 7,
        "damage": 60707,
        "damage_games": 2,
        "duration_s": 2591 + 1800 + 1500,
        "abandoned": 0,
    }


def test_player_facts_flag_abandons(toy_db: duckdb.DuckDBPyConnection) -> None:
    row = _one(
        toy_db,
        "SELECT SUM(abandoned) AS abandoned FROM v_player_match_facts WHERE account_id = ?",
        348149028,
    )
    assert row["abandoned"] == 1


def test_team_facts_for_real_match(toy_db: duckdb.DuckDBPyConnection) -> None:
    sql = "SELECT * FROM v_team_match_facts WHERE match_id = ? AND team_id = ?"
    amber = _one(toy_db, sql, M1, "auskr")
    assert {k: amber[k] for k in amber if k not in {"match_id", "event_id", "series_id"}} == {
        "team_id": "auskr",
        "opponent_team_id": "team-focus",
        "side": "amber",
        "status": "eligible",
        "region": "APAC",
        "stage": "finals",
        "patch_id": None,
        "games": 1,
        "wins": 0,
        "kills": 27,
        "deaths": 30,
        "assists": 71,
        "net_worth": 274382,
        "damage": 208079,
        "healing": 56133,
        "duration_s": 2591,
        "objectives_taken": 3,
        "objectives_lost": 4,
        "guardians_taken": 3,
        "objective_damage": 11832,
        "first_guardian_decided": 1,
        "first_guardian": 1,
        "mid_boss_claims": 2,
        "match_mid_boss_claims": 4,
        "soul_lead_720": 1750,
        "comeback_wins": 0,
        "comeback_decided_wins": 0,
    }
    sapphire = _one(toy_db, sql, M1, "team-focus")
    assert (sapphire["wins"], sapphire["first_guardian"], sapphire["soul_lead_720"]) == (
        1,
        0,
        -1750,
    )
    assert (sapphire["objective_damage"], sapphire["objectives_taken"]) == (21520, 4)
    # The toy rows hold 3 of the 11 snapshots the API records, so a non-comeback is not decided.
    assert (sapphire["comeback_wins"], sapphire["comeback_decided_wins"]) == (0, 0)


def test_team_facts_comeback_and_incomplete_damage(toy_db: duckdb.DuckDBPyConnection) -> None:
    sql = "SELECT * FROM v_team_match_facts WHERE match_id = ? AND team_id = ?"
    focus = _one(toy_db, sql, M2, "team-focus")
    assert focus["side"] == "amber"
    assert focus["soul_lead_720"] == -18000
    assert focus["comeback_wins"] == 1  # trailed 36k vs 54k (20%) and won
    assert focus["damage"] == 120000
    assert focus["match_mid_boss_claims"] == 0
    auskr = _one(toy_db, sql, M2, "auskr")
    # One AUSKR player has no damage recorded, so the team total is unknown, not partial.
    assert auskr["damage"] is None
    assert auskr["healing"] == 6000
    assert (auskr["first_guardian"], auskr["guardians_taken"]) == (1, 1)


def test_team_facts_sum_over_scope(toy_db: duckdb.DuckDBPyConnection) -> None:
    rows = toy_db.execute(
        """
        SELECT team_id, SUM(games), SUM(wins), SUM(objective_damage), SUM(first_guardian),
               SUM(first_guardian_decided), SUM(soul_lead_720), SUM(comeback_wins)
        FROM v_team_match_facts GROUP BY team_id ORDER BY team_id
        """
    ).fetchall()
    # M3 (eligible_no_sides) has no team identity and is absent.
    assert rows == [
        ("auskr", 2, 0, 11832 + 2000, 2, 2, 1750 + 18000, 0),
        ("team-focus", 2, 2, 21520 + 700, 0, 2, -1750 - 18000, 1),
    ]


@pytest.mark.parametrize(
    ("hero_id", "side", "picks", "scope_matches"),
    [
        # Hero 25 (Warden): amber in M1, sapphire in M2 and M3 (no sides).
        (25, None, 3, 3),
        (25, "amber", 1, 2),
        (25, "sapphire", 1, 2),
        # Hero 67 (Paige): sapphire in M1, amber in M2 and M3.
        (67, "amber", 1, 2),
        (67, None, 3, 3),
    ],
)
def test_hero_pick_rate_inputs_follow_side_rule(
    toy_db: duckdb.DuckDBPyConnection,
    hero_id: int,
    side: str | None,
    picks: int,
    scope_matches: int,
) -> None:
    """Plan section 11: with a side filter, eligible_no_sides games leave both terms."""
    status_filter = "TRUE" if side is None else "status = 'eligible'"
    side_filter = "TRUE" if side is None else "side = ?"
    params: list[object] = [hero_id] if side is None else [hero_id, side]
    numerator = toy_db.execute(
        f"SELECT SUM(picks) FROM v_hero_match_facts "
        f"WHERE hero_id = ? AND {side_filter} AND {status_filter}",
        params,
    ).fetchone()
    denominator = toy_db.execute(
        f"SELECT COUNT(*) FROM v_match_scope WHERE {status_filter}"
    ).fetchone()
    assert (numerator, denominator) == ((picks,), (scope_matches,))


def test_first_guardian_regression_fixture(toy_db: duckdb.DuckDBPyConnection) -> None:
    row = _one(toy_db, "SELECT * FROM v_first_guardian WHERE match_id = ?", M1)
    assert row == {"match_id": M1, "taken_by_side": "amber", "t_s": 442}


def _comeback(con: duckdb.DuckDBPyConnection, match_id: int) -> tuple[int, int]:
    row = _one(
        con,
        "SELECT * FROM v_team_match_facts WHERE match_id = ? AND team_id = ?",
        match_id,
        "team-focus",
    )
    return row["comeback_wins"], row["comeback_decided_wins"]


def test_comeback_is_undecided_without_complete_snapshots(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    """Team Focus won both games: M1 without a comeback, M2 with one."""
    one_player = "(SELECT MIN(account_id) FROM player_match WHERE match_id = ?)"
    toy_db.execute(
        f"DELETE FROM snapshot WHERE match_id = ? AND t_s = 1800 AND account_id = {one_player}",
        [M1, M1],
    )
    assert _comeback(toy_db, M1) == (0, 0)
    toy_db.execute("DELETE FROM snapshot WHERE match_id = ?", [M1])
    assert _comeback(toy_db, M1) == (0, 0)
    assert _comeback(toy_db, M2) == (1, 1)


def test_first_guardian_is_undecided_when_both_sides_take_one_in_the_same_second(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    toy_db.execute(
        "UPDATE objective SET destroyed_s = 400 WHERE match_id = ? AND kind = 'guardian'", [M1]
    )
    sides = toy_db.execute(
        "SELECT COUNT(DISTINCT taken_by_side) FROM objective WHERE match_id = ?"
        " AND kind = 'guardian' AND destroyed_s = 400",
        [M1],
    ).fetchone()
    assert sides == (2,)
    assert toy_db.execute(
        "SELECT SUM(first_guardian), SUM(first_guardian_decided) FROM v_team_match_facts"
        " WHERE match_id = ?",
        [M1],
    ).fetchone() == (0, 0)


REAL_SNAPSHOT_TIMES = [180, 360, 540, 720, 900, 1200, 1500, 1800, 2100, 2400, 2591]


def test_expected_snapshot_times_match_the_real_payload(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    """Match 152324662 (2591 s) has exactly these stats[] timestamps in the full API payload."""
    times = toy_db.execute(
        "SELECT t_s FROM v_expected_snapshot WHERE match_id = ? ORDER BY t_s", [M1]
    ).fetchall()
    assert [t for (t,) in times] == REAL_SNAPSHOT_TIMES


def _fill_m1_snapshots(con: duckdb.DuckDBPyConnection) -> None:
    """Copy the 720 s rows to every expected time M1 lacks, so its history is complete."""
    con.execute(
        """
        INSERT INTO snapshot (match_id, account_id, t_s, net_worth, kills, deaths, assists)
        SELECT s.match_id, s.account_id, e.t_s, s.net_worth, 0, 0, 0
        FROM snapshot AS s
        JOIN v_expected_snapshot AS e ON e.match_id = s.match_id
        WHERE s.match_id = ? AND s.t_s = 720
          AND e.t_s NOT IN (SELECT DISTINCT t_s FROM snapshot WHERE match_id = ?)
        """,
        [M1, M1],
    )


def test_complete_history_decides_a_win_without_comeback(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    _fill_m1_snapshots(toy_db)
    assert _comeback(toy_db, M1) == (0, 1)


def test_one_missing_snapshot_time_leaves_the_win_undecided(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    """Codex round 2: removing every row of one timestamp hid the gap."""
    _fill_m1_snapshots(toy_db)
    toy_db.execute("DELETE FROM snapshot WHERE match_id = ? AND t_s = 1500", [M1])
    assert _comeback(toy_db, M1) == (0, 0)


def _draft(con: duckdb.DuckDBPyConnection, match_id: int) -> None:
    """A draft for ``match_id``: two bans each (heroes 1-4), picks equal to M1's heroes."""
    rows: list[list[object]] = [
        [match_id, 1, "amber", "ban", 1],
        [match_id, 2, "sapphire", "ban", 2],
        [match_id, 3, "amber", "ban", 3],
        [match_id, 4, "sapphire", "ban", 4],
    ]
    for _, _, raw_team, hero, *_ in M1_PLAYERS:
        rows.append([match_id, None, "amber" if raw_team == 0 else "sapphire", "pick", hero])
    con.executemany("INSERT INTO draft VALUES (?, ?, ?, ?, ?)", rows)


def test_scope_flags_only_the_drafted_match(toy_db: duckdb.DuckDBPyConnection) -> None:
    _draft(toy_db, M1)
    rows = toy_db.execute(
        "SELECT match_id, drafted FROM v_match_scope ORDER BY match_id"
    ).fetchall()
    assert rows == [(M1, 1), (M2, 0), (M3, 0)]


def test_ban_facts_are_one_row_per_ban_with_the_banning_teams_id(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    _draft(toy_db, M1)
    cursor = toy_db.execute(
        "SELECT match_id, hero_id, side, status, event_id, region, stage, series_id, patch_id,"
        " team_id FROM v_hero_ban_facts ORDER BY hero_id"
    )
    assert [d[0] for d in cursor.description] == [
        "match_id", "hero_id", "side", "status", "event_id", "region", "stage", "series_id",
        "patch_id", "team_id",
    ]  # fmt: skip
    rows = cursor.fetchall()
    assert [(r[1], r[2], r[3], r[9]) for r in rows] == [
        (1, "amber", "eligible", "auskr"),
        (2, "sapphire", "eligible", "team-focus"),
        (3, "amber", "eligible", "auskr"),
        (4, "sapphire", "eligible", "team-focus"),
    ]


def test_ban_facts_of_a_game_without_sides_have_no_team(
    toy_db: duckdb.DuckDBPyConnection,
) -> None:
    _draft(toy_db, M3)
    rows = toy_db.execute("SELECT status, team_id FROM v_hero_ban_facts").fetchall()
    assert rows == [("eligible_no_sides", None)] * 4


def test_ban_facts_skip_matches_that_do_not_count(toy_db: duckdb.DuckDBPyConnection) -> None:
    toy_db.executemany("INSERT INTO draft VALUES (?, NULL, 'amber', 'ban', ?)", [[M4, 1], [M4, 2]])
    assert toy_db.execute("SELECT COUNT(*) FROM v_hero_ban_facts").fetchone() == (0,)

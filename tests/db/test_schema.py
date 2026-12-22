"""The DDL applies cleanly and its constraints reject rows the data never produces."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from dlns.db import FACT_VIEWS, TABLES, create_database, schema_sql

from .conftest import GAME, M1


def _names(con: duckdb.DuckDBPyConnection, table_type: str) -> set[str]:
    rows = con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type = ?", [table_type]
    ).fetchall()
    return {r[0] for r in rows}


def test_schema_creates_every_table_and_fact_view(empty_db: duckdb.DuckDBPyConnection) -> None:
    assert _names(empty_db, "BASE TABLE") == set(TABLES)
    assert set(FACT_VIEWS) <= _names(empty_db, "VIEW")


def test_schema_text_is_packaged() -> None:
    assert "CREATE TABLE player_match" in schema_sql()


def test_create_database_on_disk_refuses_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "dlns.duckdb"
    create_database(path).close()
    assert path.exists()
    with pytest.raises(FileExistsError):
        create_database(path)


def test_toy_data_satisfies_every_constraint(toy_db: duckdb.DuckDBPyConnection) -> None:
    count = toy_db.execute("SELECT COUNT(*) FROM player_match").fetchone()
    assert count == (48,)


def _series(stage: str, status: str, awarded: str) -> str:
    """A new series row with the given stage, status and awarded winner (SQL literal)."""
    return (
        "INSERT INTO team VALUES ('other', 'Other');"
        f"INSERT INTO series VALUES ('s2', 'shift06', 'APAC', '{stage}', 'auskr', 'team-focus',"
        f" 'bo3', '{status}', {awarded}, NULL)"
    )


# Each case: a statement that must fail on the populated toy database.
BAD_ROWS = {
    "bad side": f"INSERT INTO match_side VALUES ({M1}, 'red', 0, NULL)",
    "side disagrees with raw team": (
        "INSERT INTO match VALUES (1, '2026-01-01', 100, 0, 'sapphire', 2, 1, NULL, false)"
    ),
    "zero duration": "INSERT INTO match VALUES (1, '2026-01-01', 0, 0, 'amber', 2, 1, NULL, false)",
    "bad canonical lane": (
        f"UPDATE player_match SET lane = 'top' WHERE match_id = {M1} AND player_slot = 1"
    ),
    "duplicate slot": (
        "INSERT INTO hero VALUES (1, 'Infernus', 'hero_inferno', NULL);"
        f"INSERT INTO player_match VALUES ({M1}, 555, 1, 0, 'amber', 'auskr', 1, NULL, NULL,"
        " 0, 0, 0, 0, 0, 0, 0, NULL, NULL, NULL, NULL)"
    ),
    "negative kills": f"UPDATE player_match SET kills = -1 WHERE match_id = {M1}",
    "raw zero destroyed time": (
        f"UPDATE objective SET destroyed_s = 0 WHERE match_id = {M1} AND raw_objective_id = 1"
    ),
    "objective lane mismatch": (
        f"UPDATE objective SET lane = 'right' WHERE match_id = {M1} AND raw_objective_id = 1"
    ),
    "objective lane missing for a known raw lane": (
        f"UPDATE objective SET lane = NULL WHERE match_id = {M1} AND raw_objective_id = 1"
    ),
    "objective lane without a raw lane": (
        f"UPDATE objective SET raw_objective_lane = NULL WHERE match_id = {M1}"
        " AND raw_objective_id = 1"
    ),
    "taken by the side that lost it": (
        f"UPDATE objective SET taken_by_side = lost_by_side WHERE match_id = {M1}"
    ),
    "unknown objective kind": "INSERT INTO objective_kind VALUES (40, 'Thing', 'tower', NULL)",
    "unknown raw objective id": (
        f"INSERT INTO objective VALUES ({M1}, 41, 0, 'amber', 'sapphire', 'guardian', NULL, NULL,"
        " NULL, NULL, 0, 0)"
    ),
    "abandon sentinel zero": f"UPDATE player_match SET abandoned_s = 0 WHERE match_id = {M1}",
    "unknown game status": (
        "UPDATE game SET status = 'maybe' WHERE game_key = 'shift06-finals-auskr-focus-g1'"
    ),
    "eligible game without teams": (
        "UPDATE game SET amber_team_id = NULL WHERE game_key = 'shift06-finals-auskr-focus-g1'"
    ),
    "eligible game without match id": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', NULL, NULL, NULL, 'auskr', 'team-focus',"
        " 'eligible', NULL, 'manual', NULL, NULL)"
    ),
    "forfeit with match id": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', NULL, NULL, 5, NULL, NULL, 'forfeit', 'ff',"
        " 'manual', NULL, NULL)"
    ),
    "rejected game without note": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', NULL, NULL, NULL, NULL, NULL, 'rejected',"
        " NULL, 'manual', NULL, NULL)"
    ),
    "ungrouped game with game number": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', NULL, 2, 6, NULL, NULL, 'eligible_no_sides',"
        " NULL, 'manual', NULL, NULL)"
    ),
    "duplicate game number in series": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', 'shift06-finals-auskr-focus', 1, 7, 'auskr',"
        " 'team-focus', 'eligible', NULL, 'manual', NULL, NULL)"
    ),
    "duplicate match id across games": (
        f"INSERT INTO {GAME} VALUES ('x', 'shift06', NULL, NULL, {M1}, NULL, NULL,"
        " 'eligible_no_sides', NULL, 'manual', NULL, NULL)"
    ),
    "awarded winner not in series": _series("finals", "completed", "'other'"),
    "bad series status": _series("finals", "done", "NULL"),
    "bad stage": _series("FINALS", "completed", "NULL"),
    "bad team slug": "INSERT INTO team VALUES ('Melee Creeps', 'Melee Creeps')",
    "mid boss side disagrees with raw": (
        f"UPDATE mid_boss SET claimed_by_side = 'sapphire' WHERE match_id = {M1} AND kill_index = 1"
    ),
    "snapshot for unknown player": (
        f"INSERT INTO snapshot (match_id, account_id, t_s, net_worth, kills, deaths, assists)"
        f" VALUES ({M1}, 1, 720, 0, 0, 0, 0)"
    ),
}


@pytest.mark.parametrize("statement", BAD_ROWS.values(), ids=BAD_ROWS.keys())
def test_constraints_reject_bad_rows(toy_db: duckdb.DuckDBPyConnection, statement: str) -> None:
    with pytest.raises(duckdb.ConstraintException):
        toy_db.execute(statement)

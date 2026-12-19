"""The curated tables accept every registry the validator accepts."""

from pathlib import Path

import duckdb
import pytest

from dlns.db.registry_rows import insert_registry
from dlns.registry import load_registry

ROOT = Path(__file__).parents[2]
REGISTRIES = {
    "seed": ROOT / "data" / "nightshift",
    "fixture": ROOT / "tests" / "fixtures" / "dlns" / "registry",
}


@pytest.mark.parametrize("name", REGISTRIES)
def test_every_registry_row_loads(empty_db: duckdb.DuckDBPyConnection, name: str) -> None:
    registry = load_registry(REGISTRIES[name])
    assert registry.load_issues == ()
    insert_registry(empty_db, registry)
    expected = {
        "event": len(registry.events),
        "team": len(registry.teams),
        "team_alias": len(registry.team_aliases),
        "player": len(registry.players),
        "patch": len(registry.patches),
        "series": len(registry.series),
        "game": len(registry.games),
        "source_note": len(registry.source_notes),
        "draft": len(registry.drafts),
    }
    for table, count in expected.items():
        assert empty_db.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (count,), table


def test_fetch_error_is_attached_to_its_game(empty_db: duckdb.DuckDBPyConnection) -> None:
    registry = load_registry(REGISTRIES["fixture"])
    insert_registry(empty_db, registry)
    expected = {
        r.value.game_key: r.value.last_error for r in registry.fetch_state if r.value.last_error
    }
    stored = empty_db.execute(
        "SELECT game_key, last_fetch_error FROM game WHERE last_fetch_error IS NOT NULL"
    ).fetchall()
    assert expected
    assert dict(stored) == expected


def test_source_notes_load_and_need_a_registered_match(
    empty_db: duckdb.DuckDBPyConnection,
) -> None:
    insert_registry(empty_db, load_registry(REGISTRIES["seed"]))
    rows = empty_db.execute("SELECT source, COUNT(*) FROM source_note GROUP BY source").fetchall()
    assert rows == [("dlns-stats", 17)]
    with pytest.raises(duckdb.ConstraintException):
        empty_db.execute("INSERT INTO source_note VALUES (999999999, 'dlns-stats', 'x')")
    with pytest.raises(duckdb.ConstraintException):
        empty_db.execute("INSERT INTO source_note VALUES (40948993, 'dlns-stats', 'again')")


def test_drafts_need_a_registered_match_and_unique_heroes(
    empty_db: duckdb.DuckDBPyConnection,
) -> None:
    insert_registry(empty_db, load_registry(REGISTRIES["seed"]))
    match_id, hero_id = empty_db.execute(
        "SELECT match_id, hero_id FROM draft WHERE kind = 'ban' LIMIT 1"
    ).fetchone() or (0, 0)
    with pytest.raises(duckdb.ConstraintException):
        empty_db.execute("INSERT INTO draft VALUES (999999999, NULL, 'amber', 'ban', 1)")
    with pytest.raises(duckdb.ConstraintException):
        empty_db.execute(
            "INSERT INTO draft VALUES (?, NULL, 'amber', 'ban', ?)", [match_id, hero_id]
        )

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

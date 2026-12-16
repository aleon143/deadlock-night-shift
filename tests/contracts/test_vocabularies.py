"""Enums, JSON contracts and SQL CHECKs must list the same values.

Each vocabulary is defined once as a Python enum; the contracts and the DDL repeat it because
they cannot import it. These tests stop the copies from drifting apart.
"""

import re
from collections.abc import Iterator
from enum import StrEnum

import duckdb
import pytest

from dlns.db import create_database
from dlns.domain.lanes import CanonicalLane
from dlns.domain.objectives import ObjectiveKind
from dlns.domain.sides import Side
from dlns.registry.enums import EventKind, GameStatus, Region, SeriesFormat, SeriesStatus, Stage

from .conftest import CONTRACTS, load_json

# Vocabulary, its name in defs.schema.json, and the SQL columns restricted to it.
VOCABULARIES: list[tuple[type[StrEnum], str, list[tuple[str, str]]]] = [
    (EventKind, "event_kind", [("event", "kind")]),
    (Region, "region", [("series", "region")]),
    (Stage, "stage", [("series", "stage")]),
    (SeriesFormat, "series_format", [("series", "format")]),
    (SeriesStatus, "series_status", [("series", "status")]),
    (GameStatus, "game_status", [("game", "status")]),
    (Side, "side", [("game", "reported_winner"), ("match_side", "side")]),
    (CanonicalLane, "lane", [("player_match", "lane"), ("objective", "lane")]),
    (ObjectiveKind, "objective_kind", [("objective_kind", "kind")]),
]
IDS = [name for _, name, _ in VOCABULARIES]


@pytest.fixture(scope="module")
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    connection = create_database()
    yield connection
    connection.close()


def _allowed_in_sql(con: duckdb.DuckDBPyConnection, table: str, column: str) -> set[str]:
    """Literals of the CHECK that restricts ``column`` (and only it) to a list of values."""
    checks = con.execute(
        "SELECT constraint_text FROM duckdb_constraints()"
        " WHERE table_name = ? AND constraint_type = 'CHECK'",
        [table],
    ).fetchall()
    pattern = re.compile(rf'CHECK\(+"?{column}"? IN \(([^()]*)\)+')
    found = [m.group(1) for (text,) in checks if (m := pattern.fullmatch(text))]
    assert len(found) == 1, f"{table}.{column}: {len(found)} value checks in {checks}"
    return set(re.findall(r"'([^']*)'", found[0]))


@pytest.mark.parametrize(("enum", "name", "columns"), VOCABULARIES, ids=IDS)
def test_contract_matches_enum(
    enum: type[StrEnum], name: str, columns: list[tuple[str, str]]
) -> None:
    defs = load_json(CONTRACTS / "defs.schema.json")["$defs"]
    assert set(defs[name]["enum"]) == set(enum)


@pytest.mark.parametrize(("enum", "name", "columns"), VOCABULARIES, ids=IDS)
def test_sql_checks_match_enum(
    con: duckdb.DuckDBPyConnection,
    enum: type[StrEnum],
    name: str,
    columns: list[tuple[str, str]],
) -> None:
    for table, column in columns:
        assert _allowed_in_sql(con, table, column) == set(enum), f"{table}.{column}"

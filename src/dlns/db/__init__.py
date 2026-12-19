"""DuckDB schema for the Night Shift analytics database.

The DDL lives in ``schema.sql`` next to this module; :func:`create_database` applies it to a
new database file or an in-memory database. Table and view meanings are documented in
``docs/schema.md``.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import duckdb

__all__ = ["FACT_VIEWS", "TABLES", "create_database", "schema_sql"]

#: Tables created by the schema, curated layer first, in dependency order.
TABLES: tuple[str, ...] = (
    "event",
    "team",
    "team_alias",
    "player",
    "patch",
    "series",
    "game",
    "source_note",
    "draft",
    "objective_kind",
    "hero",
    "match",
    "match_side",
    "player_match",
    "snapshot",
    "objective",
    "mid_boss",
    "death",
    "pause",
    "roster_spell",
)

#: Additive fact views, one per exported ``facts/*.json`` file, plus the match scope view.
FACT_VIEWS: tuple[str, ...] = (
    "v_match_scope",
    "v_player_match_facts",
    "v_team_match_facts",
    "v_hero_match_facts",
)

MEMORY = ":memory:"


def schema_sql() -> str:
    """Return the DDL text of the database schema."""
    return files("dlns.db").joinpath("schema.sql").read_text(encoding="utf-8")


def create_database(path: str | Path = MEMORY) -> duckdb.DuckDBPyConnection:
    """Create a database with every table and view of the schema and return a connection.

    Args:
        path: Database file to create, or ``":memory:"`` (the default) for an in-memory
            database. An existing file is refused so that a build never mixes old and new rows.

    Returns:
        An open connection; the caller closes it.

    Raises:
        FileExistsError: ``path`` names a file that already exists.
    """
    target = str(path)
    if target != MEMORY and Path(target).exists():
        raise FileExistsError(f"database already exists: {target}")
    connection = duckdb.connect(target)
    try:
        connection.execute(schema_sql())
    except BaseException:
        connection.close()
        raise
    return connection

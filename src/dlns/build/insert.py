"""Bulk row insertion for the build."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import batched

import duckdb

BATCH_ROWS = 500
"""Rows per INSERT statement: one multi-row statement is far faster than a statement per row
(``executemany``), which matters for the ~100k snapshot and death rows of the full dataset."""


def insert_rows(
    con: duckdb.DuckDBPyConnection,
    table: str,
    columns: Sequence[str],
    rows: Sequence[tuple[object, ...]],
) -> None:
    """Insert ``rows`` into ``table (columns)`` in order; an empty sequence inserts nothing."""
    one = f"({', '.join('?' for _ in columns)})"
    for batch in batched(rows, BATCH_ROWS):
        statement = (
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES {', '.join(one for _ in batch)}"
        )
        con.execute(statement, [value for row in batch for value in row])

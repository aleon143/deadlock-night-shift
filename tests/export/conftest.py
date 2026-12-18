"""Export the toy database (tests/db/conftest.py) into a temporary directory.

The toy rows are completed with the roster spells ``build`` derives from them.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import populate_toy

from dlns.build.roster import insert_roster_spells
from dlns.contracts import Contracts
from dlns.db import create_database
from dlns.export import export

GENERATED_AT = "2026-12-16T06:00:00Z"

Loader = Callable[[str], Any]


@pytest.fixture(scope="session")
def contracts() -> Contracts:
    """The contracts, loaded once."""
    return Contracts()


@pytest.fixture
def toy_db() -> Iterator[duckdb.DuckDBPyConnection]:
    """A fresh in-memory toy database that a test may extend with rows of its own."""
    con = create_database()
    populate_toy(con)
    insert_roster_spells(con)
    yield con
    con.close()


@pytest.fixture(scope="session")
def out_dir(tmp_path_factory: pytest.TempPathFactory, contracts: Contracts) -> Path:
    """The toy database exported once per session with a fixed timestamp; treat as read-only."""
    out = tmp_path_factory.mktemp("export") / "data"
    con = create_database()
    populate_toy(con)
    insert_roster_spells(con)
    export(con, out, GENERATED_AT, contracts=contracts)
    con.close()
    return out


@pytest.fixture(scope="session")
def load(out_dir: Path) -> Loader:
    """Parse an exported file by its path relative to the output directory."""

    def _load(relative: str) -> Any:
        return json.loads((out_dir / relative).read_text(encoding="utf-8"))

    return _load

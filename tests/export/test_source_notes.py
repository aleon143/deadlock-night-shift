"""``pages/source_notes.json``: hand-checked against the toy database (tests/db/conftest.py)."""

from __future__ import annotations

import re

import duckdb
from db.conftest import M1, M2, M4

from dlns.contracts import Contracts
from dlns.export.refs import Refs
from dlns.export.source_notes import SOURCE_URLS, source_notes_page
from dlns.registry.enums import NoteSource

from .conftest import GENERATED_AT, Loader

REVERSED = (
    "dlns-stats shows these sides reversed; the six accounts on each side play for the teams"
    " shown here."
)


def test_toy_export_has_no_notes(load: Loader) -> None:
    page = load("pages/source_notes.json")
    assert page == {
        "schema_version": "1.10.0",
        "generated_at": GENERATED_AT,
        "kind": "source_notes",
        "notes": [],
    }


def test_notes_carry_their_game_newest_first(
    toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.executemany(
        "INSERT INTO source_note VALUES (?, 'dlns-stats', ?)",
        [[M1, REVERSED], [M2, "dlns-stats names Other instead of AUSKR; x."], [M4, "rejected"]],
    )
    page = source_notes_page(toy_db, GENERATED_AT, Refs(toy_db, {}))
    contracts.validate("source-notes", page)
    # M4 is a rejected game: its match is archived (oldest start) but never counted.
    assert [n["match_id"] for n in page["notes"]] == [M2, M1, M4]
    by_id = {n["match_id"]: n for n in page["notes"]}
    assert by_id[M1] == {
        "match_id": M1,
        "source": "dlns-stats",
        "source_url": f"https://dlns-stats.co.uk/matches/{M1}",
        "note": REVERSED,
        "game_key": "shift06-finals-auskr-focus-g1",
        "event": {"event_id": "shift06", "name": "Night Shift #06"},
        "series_id": "shift06-finals-auskr-focus",
        "game_number": 1,
        "amber_team": {"team_id": "auskr", "name": "AUSKR", "logo": None},
        "sapphire_team": {"team_id": "team-focus", "name": "Team Focus", "logo": None},
        "start_time": "2026-12-11T10:31:37Z",
        "in_stats": True,
    }
    assert by_id[M2]["amber_team"] == {"team_id": "team-focus", "name": "Team Focus", "logo": None}
    assert by_id[M4]["start_time"] == "2025-10-01T19:00:00Z"
    assert by_id[M4]["in_stats"] is False
    assert by_id[M4]["series_id"] is None
    assert by_id[M4]["amber_team"] is None


def test_source_vocabulary_matches_contract_and_sql(
    contracts: Contracts, toy_db: duckdb.DuckDBPyConnection
) -> None:
    item = contracts.schemas["source-notes"]["properties"]["notes"]["items"]
    assert set(item["properties"]["source"]["enum"]) == {s.value for s in NoteSource}
    assert set(SOURCE_URLS) == set(NoteSource)
    (check,) = toy_db.execute(
        "SELECT constraint_text FROM duckdb_constraints()"
        " WHERE table_name = 'source_note' AND constraint_type = 'CHECK'"
    ).fetchone() or ("",)
    assert set(re.findall(r"'([^']+)'", check)) == {s.value for s in NoteSource}


def test_note_without_match_data_comes_last(
    toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.execute(
        "INSERT INTO game (game_key, event_id, match_id, status, source)"
        " VALUES ('open1-m900000009', 'open1', 900000009, 'pending_api', 'manual')"
    )
    toy_db.executemany("INSERT INTO source_note VALUES (?, 'dlns-stats', 'x')", [[900000009], [M4]])
    page = source_notes_page(toy_db, GENERATED_AT, Refs(toy_db, {}))
    contracts.validate("source-notes", page)
    assert [n["match_id"] for n in page["notes"]] == [M4, 900000009]
    assert page["notes"][1]["start_time"] is None
    assert page["notes"][1]["in_stats"] is False

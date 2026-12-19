"""The export as a whole: file layout, validity, determinism and failure behaviour."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import ACCOUNTS, HEROES, M1, M2, M3, populate_toy

from dlns.contracts import ContractError, Contracts
from dlns.db import create_database
from dlns.export import export, main, pipeline
from dlns.export.writer import render

from .conftest import GENERATED_AT

EXPECTED_FILES = sorted(
    [
        "facts/hero_match.json",
        "facts/player_match.json",
        "facts/team_match.json",
        "index.json",
        "pages/coverage.json",
        "pages/event/open1.json",
        "pages/event/shift06.json",
        "pages/glossary.json",
        "pages/h2h/auskr--team-focus.json",
        "pages/heroes.json",
        *(f"pages/hero/{hero}.json" for hero in sorted(HEROES)),
        "pages/home.json",
        "pages/leaderboards.json",
        f"pages/match/{M1}.json",
        f"pages/match/{M2}.json",
        f"pages/match/{M3}.json",
        "pages/matches.json",
        *(f"pages/player/{account}.json" for account in ACCOUNTS),
        "pages/players.json",
        "pages/ratings.json",
        "pages/series/shift06-finals-auskr-focus.json",
        "pages/source_notes.json",
        "pages/team/auskr.json",
        "pages/team/team-focus.json",
        "pages/teams.json",
        "search/index.json",
    ]
)

# Which contract each exported file follows, by path prefix.
CONTRACT_OF = {
    "facts/hero_match": "facts-hero-match",
    "facts/player_match": "facts-player-match",
    "facts/team_match": "facts-team-match",
    "pages/coverage": "page-coverage",
    "pages/event/": "page-event",
    "pages/h2h/": "page-head-to-head",
    "pages/series/": "page-series",
    "pages/source_notes": "source-notes",
    "pages/heroes": "page-heroes",
    "pages/hero/": "page-hero",
    "pages/home": "page-home",
    "pages/player/": "page-player",
    "pages/players": "page-players",
    "pages/team/": "page-team",
    "pages/teams": "page-teams",
    "pages/glossary": "page-glossary",
    "pages/match/": "page-match",
    "pages/matches": "page-matches",
    "pages/leaderboards": "page-leaderboards",
    "pages/ratings": "page-ratings",
    "search/index": "search-index",
    "index": "exports-index",
}


def _files(out: Path) -> list[str]:
    return sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())


def test_layout_follows_export_paths(out_dir: Path) -> None:
    assert _files(out_dir) == EXPECTED_FILES


def test_every_file_validates(out_dir: Path, contracts: Contracts) -> None:
    for relative in EXPECTED_FILES:
        name = next(c for prefix, c in CONTRACT_OF.items() if relative.startswith(prefix))
        document = json.loads((out_dir / relative).read_text(encoding="utf-8"))
        contracts.validate(name, document, target=relative)
        assert document["generated_at"] == GENERATED_AT


def test_two_exports_are_byte_identical(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    export(toy_db, first, GENERATED_AT, contracts=contracts)
    # A different session time zone must not leak into timestamps.
    toy_db.execute("SET TimeZone = 'Australia/Sydney'")
    export(toy_db, second, GENERATED_AT, contracts=contracts)
    for relative in EXPECTED_FILES:
        assert (first / relative).read_bytes() == (second / relative).read_bytes(), relative


def test_invalid_document_fails_before_anything_is_written(
    tmp_path: Path,
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    glossary_page = pipeline.glossary_page

    def broken_glossary(generated_at: str) -> dict[str, Any]:
        page = glossary_page(generated_at)
        page["entries"][1]["unit"] = "furlongs"
        return page

    monkeypatch.setattr(pipeline, "glossary_page", broken_glossary)
    out = tmp_path / "data"
    with pytest.raises(ContractError) as caught:
        export(toy_db, out, GENERATED_AT, contracts=contracts)
    error = caught.value
    assert (error.contract, error.target, error.pointer) == (
        "page-glossary",
        "pages/glossary.json",
        "/entries/1/unit",
    )
    assert "page-glossary in pages/glossary.json at /entries/1/unit" in str(error)
    assert not out.exists()


def test_stale_pages_are_removed_and_other_files_kept(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    out = tmp_path / "data"
    stale = out / "pages" / "match" / "1.json"
    keep = out / "README.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}")
    keep.write_text("not ours")
    export(toy_db, out, GENERATED_AT, contracts=contracts)
    assert not stale.exists()
    assert keep.read_text() == "not ours"


def test_render_puts_flat_values_on_one_line() -> None:
    document = {"b": [1, 2], "a": {"rows": [{"y": None, "x": "é"}]}, "c": {}}
    assert render(document).decode() == (
        "{\n"
        '  "a": {\n'
        '    "rows": [\n'
        '      {"x": "é", "y": null}\n'
        "    ]\n"
        "  },\n"
        '  "b": [1, 2],\n'
        '  "c": {}\n'
        "}\n"
    )


def test_render_refuses_nan() -> None:
    with pytest.raises(ValueError, match="Out of range float"):
        render({"value": float("nan")})


def test_cli_exports_a_database_file(tmp_path: Path) -> None:
    db = tmp_path / "toy.duckdb"
    con = create_database(db)
    populate_toy(con)
    con.close()
    out = tmp_path / "data"
    code = main(
        [
            "--db",
            str(db),
            "--out",
            str(out),
            "--generated-at",
            "2026-12-16T07:00:00+01:00",
            "--steam-names",
            str(tmp_path / "absent.json"),
            "--hero-art",
            str(tmp_path / "no-art"),
            "--heroes",
            str(tmp_path / "absent.json"),
            "--team-logos",
            str(tmp_path / "no-logos"),
        ]
    )
    assert code == 0
    assert _files(out) == EXPECTED_FILES
    coverage = json.loads((out / "pages/coverage.json").read_text(encoding="utf-8"))
    assert coverage["generated_at"] == GENERATED_AT


def test_cli_timestamp_defaults_to_source_date_epoch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "toy.duckdb"
    con = create_database(db)
    populate_toy(con)
    con.close()
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1797400800")  # 2026-12-16T06:00:00Z
    assert main(["--db", str(db), "--out", str(tmp_path / "data")]) == 0
    glossary = json.loads((tmp_path / "data/pages/glossary.json").read_text(encoding="utf-8"))
    assert glossary["generated_at"] == GENERATED_AT


def test_cli_reports_a_missing_database(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--db", str(tmp_path / "none.duckdb"), "--out", str(tmp_path)]) == 2
    assert "database not found" in capsys.readouterr().err

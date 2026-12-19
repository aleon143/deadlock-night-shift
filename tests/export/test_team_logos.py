"""Team logos in the export: ``team_ref.logo`` only for manifest-listed files, and only those
files copied (docs/schema.md, "Team logos")."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest

from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.team_logos import TeamLogos

from .conftest import GENERATED_AT

AUSKR, FOCUS = "auskr", "team-focus"


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    """Every team reference (an object with ``team_id``, ``name`` and ``logo``)."""
    if isinstance(node, dict):
        if "team_id" in node and "logo" in node:
            yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _team_refs(out: Path) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    for path in sorted(out.rglob("*.json")):
        refs.extend(_walk(json.loads(path.read_text(encoding="utf-8"))))
    return refs


@pytest.fixture
def logo_dir(tmp_path: Path) -> Path:
    """AUSKR is pinned and listed; Team Focus has a stray file the manifest does not list."""
    root = tmp_path / "teams"
    root.mkdir()
    (root / f"{AUSKR}.webp").write_bytes(b"auskr-logo")
    (root / f"{FOCUS}.webp").write_bytes(b"stray")
    (root / "manifest.json").write_text(json.dumps({AUSKR: {"source_url": "https://x.test/a"}}))
    return root


def test_without_pinned_logos_every_logo_is_null(out_dir: Path) -> None:
    refs = _team_refs(out_dir)
    assert len(refs) > 10
    assert {ref["logo"] for ref in refs} == {None}
    assert not (out_dir / "teams").exists()


def test_a_listed_logo_is_referred_to_and_copied(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, logo_dir: Path
) -> None:
    out = tmp_path / "data"
    written = export(toy_db, out, GENERATED_AT, contracts=contracts, team_logos=TeamLogos(logo_dir))
    refs = _team_refs(out)
    assert {ref["team_id"] for ref in refs} == {AUSKR, FOCUS}
    for ref in refs:
        expected = f"data/teams/{AUSKR}/logo.webp" if ref["team_id"] == AUSKR else None
        assert ref["logo"] == expected, ref
    assert (out / f"teams/{AUSKR}/logo.webp").read_bytes() == b"auskr-logo"
    assert not (out / f"teams/{FOCUS}").exists()
    assert out / f"teams/{AUSKR}/logo.webp" in written


def test_a_stale_logo_is_removed_and_a_missing_pin_changes_nothing(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, logo_dir: Path
) -> None:
    out = tmp_path / "data"
    (out / "teams/old-team").mkdir(parents=True)
    (out / "teams/old-team/logo.webp").write_bytes(b"old")
    export(toy_db, out, GENERATED_AT, contracts=contracts, team_logos=TeamLogos(logo_dir))
    assert not (out / "teams/old-team").exists()
    absent = TeamLogos.load(tmp_path / "nowhere")
    assert absent.logo(AUSKR) is None


def test_the_pinned_set_is_the_curated_csv() -> None:
    """Every pinned logo is a registry team, listed in the curated CSV and the manifest."""
    import csv

    root = Path(__file__).resolve().parents[2] / "data"
    rows = list(csv.DictReader((root / "nightshift/team_logos.csv").open(encoding="utf-8")))
    teams = {
        r["team_id"] for r in csv.DictReader((root / "nightshift/teams.csv").open(encoding="utf-8"))
    }
    manifest = json.loads((root / "assets/teams/manifest.json").read_text(encoding="utf-8"))
    ids = [r["team_id"] for r in rows]
    assert len(ids) == len(set(ids)) == 23
    assert set(ids) <= teams
    assert set(manifest) == set(ids)
    assert not {"requiem", "pulsar-esports"} & set(ids)
    for team_id in ids:
        assert (root / f"assets/teams/{team_id}.webp").is_file()

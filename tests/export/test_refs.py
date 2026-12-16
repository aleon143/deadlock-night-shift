"""Display names: curated handle, else pinned Steam name, else account id."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest
from db.conftest import M1

from dlns.build.errors import BuildError
from dlns.build.steam_names import load_steam_names
from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.refs import Refs

from .conftest import GENERATED_AT

CURATED, STEAM, PLAIN = 446919781, 24362522, 907919993


def test_player_name_sources(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.execute("UPDATE player SET handle = 'Jonesy' WHERE account_id = ?", [CURATED])
    # A curated handle wins over a Steam name for the same account.
    steam = {CURATED: "steam-jonesy", STEAM: "Billy Main"}
    out = tmp_path / "data"
    export(toy_db, out, GENERATED_AT, steam_names=steam, contracts=contracts)
    page = json.loads((out / f"pages/match/{M1}.json").read_text(encoding="utf-8"))
    names = {p["player"]["account_id"]: p["player"] for s in page["sides"] for p in s["players"]}
    assert names[CURATED] == {"account_id": CURATED, "name": "Jonesy", "name_source": "curated"}
    assert names[STEAM] == {"account_id": STEAM, "name": "Billy Main", "name_source": "steam"}
    assert names[PLAIN] == {"account_id": PLAIN, "name": str(PLAIN), "name_source": "account_id"}


def test_known_patch_is_a_reference(toy_db: duckdb.DuckDBPyConnection) -> None:
    toy_db.execute(
        "INSERT INTO patch VALUES "
        "('p6913', 'Build 6913', '2026-12-11 20:00:00+00', 6913, NULL, true)"
    )
    refs = Refs(toy_db, {})
    assert refs.patch("p6913") == {"value": {"patch_id": "p6913", "label": "Build 6913"}}
    assert refs.patch(None) == {"value": None, "unavailable_reason": "patch_unknown"}


def test_steam_names_file_uses_the_pinned_format(tmp_path: Path) -> None:
    """The export reads the file the build's refresh tool writes (dlns.build.steam_names)."""
    path = tmp_path / "steam_names.json"
    assert load_steam_names(path) == {}
    pinned = {
        "source": "test",
        "fetched_at": "2026-12-16T00:00:00Z",
        "names": {"24362522": "Billy Main"},
    }
    path.write_text(json.dumps(pinned), encoding="utf-8")
    assert load_steam_names(path) == {24362522: "Billy Main"}
    path.write_text(
        json.dumps({"24362522": "flat maps are not the pinned format"}), encoding="utf-8"
    )
    with pytest.raises(BuildError, match="cannot read pinned Steam names"):
        load_steam_names(path)

"""Hero art in the export: paths only for pinned files, and exactly those files copied.

Convention under test (docs/schema.md, "Hero art"): paths are site-relative, start with the
directory the site serves the export from (``data/``) and have no leading slash.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import HEROES, M1, populate_toy

from dlns.contracts import ContractError, Contracts
from dlns.db import create_database
from dlns.export import export, main
from dlns.export.hero_art import HeroArt

from .conftest import GENERATED_AT, Loader
from .test_files import EXPECTED_FILES, _files

POCKET, WARDEN, SHIV, PARADOX = 50, 25, 19, 10
UNPICKED = 1  # Infernus: pinned art, but no toy match features it


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    """Every hero reference (an object with ``hero_id`` and ``portrait``) in a document."""
    if isinstance(node, dict):
        if "hero_id" in node and "portrait" in node:
            yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _hero_refs(out: Path) -> list[dict[str, Any]]:
    refs = []
    for path in sorted(out.rglob("*.json")):
        refs.extend(_walk(json.loads(path.read_text(encoding="utf-8"))))
    return refs


@pytest.fixture
def art_dir(tmp_path: Path) -> Path:
    """Pinned art: everything for Pocket, a portrait for Warden, a card for Shiv, and a hero
    no match features. Paradox and the rest have nothing."""
    root = tmp_path / "pinned"
    listed: dict[str, dict[str, str]] = {}
    for hero, names in {
        POCKET: ("portrait", "card", "background"),
        WARDEN: ("portrait",),
        SHIV: ("card",),
        UNPICKED: ("portrait", "card", "background"),
    }.items():
        (root / str(hero)).mkdir(parents=True)
        for name in names:
            (root / str(hero) / f"{name}.webp").write_bytes(f"{hero}-{name}".encode())
            listed[f"{hero}/{name}.webp"] = {"source_url": f"https://example.test/{hero}/{name}"}
    (root / "manifest.json").write_text(json.dumps({"files": listed}))
    (root / str(PARADOX)).mkdir()  # an empty directory is not an image
    return root


def _export(
    con: duckdb.DuckDBPyConnection, out: Path, contracts: Contracts, art: HeroArt | None
) -> list[Path]:
    return export(con, out, GENERATED_AT, contracts=contracts, hero_art=art)


def test_without_pinned_art_every_path_is_null(out_dir: Path, load: Loader) -> None:
    refs = _hero_refs(out_dir)
    assert len(refs) > 50
    assert {ref["portrait"] for ref in refs} == {None}
    for hero in HEROES:
        assert load(f"pages/hero/{hero}.json")["art"] == {
            "card": None,
            "background": None,
            "accent": None,
        }
    assert not (out_dir / "heroes").exists()


def test_portrait_is_set_exactly_when_its_pinned_file_exists(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    _export(toy_db, out, contracts, HeroArt(art_dir))
    refs = _hero_refs(out)
    seen = {ref["hero_id"] for ref in refs}
    assert seen == set(HEROES)
    for ref in refs:
        expected = (
            f"data/heroes/{ref['hero_id']}/portrait.webp"
            if ref["hero_id"] in (POCKET, WARDEN)
            else None
        )
        assert ref["portrait"] == expected, ref
    # Every kind of document that names a hero carries the path, not only the hero pages.
    match = json.loads((out / f"pages/match/{M1}.json").read_text(encoding="utf-8"))
    assert "data/heroes/50/portrait.webp" in {ref["portrait"] for ref in _walk(match)}
    heroes = json.loads((out / "pages/heroes.json").read_text(encoding="utf-8"))
    assert {r["hero"]["hero_id"]: r["hero"]["portrait"] for r in heroes["rows"]}[WARDEN] == (
        "data/heroes/25/portrait.webp"
    )


def test_hero_page_art_follows_the_pinned_files_and_accents(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    accents = {POCKET: "#858617", SHIV: None, PARADOX: "#112233"}
    _export(toy_db, out, contracts, HeroArt(art_dir, accents))

    def art(hero: int) -> Any:
        return json.loads((out / f"pages/hero/{hero}.json").read_text(encoding="utf-8"))["art"]

    assert art(POCKET) == {
        "card": "data/heroes/50/card.webp",
        "background": "data/heroes/50/background.webp",
        "accent": "#858617",
    }
    assert art(SHIV) == {"card": "data/heroes/19/card.webp", "background": None, "accent": None}
    # An accent needs no image; a hero missing from the accents has none.
    assert art(PARADOX) == {"card": None, "background": None, "accent": "#112233"}
    assert art(WARDEN) == {"card": None, "background": None, "accent": None}


def test_export_copies_exactly_the_images_it_refers_to(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    written = _export(toy_db, out, contracts, HeroArt(art_dir))
    images = [
        "heroes/19/card.webp",
        "heroes/25/portrait.webp",
        "heroes/50/background.webp",
        "heroes/50/card.webp",
        "heroes/50/portrait.webp",
    ]
    # Not the unpicked hero's art, not the manifest, no empty directory.
    assert _files(out) == sorted([*EXPECTED_FILES, *images])
    assert sorted(p.name for p in (out / "heroes").iterdir()) == ["19", "25", "50"]
    for relative in images:
        hero, name = relative.split("/")[1:]
        assert (out / relative).read_bytes() == f"{hero}-{name.removesuffix('.webp')}".encode()
        assert out / relative in written
    # Every path in a document resolves to a copied file: "data/" is the output directory.
    paths = {ref["portrait"] for ref in _hero_refs(out)} - {None}
    for hero in HEROES:
        page = json.loads((out / f"pages/hero/{hero}.json").read_text(encoding="utf-8"))
        paths |= {page["art"]["card"], page["art"]["background"]} - {None}
    assert sorted(path.removeprefix("data/") for path in paths) == images
    assert all(not path.startswith("/") for path in paths)


def test_index_lists_only_json_documents(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    _export(toy_db, out, contracts, HeroArt(art_dir))
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    contracts.validate("exports-index", index, target="index.json")
    listed = [entry["path"] for entry in index["files"]]
    assert sorted([*listed, "index.json"]) == EXPECTED_FILES
    assert not [path for path in listed if not path.endswith(".json")]


def test_stale_images_are_removed_and_changed_ones_replaced(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    _export(toy_db, out, contracts, HeroArt(art_dir))
    (art_dir / "25" / "portrait.webp").unlink()  # Warden's portrait is unpinned
    (art_dir / "50" / "card.webp").write_bytes(b"new card")
    stray = out / "heroes" / "99" / "portrait.webp"
    stray.parent.mkdir()
    stray.write_bytes(b"left by an older export")
    keep = out / "README.txt"
    keep.write_text("not ours")
    _export(toy_db, out, contracts, HeroArt(art_dir))
    assert not (out / "heroes" / "25").exists()
    assert not stray.parent.exists()
    assert (out / "heroes/50/card.webp").read_bytes() == b"new card"
    assert keep.read_text() == "not ours"
    # Without art at all, the directory goes and the documents fall back to text.
    _export(toy_db, out, contracts, None)
    assert not (out / "heroes").exists()
    assert {ref["portrait"] for ref in _hero_refs(out)} == {None}


def test_two_exports_with_art_are_byte_identical(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    _export(toy_db, first, contracts, HeroArt(art_dir, {POCKET: "#858617"}))
    _export(toy_db, second, contracts, HeroArt(art_dir, {POCKET: "#858617"}))
    assert _files(first) == _files(second)
    for relative in _files(first):
        assert (first / relative).read_bytes() == (second / relative).read_bytes(), relative


def test_an_invalid_accent_fails_before_anything_is_written(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    out = tmp_path / "data"
    with pytest.raises(ContractError) as caught:
        _export(toy_db, out, contracts, HeroArt(art_dir, {POCKET: "red"}))
    assert (caught.value.contract, caught.value.pointer) == ("page-hero", "/art/accent")
    assert not out.exists()


def test_load_takes_accents_from_the_pin_and_tolerates_missing_inputs(
    tmp_path: Path, art_dir: Path
) -> None:
    hero = {
        "id": POCKET,
        "name": "Pocket",
        "class_name": "hero_synth",
        "image_small_source_url": None,
        "image_card_source_url": None,
        "image_background_source_url": None,
        "accent_hex": "#858617",
    }
    pin = tmp_path / "heroes.json"
    pin.write_text(json.dumps({"source": "s", "fetched_at": "t", "heroes": [hero]}))
    art = HeroArt.load(art_dir, pin)
    assert art.banner(POCKET) == {
        "card": "data/heroes/50/card.webp",
        "background": "data/heroes/50/background.webp",
        "accent": "#858617",
    }
    assert art.portrait(PARADOX) is None
    assert list(art.files()) == ["heroes/50/background.webp", "heroes/50/card.webp"]
    absent = HeroArt.load(tmp_path / "no-art", tmp_path / "no-heroes.json")
    assert absent.portrait(POCKET) is None
    assert absent.banner(POCKET) == {"card": None, "background": None, "accent": None}
    assert absent.files() == {}


def test_cli_copies_pinned_art_given_on_the_command_line(tmp_path: Path, art_dir: Path) -> None:
    db = tmp_path / "toy.duckdb"
    con = create_database(db)
    populate_toy(con)
    con.close()
    out = tmp_path / "data"
    args = ["--db", str(db), "--out", str(out), "--steam-names", str(tmp_path / "absent.json")]
    assert main([*args, "--hero-art", str(art_dir), "--heroes", str(tmp_path / "none.json")]) == 0
    assert (out / "heroes/50/portrait.webp").read_bytes() == b"50-portrait"
    page = json.loads((out / "pages/hero/50.json").read_text(encoding="utf-8"))
    assert page["hero"]["portrait"] == "data/heroes/50/portrait.webp"
    assert page["art"]["accent"] is None


def test_cli_defaults_use_the_committed_art(tmp_path: Path) -> None:
    """Run from the repository root (as CI does), the export picks up ``data/assets/heroes``."""
    db = tmp_path / "toy.duckdb"
    con = create_database(db)
    populate_toy(con)
    con.close()
    out = tmp_path / "data"
    if not Path("data/assets/heroes").is_dir():
        pytest.skip("not run from the repository root")
    assert main(["--db", str(db), "--out", str(out)]) == 0
    page = json.loads((out / "pages/hero/50.json").read_text(encoding="utf-8"))
    assert page["art"] == {
        "card": "data/heroes/50/card.webp",
        "background": "data/heroes/50/background.webp",
        "accent": "#858617",
    }
    pinned = Path("data/assets/heroes/50/card.webp").read_bytes()
    assert (out / "heroes/50/card.webp").read_bytes() == pinned


def test_a_reused_hero_art_copies_only_what_each_export_refers_to(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts, art_dir: Path
) -> None:
    """Codex hero-art r1, finding 1: references must not carry over to the next export."""
    art = HeroArt(art_dir)
    first, second, third = tmp_path / "toy", tmp_path / "empty", tmp_path / "after-unpin"
    written = _export(toy_db, first, contracts, art)
    assert len([p for p in written if p.suffix == ".webp"]) == 5

    # A database without matches refers to no hero, so nothing may be copied for it.
    empty = create_database()
    try:
        written = _export(empty, second, contracts, art)
    finally:
        empty.close()
    assert not [p for p in written if p.suffix == ".webp"]
    assert not (second / "heroes").exists()
    assert not [path for path in _files(second) if path.endswith(".webp")]

    # An image unpinned between two exports is neither copied nor missed by the later one.
    (art_dir / "25" / "portrait.webp").unlink()
    _export(toy_db, third, contracts, art)
    assert sorted(p.name for p in (third / "heroes").iterdir()) == ["19", "50"]
    # The instance handed in is left as it was: the export tracks on its own copy.
    assert art.files() == {}


def test_an_image_the_manifest_does_not_list_is_not_published(
    toy_db: duckdb.DuckDBPyConnection, art_dir: Path, tmp_path: Path, contracts: Contracts
) -> None:
    """Codex hero-art r3: a file an interrupted refresh left behind is not pinned art."""
    (art_dir / str(PARADOX) / "portrait.webp").write_bytes(b"stray")
    out = tmp_path / "out"
    _export(toy_db, out, contracts, HeroArt(art_dir))
    assert not (out / "heroes" / str(PARADOX)).exists()
    assert f"heroes/{PARADOX}/portrait.webp" not in json.dumps(_hero_refs(out))

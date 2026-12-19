"""Pinned inputs: patch derivation from build history, heroes, Steam names, committed files."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from dlns.build import BuildError, build_database, load_steam_names
from dlns.build.heroes import (
    HERO_IMAGE_SOURCES,
    PinnedHeroes,
    load_pinned_heroes,
    pin_heroes,
    pinned_image_sources,
)
from dlns.build.patch_history import derive_patches, merge_patches, parse_builds
from dlns.build.pipeline import COUNTED_STATUSES
from dlns.build.steam_names import pin_steam_names
from dlns.registry import errors_only, load_registry, validate_registry

from .conftest import PINNED_HEROES, ROOT

SEED_REGISTRY = ROOT / "data" / "nightshift"


def build(build_id: int, local: str) -> dict[str, object]:
    """A ``steam-info/all`` entry; ``local`` is the zone-less ``version_datetime``."""
    return {"client_version": build_id, "version_datetime": local}


def note(title: str, pub_date: str, link: str = "https://example.org/notes") -> dict[str, str]:
    return {"title": title, "pub_date": pub_date, "link": link}


# Real excerpts of the three feeds (fetched 2026-12-16).
BUILDS = [
    build(6359, "2026-03-06T13:30:44"),
    build(6362, "2026-03-06T14:33:51"),
    build(6468, "2026-04-30T16:40:09"),
    build(6471, "2026-04-30T17:53:15"),
    build(6849, "2026-11-04T13:30:53"),
    build(6851, "2026-11-04T19:33:34"),
    build(6853, "2026-11-05T11:38:04"),
    build(6905, "2026-12-10T12:16:28"),
    build(6909, "2026-12-10T16:54:00"),
    build(6913, "2026-12-11T20:14:24"),
]
NOTES = [
    # Forum thread edited five days later: only the day in its title is usable.
    note("03-06-2026 Update", "2026-03-11T04:39:40Z"),
    # Steam news posted the same (Pacific) evening, after the second build of the day.
    note(" Minor Update - 11-04-2026", "2026-11-05T05:02:30Z"),
    note("Ranked - Beta Season 2", "2026-11-05T19:58:14Z"),
    note("Holiday Greetings from NYC", "2026-12-10T20:23:21Z"),
]
BIG_DAYS = ["2026-04-30T23:45:43Z", "2026-03-06T21:37:00Z", "2024-09-26T21:17:58Z"]


def test_build_times_are_pacific_wall_clock() -> None:
    builds = {b.build_id: b.built_utc for b in parse_builds(BUILDS)}
    # Winter (PST, UTC-8) and summer (PDT, UTC-7); each lands minutes before the big-day stamp.
    assert builds[6359] == datetime(2026, 3, 6, 21, 30, 44, tzinfo=UTC)
    assert builds[6468] == datetime(2026, 4, 30, 23, 40, 9, tzinfo=UTC)
    # Build 6913 went live after match 152324662 (2026-12-11 10:31:37Z), which ran on 6909.
    assert builds[6909] == datetime(2026, 12, 11, 0, 54, 0, tzinfo=UTC)
    assert builds[6913] == datetime(2026, 12, 12, 4, 14, 24, tzinfo=UTC)


def test_derive_patches_from_feeds() -> None:
    patches = derive_patches(BUILDS, NOTES, BIG_DAYS)
    assert [(p.patch_id, p.label, p.build_id, p.is_gameplay) for p in patches] == [
        ("2026-03-06-6359", "03-06-2026 Update", 6359, True),
        ("2026-04-30-6468", "Major update 04-30-2026 (notes not in the feed)", 6468, True),
        ("2026-11-04-6851", "Minor Update - 11-04-2026", 6851, True),
        ("2026-11-05-6853", "Ranked - Beta Season 2", 6853, False),
        ("2026-12-10-6905", "Holiday Greetings from NYC", 6905, False),
    ]
    by_id = {p.patch_id: p for p in patches}
    assert by_id["2026-11-04-6851"].effective_utc == datetime(2026, 11, 5, 3, 33, 34, tzinfo=UTC)
    assert by_id["2026-04-30-6468"].notes_url is None
    assert str(by_id["2026-03-06-6359"].notes_url) == "https://example.org/notes"


def test_derive_skips_notes_without_a_build_and_big_days_before_the_notes() -> None:
    notes = [*NOTES, note("01-01-2020 Update", "2020-01-01T20:00:00Z")]
    ids = {p.patch_id for p in derive_patches(BUILDS, notes, BIG_DAYS)}
    assert not any(patch_id.startswith(("2020", "2024")) for patch_id in ids)
    assert derive_patches(BUILDS, [], BIG_DAYS) == []


def test_merge_keeps_reviewed_rows() -> None:
    derived = derive_patches(BUILDS, NOTES, BIG_DAYS)
    reviewed = derived[3].model_copy(update={"is_gameplay": True, "label": "Reviewed"})
    merged = merge_patches([reviewed], derived)
    assert len(merged) == len(derived)
    assert merged[3] == reviewed
    assert [p.effective_utc for p in merged] == sorted(p.effective_utc for p in merged)


def test_no_committed_series_has_a_game_past_its_format() -> None:
    # Regression (events-regions r1): the week 61 EU final became a bo3 (dlns-stats
    # brackets.json) while a spurious game 4 placeholder from the week page kept it unresolved.
    registry = load_registry(SEED_REGISTRY)
    over = [i for i in validate_registry(registry) if i.code == "game-number-over-format"]
    assert over == []
    final = next(
        r.value
        for r in registry.series
        if r.value.series_id == "ns-week-61-buff-enjoyers-leviathan"
    )
    assert final.status == "completed"
    numbers = sorted(
        r.value.game_number for r in registry.games if r.value.series_id == final.series_id
    )
    assert numbers == [1, 2, 3]


def test_committed_patches_are_valid_ordered_and_cover_the_league() -> None:
    registry = load_registry(SEED_REGISTRY)
    assert errors_only(validate_registry(registry)) == []
    patches = [row.value for row in registry.patches]
    assert [p.effective_utc for p in patches] == sorted(p.effective_utc for p in patches)
    assert all(p.build_id is not None for p in patches)
    assert all(p.is_gameplay or p.notes_url is not None for p in patches)
    # Night Shift week 1 was played on 2025-08-14; the first gameplay patch predates it.
    assert min(p.effective_utc for p in patches if p.is_gameplay) < datetime(
        2025, 8, 14, tzinfo=UTC
    )


def test_pin_heroes_keeps_ids_names_and_the_portrait_source() -> None:
    payload = [
        {"id": 25, "name": "Warden", "class_name": "hero_warden", "images": {}, "disabled": True},
        {
            "id": 1,
            "name": "Infernus",
            "class_name": "hero_inferno",
            "images": {"icon_image_small_webp": "https://assets.example/inferno_sm.webp"},
            "description": "dropped",
        },
    ]
    pinned = pin_heroes(payload, "2026-12-16T00:00:00Z")
    assert [(h.id, h.name, h.class_name, h.image_small_source_url) for h in pinned.heroes] == [
        (1, "Infernus", "hero_inferno", "https://assets.example/inferno_sm.webp"),
        (25, "Warden", "hero_warden", None),
    ]


def test_pin_heroes_keeps_card_background_and_accent_when_present() -> None:
    payload = [
        {
            "id": 1,
            "name": "Infernus",
            "class_name": "hero_inferno",
            "images": {
                "icon_image_small_webp": "https://assets.example/inferno_sm.webp",
                "icon_hero_card_webp": "https://assets.example/inferno_card.webp",
                "background_image_webp": "https://assets.example/infernus_bg.webp",
                "icon_hero_card": "https://assets.example/inferno_card.png",
            },
            "colors": {"ui": [255, 70, 45], "style_hex": "#c93c26"},
        },
        # No card, no background, no colour: an unreleased hero.
        {
            "id": 38,
            "name": "Gunslinger",
            "class_name": "hero_gunslinger",
            "images": {"icon_image_small_webp": "https://assets.example/gun_sm.webp"},
            "colors": {"style_hex": None},
        },
        # No images or colours at all, and values that are not what they should be.
        {"id": 39, "name": "A", "class_name": "hero_a"},
        {
            "id": 40,
            "name": "B",
            "class_name": "hero_b",
            "images": {"icon_hero_card_webp": "", "background_image_webp": None},
            "colors": {"style_hex": "red; background: url(x)"},
        },
    ]
    pinned = {h.id: h for h in pin_heroes(payload, "2026-12-18T00:00:00Z").heroes}
    assert pinned[1].model_dump() == {
        "id": 1,
        "name": "Infernus",
        "class_name": "hero_inferno",
        "image_small_source_url": "https://assets.example/inferno_sm.webp",
        "image_card_source_url": "https://assets.example/inferno_card.webp",
        "image_background_source_url": "https://assets.example/infernus_bg.webp",
        "accent_hex": "#C93C26",
    }
    assert pinned[38].image_small_source_url == "https://assets.example/gun_sm.webp"
    for hero_id in (38, 39, 40):
        hero = pinned[hero_id]
        assert (hero.image_card_source_url, hero.image_background_source_url) == (None, None)
        assert hero.accent_hex is None
    assert pinned[39].image_small_source_url is None


def test_pinned_accent_must_be_a_hex_colour(tmp_path: Path) -> None:
    hero = {
        "id": 1,
        "name": "A",
        "class_name": "hero_a",
        "image_small_source_url": None,
        "accent_hex": "red",
    }
    bad = tmp_path / "heroes.json"
    bad.write_text(json.dumps({"source": "s", "fetched_at": "t", "heroes": [hero]}))
    with pytest.raises(BuildError, match="accent_hex"):
        load_pinned_heroes(bad)


def test_committed_heroes_pin_art_sources_and_accents() -> None:
    raw = json.loads(PINNED_HEROES.read_text(encoding="utf-8"))
    pinned = PinnedHeroes.model_validate_json(PINNED_HEROES.read_bytes())
    assert pinned.model_dump(mode="json") == raw  # every field is written, none defaulted
    heroes = {hero.id: hero for hero in load_pinned_heroes(PINNED_HEROES)}
    infernus = heroes[1]
    assert infernus.image_card_source_url is not None
    assert infernus.image_card_source_url.endswith("_card.webp")
    assert infernus.image_background_source_url is not None
    assert infernus.accent_hex == "#C93C26"
    for hero in heroes.values():
        for field in HERO_IMAGE_SOURCES.values():
            url = getattr(hero, field)
            assert url is None or url.startswith("https://assets-bucket.deadlock-api.com/")


def test_committed_hero_images_match_their_manifest() -> None:
    """Every pinned image is the file the manifest describes, and every pinned address has one."""
    art_dir = PINNED_HEROES.parent / "heroes"
    files = json.loads((art_dir / "manifest.json").read_text(encoding="utf-8"))["files"]
    on_disk = {p.relative_to(art_dir).as_posix() for p in art_dir.rglob("*.webp")}
    assert on_disk == set(files)
    expected = pinned_image_sources(load_pinned_heroes(PINNED_HEROES))
    assert {key: entry["source_url"] for key, entry in files.items()} == expected
    for key, entry in files.items():
        data = (art_dir / key).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], key
        assert len(data) == entry["bytes"], key
        if key.endswith("background.webp"):
            assert max(entry["width"], entry["height"]) <= 1280, key
            assert entry["bytes"] <= 150_000, key


def test_committed_heroes_cover_the_fixture_matches() -> None:
    heroes = {hero.id: hero.name for hero in load_pinned_heroes(PINNED_HEROES)}
    assert heroes[25] == "Warden"
    assert heroes[67] == "Paige"
    assert len(heroes) >= 44


def test_bad_hero_files_stop_the_build(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="cannot read pinned heroes"):
        load_pinned_heroes(tmp_path / "absent.json")
    hero = {"id": 1, "name": "A", "class_name": "hero_a", "image_small_source_url": None}
    twice = tmp_path / "twice.json"
    twice.write_text(json.dumps({"source": "s", "fetched_at": "t", "heroes": [hero, hero]}))
    with pytest.raises(BuildError, match="list a hero id twice"):
        load_pinned_heroes(twice)


def test_steam_names_keep_only_the_persona_name(tmp_path: Path) -> None:
    profiles = [
        {"account_id": 24362522, "personaname": " Example ", "realname": "X", "countrycode": "KR"},
        {"account_id": 446919781, "personaname": "other name", "avatar": "https://a/b.jpg"},
        {"account_id": 5, "personaname": "  "},
        {"account_id": 6, "personaname": None},
    ]
    pinned = pin_steam_names(profiles, "2026-12-16T00:00:00Z")
    assert pinned.names == {"24362522": "Example", "446919781": "other name"}
    path = tmp_path / "steam_names.json"
    path.write_text(pinned.model_dump_json(), encoding="utf-8")
    assert load_steam_names(path) == {24362522: "Example", 446919781: "other name"}
    assert "realname" not in path.read_text(encoding="utf-8")


def test_steam_names_are_optional_but_must_parse(tmp_path: Path) -> None:
    assert load_steam_names(tmp_path / "absent.json") == {}
    broken = tmp_path / "steam_names.json"
    broken.write_text("{}", encoding="utf-8")
    with pytest.raises(BuildError, match="cannot read pinned Steam names"):
        load_steam_names(broken)


def test_committed_inputs_build(tmp_path: Path) -> None:
    # Keeps the committed registry, patches and heroes loadable by the real build in CI. The
    # archive is not in git, so this only runs while no committed game needs a payload.
    counted = [r for r in load_registry(SEED_REGISTRY).games if r.value.status in COUNTED_STATUSES]
    if counted:
        pytest.skip("the seed registry has counted games; building it needs the raw archive")
    report = build_database(
        tmp_path / "dlns.duckdb",
        registry_dir=SEED_REGISTRY,
        archive_dir=tmp_path / "no-archive",
        heroes_path=PINNED_HEROES,
    )
    assert report.matches == 0

"""Label normalization: stages, regions, game numbers, slugs."""

import pytest

from dlns.discover.normalize import (
    clean_url,
    parse_best_of,
    parse_game_number,
    parse_region,
    parse_stage,
    slugify,
)
from dlns.registry.enums import Region, SeriesFormat, Stage


@pytest.mark.parametrize(
    ("label", "stage"),
    [
        ("Finals", Stage.FINALS),
        ("FINALS", Stage.FINALS),
        ("EU - FINALS", Stage.FINALS),
        ("Finals Match", Stage.FINALS),
        ("Challenger", Stage.CHALLENGER),
        ("CHALLENGER MATCH", Stage.CHALLENGER),
        ("challenger match", Stage.CHALLENGER),
        ("NA QUALIFIERS", Stage.QUALIFIER),
        ("EU QUALIFIER", Stage.QUALIFIER),
        ("Qualifiers", Stage.QUALIFIER),
        ("On Stream", Stage.ON_STREAM),
        ("Group Stage", Stage.GROUP_STAGE),
        ("Playoffs", Stage.PLAYOFFS),
    ],
)
def test_stage_labels_from_the_feed_map_to_the_enum(label: str, stage: Stage) -> None:
    assert parse_stage(label) is stage


@pytest.mark.parametrize("label", [None, "", "Showmatch", "Week 3"])
def test_unrecognised_stage_stays_unknown(label: str | None) -> None:
    assert parse_stage(label) is None


def test_region_is_upper_cased_and_unknown_codes_are_dropped() -> None:
    assert parse_region("eu") is Region.EU
    assert parse_region(" NA ") is Region.NA
    assert parse_region("apac") is Region.APAC
    assert parse_region("Europe") is None
    assert parse_region(None) is None


@pytest.mark.parametrize(
    ("label", "number"),
    [("Game 1", 1), ("GAME 2", 2), ("game3", 3), (4, 4), ("Qualifier R1 · match-3", None),
     ("—", None), ("Game 0", None), (0, None), (None, None), (True, None)],
)  # fmt: skip
def test_game_number(label: object, number: int | None) -> None:
    assert parse_game_number(label) == number


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Hydra Nation", "hydra-nation"),
        ("POPPERS' PUPILS", "poppers-pupils"),
        ("Maht's Fan Club", "mahts-fan-club"),
        ("Virtus.pro", "virtus-pro"),
        ("Aimerz+", "aimerz"),
        ("  FPS   Lounge ", "fps-lounge"),
        ("+++", ""),
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_best_of_is_only_read_from_an_explicit_supported_number() -> None:
    assert parse_best_of(1) is SeriesFormat.BO1
    assert parse_best_of(3) is SeriesFormat.BO3
    assert parse_best_of(5) is SeriesFormat.BO5
    assert parse_best_of(7) is SeriesFormat.UNKNOWN
    assert parse_best_of("3") is SeriesFormat.UNKNOWN
    assert parse_best_of(None) is SeriesFormat.UNKNOWN


def test_clean_url_rejects_blanks_and_non_links() -> None:
    assert clean_url(" https://youtu.be/abc ") == "https://youtu.be/abc"
    assert clean_url("") is None
    assert clean_url("youtu.be/abc") is None
    assert clean_url("https://youtu.be/a b") is None
    assert clean_url(None) is None


def test_week_events_are_named_as_night_shifts() -> None:
    """Owner 2026-12-18: each week is one Night Shift, "Night Shift #NN" (ids unchanged)."""
    from dlns.discover.candidate import week_event

    assert week_event(3).event_id == "ns-week-03"
    assert week_event(3).name == "Night Shift #03"
    assert week_event(68).name == "Night Shift #68"


def test_every_registered_week_uses_the_night_shift_name() -> None:
    """P4-9: weeks added on another branch kept "Night Shift Week N"; the registry must not."""
    import csv
    from pathlib import Path

    from dlns.discover.candidate import week_event

    path = Path(__file__).resolve().parents[2] / "data" / "nightshift" / "events.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        weeks = [row for row in csv.DictReader(handle) if row["kind"] == "week"]
    assert weeks
    for row in weeks:
        number = int(row["event_id"].removeprefix("ns-week-"))
        assert row["name"] == week_event(number).name, row["event_id"]

"""Every example validates against its contract; deliberately broken documents do not."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from dlns.contracts import CONTRACTS_DIR, SCHEMA_SUFFIX, Contracts
from dlns.export.common import SCHEMA_VERSION

SCHEMA_PATHS = sorted(CONTRACTS_DIR.glob(f"*{SCHEMA_SUFFIX}"))
DOCUMENT_NAMES = Contracts().document_names


@pytest.mark.parametrize("path", SCHEMA_PATHS, ids=lambda p: p.name)
def test_schema_is_valid_draft_2020_12(path: Path) -> None:
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"].endswith("/" + path.name)


def test_every_contract_has_one_example_and_back() -> None:
    examples = {p.name.removesuffix(".json") for p in (CONTRACTS_DIR / "examples").glob("*.json")}
    assert examples == set(DOCUMENT_NAMES)


@pytest.mark.parametrize("name", DOCUMENT_NAMES)
def test_example_validates(contracts: Contracts, name: str) -> None:
    contracts.validator(name).validate(contracts.example(name))


@pytest.mark.parametrize("name", DOCUMENT_NAMES)
def test_every_document_requires_schema_version(contracts: Contracts, name: str) -> None:
    assert "schema_version" in contracts.validator(name).schema.get("required", []) or (
        name.startswith("page-")  # pages inherit it from defs payload_base
    )
    doc = contracts.example(name)
    del doc["schema_version"]
    assert not contracts.validator(name).is_valid(doc)


def test_contract_set_version_is_current() -> None:
    """docs/schema.md "Versions": SLMN.GG bans added required ban fields, a minor bump."""
    assert SCHEMA_VERSION == "1.10.0"


@pytest.mark.parametrize("name", DOCUMENT_NAMES)
def test_example_carries_the_current_version(contracts: Contracts, name: str) -> None:
    assert contracts.example(name)["schema_version"] == SCHEMA_VERSION


def test_page_payload_base_requires_schema_version(contracts: Contracts) -> None:
    base = contracts.schemas["defs"]["$defs"]["payload_base"]
    assert "schema_version" in base["required"]


def test_examples_use_the_regression_match(contracts: Contracts) -> None:
    """Match 152324662: sapphire won in 2591 s, amber took the first guardian at 442 s."""
    page = contracts.example("page-match")
    assert page["header"]["match_id"] == 152324662
    assert page["header"]["duration_s"] == 2591
    assert page["header"]["winning_side"] == "sapphire"
    assert page["first_guardian"]["value"] == {
        "side": "amber",
        "t_s": 442,
        "lane": {"value": "left"},
    }
    teams = {s["side"]: s["team"]["name"] for s in page["sides"]}
    assert teams == {"amber": "AUSKR", "sapphire": "Team Focus"}


def test_example_sums_agree_across_files(contracts: Contracts) -> None:
    """Team facts equal the sum of player facts; the match page agrees with both."""
    players = contracts.example("facts-player-match")["rows"]
    teams = {r["side"]: r for r in contracts.example("facts-team-match")["rows"]}
    page = {s["side"]: s for s in contracts.example("page-match")["sides"]}
    for side in ("amber", "sapphire"):
        rows = [r for r in players if r["side"] == side]
        for column in ("kills", "deaths", "assists", "net_worth", "damage", "healing"):
            assert sum(r[column] for r in rows) == teams[side][column]
        assert page[side]["totals"]["objective_damage"] == teams[side]["objective_damage"]
    assert teams["amber"]["objective_damage"] == 39995  # plan section 4


def test_example_draft_and_bans_match_the_registry(contracts: Contracts) -> None:
    """The examples show the real draft of match 152324662, not an invented one."""
    from dlns.registry import load_registry

    root = Path(__file__).resolve().parents[2]
    rows = [
        r.value
        for r in load_registry(root / "data" / "nightshift").drafts
        if r.value.match_id == 152324662
    ]
    real = sorted((r.order, r.side.value, r.kind.value, r.hero_id) for r in rows if r.order)
    page = contracts.example("page-match")
    assert page["header"]["match_id"] == 152324662
    shown = [
        (e["order"], e["side"], e["kind"], e["hero"]["hero_id"]) for e in page["draft"]["entries"]
    ]
    assert shown == real
    real_bans = {(r[3], r[1]) for r in real if r[2] == "ban"}
    facts = contracts.example("facts-hero-match")["ban_rows"]
    assert {(b["hero_id"], b["side"]) for b in facts} == real_bans
    team = contracts.example("page-team")["bans"]
    assert {(b["hero"]["hero_id"], "sapphire") for b in team["made"]} == {
        b for b in real_bans if b[1] == "sapphire"
    }
    assert {(b["hero"]["hero_id"], "amber") for b in team["against"]} == {
        b for b in real_bans if b[1] == "amber"
    }
    listed = {r["hero"]["hero_id"] for r in contracts.example("page-heroes")["rows"] if r["bans"]}
    assert listed == {h for h, _ in real_bans}


Mutation = Callable[[dict[str, Any]], None]


def _set_unavailable_damage_to_zero(doc: dict[str, Any]) -> None:
    doc["sides"][0]["players"][0]["damage"] = {"value": 0, "unavailable_reason": "not_recorded"}


def _drop_reason(doc: dict[str, Any]) -> None:
    doc["sides"][0]["players"][0]["lane"] = {"value": None}


def _bad_side(doc: dict[str, Any]) -> None:
    doc["header"]["winning_side"] = "red"


def _bad_lane(doc: dict[str, Any]) -> None:
    doc["objectives"][0]["lane"] = {"value": "top"}


def _bad_objective_kind(doc: dict[str, Any]) -> None:
    doc["objectives"][0]["kind"] = "tower"


def _unknown_field(doc: dict[str, Any]) -> None:
    doc["header"]["mvp"] = 1810436837


def _three_sides(doc: dict[str, Any]) -> None:
    doc["sides"].append(doc["sides"][0])


def _major_version_bump(doc: dict[str, Any]) -> None:
    doc["schema_version"] = "2.0.0"


def _wrong_page(doc: dict[str, Any]) -> None:
    doc["page"] = "player"


MATCH_MUTATIONS: dict[str, Mutation] = {
    "zero instead of null for unavailable": _set_unavailable_damage_to_zero,
    "null without unavailable_reason": _drop_reason,
    "bad side": _bad_side,
    "bad lane": _bad_lane,
    "bad objective kind": _bad_objective_kind,
    "unknown field": _unknown_field,
    "three sides": _three_sides,
    "major version bump": _major_version_bump,
    "wrong page discriminator": _wrong_page,
}


@pytest.mark.parametrize("mutate", MATCH_MUTATIONS.values(), ids=MATCH_MUTATIONS.keys())
def test_broken_match_page_fails(contracts: Contracts, mutate: Mutation) -> None:
    doc = contracts.example("page-match")
    mutate(doc)
    assert not contracts.validator("page-match").is_valid(doc)


def test_rate_with_zero_denominator_must_be_null(contracts: Contracts) -> None:
    doc = contracts.example("page-team")
    assert doc["side_split"]["amber"]["value"] is None  # never played amber
    doc["side_split"]["amber"] = {
        "value": None,
        "numerator": 0,
        "denominator": 0,
        "interval": {"low": 0, "high": 0, "level": 0.95},
        "low_sample": True,
        "unavailable_reason": "no_games",
    }
    assert not contracts.validator("page-team").is_valid(doc)


def test_facts_rows_reject_ratios(contracts: Contracts) -> None:
    """Facts are additive only: a precomputed ratio column is not allowed."""
    doc = contracts.example("facts-player-match")
    doc["rows"][0]["kda"] = 17.0
    assert not contracts.validator("facts-player-match").is_valid(doc)


def test_team_facts_reject_eligible_no_sides(contracts: Contracts) -> None:
    doc = contracts.example("facts-team-match")
    doc["rows"][0]["status"] = "eligible_no_sides"
    assert not contracts.validator("facts-team-match").is_valid(doc)


def test_player_facts_reject_rejected_status(contracts: Contracts) -> None:
    doc = contracts.example("facts-player-match")
    doc["rows"][0]["status"] = "rejected"
    assert not contracts.validator("facts-player-match").is_valid(doc)


def test_glossary_marks_ban_rate_available(contracts: Contracts) -> None:
    entries = {e["metric_id"]: e for e in contracts.example("page-glossary")["entries"]}
    assert entries["ban_rate"]["available"] is True
    assert entries["ban_rate"]["unavailable_reason"] is None
    assert entries["ban_rate"]["formula"] == "bans / drafted matches"


def test_timestamps_are_checked_without_optional_format_packages(contracts: Contracts) -> None:
    doc = contracts.example("page-match")
    doc["header"]["start_time"] = "2026-12-11 10:31"
    assert not contracts.validator("page-match").is_valid(doc)


ART_OK = [
    {"card": None, "background": None, "accent": None},
    {"card": "data/heroes/50/card.webp", "background": None, "accent": "#858617"},
    {"card": None, "background": "data/heroes/7/background.webp", "accent": "#abcdef"},
]
ART_BAD = [
    None,
    {},
    {"card": None, "background": None},  # accent is required
    {"card": None, "background": None, "accent": None, "logo": None},
    {"card": "/data/heroes/50/card.webp", "background": None, "accent": None},  # leading slash
    {"card": "https://assets.example/card.webp", "background": None, "accent": None},
    {"card": "data/heroes/50/background.webp", "background": None, "accent": None},
    {"card": None, "background": "data/heroes/../x/background.webp", "accent": None},
    {"card": None, "background": None, "accent": "858617"},
    {"card": None, "background": None, "accent": "#85861"},
    {"card": None, "background": None, "accent": "red"},
]


@pytest.mark.parametrize("art", ART_OK)
def test_page_hero_accepts_art(contracts: Contracts, art: Any) -> None:
    doc = contracts.example("page-hero")
    doc["art"] = art
    contracts.validator("page-hero").validate(doc)


@pytest.mark.parametrize("art", ART_BAD)
def test_page_hero_rejects_bad_art(contracts: Contracts, art: Any) -> None:
    doc = contracts.example("page-hero")
    doc["art"] = art
    assert not contracts.validator("page-hero").is_valid(doc)


def test_page_hero_requires_art(contracts: Contracts) -> None:
    doc = contracts.example("page-hero")
    assert doc["art"]["card"] == "data/heroes/50/card.webp"
    del doc["art"]
    assert not contracts.validator("page-hero").is_valid(doc)

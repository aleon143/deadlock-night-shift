"""Shared fixtures: trimmed real match payloads from ``tests/fixtures/matches``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from dlns.api import MatchMetadata, load_match

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "matches"
FIXTURE_IDS = (152324662, 152343093, 38787362)


@pytest.fixture(scope="session")
def fixture_dir() -> Path:
    """Directory holding the trimmed match payloads."""
    return FIXTURE_DIR


@pytest.fixture(scope="session")
def matches() -> dict[int, MatchMetadata]:
    """All fixture matches, parsed, keyed by match id."""
    return {match_id: load_match(FIXTURE_DIR / f"{match_id}.json") for match_id in FIXTURE_IDS}


@pytest.fixture
def raw_152324662() -> dict[str, Any]:
    """A fresh, mutable decoded copy of the Shift #06 APAC map 1 payload."""
    data: dict[str, Any] = json.loads((FIXTURE_DIR / "152324662.json").read_bytes())
    return data

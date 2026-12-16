"""Shared fixtures: trimmed real match payloads from ``tests/fixtures/matches``."""

from __future__ import annotations

from pathlib import Path

import pytest

from dlns.api import MatchMetadata, load_match

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "matches"
FIXTURE_IDS = (152324662, 152343093, 38787362)


@pytest.fixture(scope="session")
def matches() -> dict[int, MatchMetadata]:
    """All fixture matches, parsed, keyed by match id."""
    return {match_id: load_match(FIXTURE_DIR / f"{match_id}.json") for match_id in FIXTURE_IDS}

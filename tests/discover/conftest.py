"""Fixtures for the discovery tests: the saved feed excerpt, parsed or as files."""

import json
import shutil
from pathlib import Path

import pytest
from discover_helpers import FIXTURES

from dlns.discover.candidate import Candidate
from dlns.discover.dlns_repo import BRACKETS_FILE, MATCHES_FILE, Feed, candidates_from_feed


@pytest.fixture(scope="session")
def feed() -> Feed:
    """The upstream excerpt: both record shapes, placeholders, and their bracket notes."""
    return Feed(
        matches=json.loads((FIXTURES / "matches_excerpt.json").read_text(encoding="utf-8")),
        brackets=json.loads((FIXTURES / "brackets_excerpt.json").read_text(encoding="utf-8")),
    )


@pytest.fixture
def feed_candidates(feed: Feed) -> list[Candidate]:
    """Candidates of the whole excerpt, in feed order."""
    return candidates_from_feed(feed)


@pytest.fixture
def feed_dir(tmp_path: Path) -> Path:
    """The excerpt laid out the way ``--feed-dir`` expects it."""
    target = tmp_path / "feed"
    target.mkdir()
    shutil.copy(FIXTURES / "matches_excerpt.json", target / MATCHES_FILE)
    shutil.copy(FIXTURES / "brackets_excerpt.json", target / BRACKETS_FILE)
    return target

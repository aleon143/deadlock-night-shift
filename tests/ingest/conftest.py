"""Fixtures for the ingest tests: a throwaway registry, archive and fake deadlock-api."""

import shutil
from pathlib import Path

import pytest
from ingest_helpers import INGEST_REGISTRY, FakeApi

from dlns.ingest.archive import Archive


@pytest.fixture
def registry_dir(tmp_path: Path) -> Path:
    """A writable copy of the ingest fixture registry."""
    target = tmp_path / "registry"
    shutil.copytree(INGEST_REGISTRY, target)
    return target


@pytest.fixture
def archive(tmp_path: Path) -> Archive:
    """An empty archive in a temporary directory."""
    return Archive(tmp_path / "archive")


@pytest.fixture
def api() -> FakeApi:
    return FakeApi()

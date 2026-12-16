"""Fixtures: a writable copy of the fixture registry and an in-place CSV editor."""

import csv
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from registry_helpers import FIXTURE_REGISTRY, Edit, Rows


@pytest.fixture
def registry_dir(tmp_path: Path) -> Path:
    """A throwaway copy of the fixture registry."""
    target = tmp_path / "registry"
    shutil.copytree(FIXTURE_REGISTRY, target)
    return target


@pytest.fixture
def edit(registry_dir: Path) -> Edit:
    """Edit a CSV of ``registry_dir`` in place: ``edit("games.csv", lambda rows: ...)``."""

    def apply(filename: str, change: Callable[[Rows], None]) -> None:
        path = registry_dir / filename
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or [])
            rows = list(reader)
        change(rows)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    return apply

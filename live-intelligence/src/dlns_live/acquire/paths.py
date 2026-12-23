"""Filesystem locations. Everything heavy lives under git-ignored, configurable roots."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[3]


def data_root() -> Path:
    """Generated data root: env ``DLNS_LIVE_DATA`` or ``<project>/data``."""
    return Path(os.environ.get("DLNS_LIVE_DATA") or PROJECT_DIR / "data")


def models_root() -> Path:
    """Trained model root: env ``DLNS_LIVE_MODELS`` or ``<project>/models``."""
    return Path(os.environ.get("DLNS_LIVE_MODELS") or PROJECT_DIR / "models")


def _find_up(relative: str) -> Path | None:
    for parent in PROJECT_DIR.parents:
        candidate = parent / relative
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    return None


def dlns_archive_dir() -> Path:
    """Read-only DLNS match archive (``*.json.gz``): env ``DLNS_ARCHIVE_DIR`` or found upwards.

    The archive is git-ignored, so from a worktree it is found in the main checkout.
    """
    env = os.environ.get("DLNS_ARCHIVE_DIR")
    if env:
        return Path(env)
    found = _find_up("data/archive")
    if found is None:
        raise FileNotFoundError("DLNS archive not found; set DLNS_ARCHIVE_DIR")
    return found


def dlns_registry_dir() -> Path:
    """Read-only curated registry (``games.csv``): env ``DLNS_REGISTRY_DIR`` or found upwards."""
    env = os.environ.get("DLNS_REGISTRY_DIR")
    if env:
        return Path(env)
    found = _find_up("data/nightshift")
    if found is None:
        raise FileNotFoundError("DLNS registry not found; set DLNS_REGISTRY_DIR")
    return found

"""Paths for the research project. Everything generated lives under git-ignored folders."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = Path(os.environ.get("DLNS_LIVE_DATA", PROJECT_ROOT / "data"))
MODELS_ROOT = Path(os.environ.get("DLNS_LIVE_MODELS", PROJECT_ROOT / "models"))


def repo_root() -> Path:
    """The repository checkout this project sits in (read-only use)."""
    return PROJECT_ROOT.parent


def dashboard_registry_dir() -> Path:
    """The dashboard's curated registry (read-only). Overridable for tests."""
    return Path(os.environ.get("DLNS_REGISTRY_DIR", repo_root() / "data" / "nightshift"))


def dashboard_archive_dir() -> Path:
    """The dashboard's match archive (read-only, git-ignored, lives in the main checkout)."""
    env = os.environ.get("DLNS_ARCHIVE_DIR")
    if env:
        return Path(env)
    local = repo_root() / "data" / "archive"
    if local.is_dir():
        return local
    # A worktree has no archive of its own: fall back to the main checkout's copy.
    parts = repo_root().parts
    if ".claude" in parts:
        main = Path(*parts[: parts.index(".claude")])
        return main / "data" / "archive"
    return local

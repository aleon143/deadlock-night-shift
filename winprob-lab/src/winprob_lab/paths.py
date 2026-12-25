"""Where the lab keeps its data (never inside Git) and where the read-only inputs are."""

from __future__ import annotations

import os
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[2]  # winprob-lab/
REPO_ROOT = LAB_ROOT.parent


def data_root() -> Path:
    """``data/winprob-lab`` of this checkout; ``WINPROB_LAB_DATA`` overrides it."""
    return Path(os.environ.get("WINPROB_LAB_DATA") or REPO_ROOT / "data" / "winprob-lab")


def archive_dir() -> Path:
    """The Night Shift match archive (read-only). ``DLNS_ARCHIVE`` overrides the default, the
    archive of the main checkout this worktree belongs to."""
    env = os.environ.get("DLNS_ARCHIVE")
    if env:
        return Path(env)
    local = REPO_ROOT / "data" / "archive"
    if local.is_dir() and any(local.glob("*.json.gz")):
        return local
    # A worktree lives in <main>/.claude/worktrees/<name>; the archive is git-ignored there.
    return REPO_ROOT.parents[2] / "data" / "archive"


def registry_dir() -> Path:
    return REPO_ROOT / "data" / "nightshift"

"""Paths for the research project. Everything generated lives under git-ignored folders."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = Path(os.environ.get("DLNS_LIVE_DATA", PROJECT_ROOT / "data"))
MODELS_ROOT = Path(os.environ.get("DLNS_LIVE_MODELS", PROJECT_ROOT / "models"))


def writable_path(path: str | Path) -> Path:
    """Resolve an output path and refuse it unless it lies inside this project, its data or
    model folders, or the system temp folder. Symlinks are resolved first. Nothing this
    project writes may land in the dashboard's tree."""
    import tempfile

    resolved = Path(path).expanduser().resolve()
    roots = [PROJECT_ROOT, DATA_ROOT, MODELS_ROOT, Path(tempfile.gettempdir())]
    extra = os.environ.get("TMPDIR")
    if extra:
        roots.append(Path(extra))
    for root in roots:
        if resolved.is_relative_to(root.expanduser().resolve()):
            return resolved
    raise ValueError(
        f"refusing to write to {resolved}: outside the live-intelligence project. "
        "Use a path under the project, DLNS_LIVE_DATA, DLNS_LIVE_MODELS or the temp folder."
    )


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

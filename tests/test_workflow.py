"""Regression tests for the sync-and-deploy workflow (Codex phase 3 r1/r2: P3-2, P3-3)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SYNC_MODE = ROOT / "tools" / "sync_mode.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"
ZERO = "0" * 40


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, path: str, message: str) -> str:
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(message, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def history(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A: docs, B: registry, C: docs, D: docs."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "test")
    shas = {
        "A": _commit(tmp_path, "docs/a.md", "A"),
        "B": _commit(tmp_path, "data/nightshift/games.csv", "B"),
        "C": _commit(tmp_path, "docs/c.md", "C"),
        "D": _commit(tmp_path, "docs/d.md", "D"),
    }
    return tmp_path, shas


def _mode(repo: Path, event: str, before: str, after: str) -> str:
    result = subprocess.run(
        ["bash", str(SYNC_MODE), event, before, after],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def test_registry_change_in_an_earlier_commit_of_the_push_syncs(
    history: tuple[Path, dict[str, str]],
) -> None:
    repo, sha = history
    assert _mode(repo, "push", sha["A"], sha["C"]) == "new-only"


def test_code_only_push_does_not_sync(history: tuple[Path, dict[str, str]]) -> None:
    repo, sha = history
    assert _mode(repo, "push", sha["C"], sha["D"]) == "none"


@pytest.mark.parametrize("before", [ZERO, "deadbeef" * 5])
def test_unknown_previous_tip_syncs(history: tuple[Path, dict[str, str]], before: str) -> None:
    repo, sha = history
    assert _mode(repo, "push", before, sha["D"]) == "new-only"


@pytest.mark.parametrize("event", ["schedule", "workflow_dispatch"])
def test_scheduled_and_manual_runs_do_a_full_sync(
    history: tuple[Path, dict[str, str]], event: str
) -> None:
    repo, sha = history
    assert _mode(repo, event, sha["C"], sha["D"]) == "full"


def _step(name: str) -> str:
    """The text of one step of the build job, from its name to the next step."""
    text = WORKFLOW.read_text(encoding="utf-8")
    match = re.search(rf"- name: {re.escape(name)}\n(.*?)(?=\n      - |\n  deploy:)", text, re.S)
    assert match, f"step {name!r} not found"
    return match.group(1)


def test_payloads_are_uploaded_even_when_ingestion_fails() -> None:
    sync = _step("Sync new matches")
    assert "archive_release.sh push" not in sync, "upload must not sit behind ingestion"
    upload = _step("Push new payloads to the archive release")
    assert "always()" in upload
    assert "steps.pull.outcome == 'success'" in upload
    assert "archive_release.sh push" in upload


def test_a_failed_ingestion_still_blocks_the_deploy() -> None:
    # Steps after the upload have no always(): a failed sync stops the build, so the deploy
    # job, which needs it, never runs.
    for name in ("Propose registry changes", "Build the database and export", "Build the site"):
        assert "always()" not in _step(name)
    assert "needs: build" in WORKFLOW.read_text(encoding="utf-8")


def test_large_push_with_an_early_registry_change_still_syncs(tmp_path: Path) -> None:
    """P3-7: a big diff must not read as "no registry change" (SIGPIPE under pipefail)."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "test")
    before = _commit(tmp_path, "docs/a.md", "A")
    registry = tmp_path / "data" / "nightshift"
    registry.mkdir(parents=True)
    for i in range(20000):
        (registry / f"r{i:05d}.csv").write_text("x", encoding="utf-8")
    after = _commit(tmp_path, "docs/b.md", "B")
    assert _mode(tmp_path, "push", before, after) == "new-only"

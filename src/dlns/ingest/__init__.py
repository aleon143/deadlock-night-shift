"""Ingest: fetch match payloads, keep them in the raw archive, enrich registry games (plan §10).

Run it as ``python -m dlns.ingest sync [--new-only]``; operations are described in
``docs/ingest.md``.
"""

from dlns.ingest.archive import Archive
from dlns.ingest.cli import main
from dlns.ingest.enrich import Enrichment, RosterHistory, SideFlag, enrich
from dlns.ingest.sync import Mode, SyncReport, reset_games, run_sync

__all__ = [
    "Archive",
    "Enrichment",
    "Mode",
    "RosterHistory",
    "SideFlag",
    "SyncReport",
    "enrich",
    "main",
    "reset_games",
    "run_sync",
]

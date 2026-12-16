"""Command line for the ingest job: ``python -m dlns.ingest {sync,reenrich,reset}``.

``sync`` and ``reenrich`` print their run summary as Markdown; ``--json`` writes it as JSON
and ``--step-summary`` appends the Markdown to a file such as ``$GITHUB_STEP_SUMMARY``.
``reenrich`` revisits archived games without the API and settles their sides; ``reset`` gives
``unavailable`` games a fresh start (``docs/ingest.md``).

Exit codes: 0 when the run completed (failed fetches are expected and stay pending), 2 when
the registry is invalid or a reset is refused.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from dlns.api.client import MatchClient
from dlns.ingest.archive import DEFAULT_ARCHIVE_ROOT, Archive
from dlns.ingest.reenrich import ReenrichReport, run_reenrich
from dlns.ingest.sync import (
    InvalidRegistryError,
    Mode,
    ResetRefusedError,
    SyncReport,
    reset_games,
    run_sync,
)
from dlns.registry.fetch_state import utc_now

DEFAULT_REGISTRY = Path("data/nightshift")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ingest command line; return the process exit code."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "reset":
            for key in reset_games(args.registry, args.game_keys):
                print(f"{key}: reset to pending_api")
            return 0
        report: SyncReport | ReenrichReport
        if args.command == "reenrich":
            report = run_reenrich(args.registry, Archive(args.archive))
        else:
            mode = Mode.NEW_ONLY if args.new_only else Mode.SYNC
            with MatchClient() as client:
                report = run_sync(args.registry, Archive(args.archive), client, utc_now(), mode)
    except InvalidRegistryError as exc:
        print(f"error: {exc}; run the registry validation and fix:", file=sys.stderr)
        for issue in exc.issues:
            print(f"  {issue}", file=sys.stderr)
        return 2
    except ResetRefusedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    markdown = report.to_markdown()
    print(markdown, end="")
    if args.json is not None:
        args.json.write_text(json.dumps(report.to_json(), indent=2) + "\n", encoding="utf-8")
    if args.step_summary is not None:
        with args.step_summary.open("a", encoding="utf-8") as handle:
            handle.write(markdown)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m dlns.ingest", description=__doc__)
    parser.add_argument(
        "--registry", type=Path, default=DEFAULT_REGISTRY, help="registry CSV directory"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    sync = commands.add_parser("sync", help="fetch due matches and enrich their games")
    sync.add_argument("--new-only", action="store_true", help="only games never attempted before")
    reenrich = commands.add_parser(
        "reenrich", help="revisit archived games offline: checks, blank and reversed sides"
    )
    for command in (sync, reenrich):
        command.add_argument(
            "--archive", type=Path, default=DEFAULT_ARCHIVE_ROOT, help="raw archive directory"
        )
        command.add_argument("--json", type=Path, help="write the run summary as JSON here")
        command.add_argument(
            "--step-summary", type=Path, help="append the Markdown summary here (GitHub Actions)"
        )

    reset = commands.add_parser("reset", help="put unavailable games back to pending_api")
    reset.add_argument("game_keys", nargs="+", metavar="GAME_KEY")
    return parser

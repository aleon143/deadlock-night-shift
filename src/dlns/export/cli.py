"""Command line for the exporter: ``python -m dlns.export --db <duckdb> --out <dir>``."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from dlns.build.steam_names import load_steam_names
from dlns.contracts import ContractError
from dlns.export.hero_art import HERO_ART_DIR, HEROES_PATH, HeroArt
from dlns.export.pipeline import export
from dlns.export.refs import STEAM_NAMES_PATH
from dlns.export.team_logos import TEAM_LOGO_DIR, TeamLogos

DEFAULT_OUT = Path("site/public/data")
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def default_generated_at() -> str:
    """``SOURCE_DATE_EPOCH`` if set (reproducible builds convention), else the current time."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    moment = datetime.fromtimestamp(int(epoch), UTC) if epoch else datetime.now(UTC)
    return moment.strftime(TIMESTAMP_FORMAT)


def _timestamp(text: str) -> str:
    """Normalize an RFC 3339 argument to UTC with a ``Z`` suffix."""
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        raise argparse.ArgumentTypeError("needs a time zone, e.g. 2026-12-16T06:00:00Z")
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        prog="python -m dlns.export",
        description="Export the facts files and rate-free page payloads as JSON.",
    )
    parser.add_argument("--db", type=Path, required=True, help="DuckDB database to read")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help=f"output directory (default {DEFAULT_OUT})"
    )
    parser.add_argument(
        "--generated-at",
        type=_timestamp,
        default=None,
        help="timestamp written into every file (default SOURCE_DATE_EPOCH, else now)",
    )
    parser.add_argument(
        "--steam-names",
        type=Path,
        default=STEAM_NAMES_PATH,
        help=f"pinned Steam names, used when present (default {STEAM_NAMES_PATH})",
    )
    parser.add_argument(
        "--hero-art",
        type=Path,
        default=HERO_ART_DIR,
        help=f"pinned hero images, copied into the output when present (default {HERO_ART_DIR})",
    )
    parser.add_argument(
        "--heroes",
        type=Path,
        default=HEROES_PATH,
        help=f"pinned heroes, read for accent colours when present (default {HEROES_PATH})",
    )
    parser.add_argument(
        "--team-logos",
        type=Path,
        default=TEAM_LOGO_DIR,
        help=f"pinned team logos, copied into the output when present (default {TEAM_LOGO_DIR})",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the export; return the process exit code."""
    args = parse_args(argv)
    if not args.db.is_file():
        print(f"error: database not found: {args.db}", file=sys.stderr)
        return 2
    with duckdb.connect(str(args.db), read_only=True) as con:
        try:
            written = export(
                con,
                args.out,
                args.generated_at or default_generated_at(),
                load_steam_names(args.steam_names),
                hero_art=HeroArt.load(args.hero_art, args.heroes),
                team_logos=TeamLogos.load(args.team_logos),
            )
        except ContractError as error:
            print(f"error: invalid export, nothing written: {error}", file=sys.stderr)
            return 1
    print(f"wrote {len(written)} files to {args.out}")
    return 0

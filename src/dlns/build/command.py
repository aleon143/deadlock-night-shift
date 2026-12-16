"""Command line of the build: ``python -m dlns.build``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from dlns.build.errors import BuildError
from dlns.build.pipeline import build_database

DEFAULT_REGISTRY = Path("data/nightshift")
DEFAULT_ARCHIVE = Path("data/archive")
DEFAULT_HEROES = Path("data/assets/heroes.json")
DEFAULT_OUTPUT = Path("data/dlns.duckdb")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m dlns.build",
        description="Build the analytics database from the registry, the raw match archive "
        "and the pinned assets. Reads files only; never uses the network.",
    )
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY, help="registry CSVs")
    parser.add_argument(
        "--archive", type=Path, default=DEFAULT_ARCHIVE, help="directory of <match_id>.json.gz"
    )
    parser.add_argument("--heroes", type=Path, default=DEFAULT_HEROES, help="pinned heroes file")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT, help="database to write")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a build; return 0 on success and 1, with the reason on stderr, when it is refused."""
    args = _parser().parse_args(argv)
    try:
        report = build_database(
            args.out, registry_dir=args.registry, archive_dir=args.archive, heroes_path=args.heroes
        )
    except BuildError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    print(report.summary)
    return 0

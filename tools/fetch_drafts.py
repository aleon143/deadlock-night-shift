"""Fetch hero bans and drafts from SLMN.GG into ``data/nightshift/drafts.csv``. Needs the network.

The build (``python -m dlns.build``) is offline and reads only the committed CSV. This tool is
the one place that fetches drafts; review its diff before committing. Rerun it when new games
are added to ``games.csv`` (and archived), or when SLMN.GG corrects a draft.

Usage::

    uv run python tools/fetch_drafts.py                      # data/nightshift/drafts.csv
    uv run python tools/fetch_drafts.py --registry DIR --archive DIR --out FILE

Each run rewrites the CSV in full: a game that no longer validates (picks differ from our match
data, bans of unequal count, ...) drops out of the diff and is named in the report. Only games of
``games.csv`` with status ``eligible`` or ``eligible_no_sides`` count. Their sides come from the
archived payload (team 0 = amber, 1 = sapphire). Requests carry a generic User-Agent and no key;
no SLMN player records are read or stored.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx

from dlns.build.archive import read_archived_match
from dlns.build.errors import MissingArchiveError
from dlns.drafts import (
    SideHeroes,
    SkipReason,
    SlmnFetchError,
    assemble_drafts,
    fetch_records,
    write_drafts_csv,
)
from dlns.registry.enums import GameStatus
from dlns.registry.issues import Severity
from dlns.registry.loader import GAMES, load_registry

# tools/ is not a package: run as a script it is on sys.path, under pytest the test adds it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from refresh_assets import USER_AGENT

TIMEOUT_S = 60.0
COUNTED_STATUSES = frozenset({GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES})


def make_client() -> httpx.Client:
    """The real client: generic User-Agent, no credentials."""
    return httpx.Client(timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT})


def main(
    argv: Sequence[str] | None = None,
    client_factory: Callable[[], httpx.Client] = make_client,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--registry", type=Path, default=Path("data/nightshift"))
    parser.add_argument("--archive", type=Path, default=Path("data/archive"))
    parser.add_argument("--out", type=Path, default=None, help="default: <registry>/drafts.csv")
    parser.add_argument("--theme", default=None, help="SLMN theme record id (default: Night Shift)")
    args = parser.parse_args(argv)
    out: Path = args.out or args.registry / "drafts.csv"

    registry = load_registry(args.registry)
    broken = [
        i for i in registry.load_issues if i.severity is Severity.ERROR and i.file == GAMES.filename
    ]
    if broken:
        for issue in broken:
            print(f"  {issue}", file=sys.stderr)
        print(f"error: {GAMES.filename} has load errors; {out} left unchanged", file=sys.stderr)
        return 1
    counted = {
        row.value.match_id
        for row in registry.games
        if row.value.status in COUNTED_STATUSES and row.value.match_id is not None
    }
    sides: dict[int, SideHeroes] = {}
    not_archived: list[tuple[str, SkipReason]] = []
    for row in registry.games:
        game = row.value
        if game.match_id is None or game.match_id not in counted:
            continue
        try:
            info = read_archived_match(args.archive, game.match_id, game.game_key)
        except MissingArchiveError:
            not_archived.append((str(game.match_id), SkipReason.NOT_ARCHIVED))
            continue
        sides[game.match_id] = {
            "amber": frozenset(p.hero_id for p in info.players if p.team == 0),
            "sapphire": frozenset(p.hero_id for p in info.players if p.team == 1),
        }

    try:
        with client_factory() as client:
            records = fetch_records(client, args.theme) if args.theme else fetch_records(client)
    except (SlmnFetchError, httpx.HTTPError) as exc:
        print(f"error: {exc}; {out} left unchanged", file=sys.stderr)
        return 1
    rows, report = assemble_drafts(records, sides, counted)
    write_drafts_csv(out, rows)

    skipped = sorted({*report.skipped, *not_archived}, key=lambda s: (s[1].value, s[0]))
    print(f"written: {len(report.written)} games, {len(rows)} rows -> {out}")
    print(f"counted games without a draft row: {len(counted) - len(report.written)}")
    for reason, count in sorted(Counter(r.value for _, r in skipped).items()):
        print(f"{reason}: {count}")
    for code, reason in skipped:
        if reason is not SkipReason.NOT_IN_REGISTRY:
            print(f"  {reason.value} {code}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

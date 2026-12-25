"""Snapshot-row datasets (parquet under ``<data_root>/lab/``) for Night Shift and ranked games.

    uv run python -m winprob_lab.dataset nightshift
    uv run python -m winprob_lab.dataset ranked            # days up to 2026-12-18
    uv run python -m winprob_lab.dataset ranked --fresh    # the fresh test days, read once

The fresh days (from ``FRESH_FROM``) are refused without ``--fresh`` and written to their own
file, so development code cannot load them by accident. Its column ``event`` marks the days of
the holiday event (from ``EVENT_FROM``), which are not part of the primary fresh test.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from winprob_lab.features import PayloadError, snapshot_rows
from winprob_lab.paths import archive_dir, data_root, registry_dir

FRESH_FROM = date(2026, 12, 19)  # first day never used by any model work (plan 1.3)
EVENT_FROM = date(2026, 12, 22)  # holiday event with free items (plan 1.8): reported apart
FRESH_TO = date(2026, 12, 25)
NS_STATUSES = ("eligible", "eligible_no_sides")


def lab_dir() -> Path:
    path = data_root() / "lab"
    path.mkdir(parents=True, exist_ok=True)
    return path


def nightshift_frame() -> tuple[pd.DataFrame, dict[str, Any]]:
    """Rows of every registry game with a usable status and an archive payload."""
    rows: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    with open(registry_dir() / "games.csv", newline="", encoding="utf-8") as fh:
        games = list(csv.DictReader(fh))
    for game in games:
        if game["status"] not in NS_STATUSES:
            skipped[f"status:{game['status']}"] += 1
            continue
        path = archive_dir() / f"{game['match_id']}.json.gz"
        if not path.exists():
            skipped["no_payload"] += 1
            continue
        with gzip.open(path, "rt") as fh:
            payload = json.load(fh)
        try:
            match_rows = snapshot_rows(payload)
        except PayloadError as exc:
            skipped[f"payload:{exc}"] += 1
            continue
        for row in match_rows:
            rows.append(row | {"group": game["series_id"], "status": game["status"]})
    frame = pd.DataFrame(rows)
    info = {"matches": int(frame["match_id"].nunique()), "rows": len(frame)}
    return frame, info | {"series": int(frame["group"].nunique()), "skipped": dict(skipped)}


def ranked_frame(fresh: bool) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Rows of the rich ranked download: the development days, or only the fresh days."""
    rows: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    days = 0
    for path in sorted((data_root() / "api_rich" / "eternus" / "days").glob("*.ndjson.gz")):
        day = date.fromisoformat(path.name.removesuffix(".ndjson.gz"))
        if (day >= FRESH_FROM) != fresh or day > FRESH_TO:
            continue
        days += 1
        with gzip.open(path, "rt") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    match_rows = snapshot_rows(json.loads(line))
                except PayloadError as exc:
                    skipped[str(exc)[:60]] += 1
                    continue
                for row in match_rows:
                    rows.append(row | {"group": str(row["match_id"]), "event": day >= EVENT_FROM})
    frame = pd.DataFrame(rows)
    info = {"matches": int(frame["match_id"].nunique()), "rows": len(frame), "days": days}
    return frame, info | {"skipped": dict(skipped)}


def load(name: str) -> pd.DataFrame:
    """``nightshift``, ``ranked`` or ``ranked_fresh`` (the last only exists after ``--fresh``)."""
    return pd.read_parquet(lab_dir() / f"{name}.parquet")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("which", choices=("nightshift", "ranked"))
    parser.add_argument("--fresh", action="store_true", help="build the fresh test days only")
    args = parser.parse_args(argv)
    if args.which == "nightshift":
        frame, info = nightshift_frame()
        name = "nightshift"
    else:
        frame, info = ranked_frame(args.fresh)
        name = "ranked_fresh" if args.fresh else "ranked"
    frame = frame.sort_values(["start_time", "match_id", "game_time_s"]).reset_index(drop=True)
    frame.to_parquet(lab_dir() / f"{name}.parquet", index=False)
    (lab_dir() / f"{name}.info.json").write_text(json.dumps(info, indent=1))
    print(name, json.dumps(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())

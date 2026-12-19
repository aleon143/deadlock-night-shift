"""Weekly ranked hero win rates (Eternus lobbies) from the Deadlock API analytics endpoint.

    uv run python -m dlns_live.acquire.herostats download

Three requests in total (all games, short games, long games), each bucketed by start week, so
a draft prior can be computed from weeks that ended strictly before a match started. Only
``hero_id``, ``bucket``, ``wins`` and ``matches`` are stored; the endpoint returns aggregates,
never players. Written to ``<data_root>/api_herostats/eternus_weekly.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dlns_live.acquire.client import PoliteClient
from dlns_live.acquire.highrank import ETERNUS_MIN_BADGE, MAX_BADGE, _atomic_write
from dlns_live.acquire.paths import data_root

PATH = "/v1/analytics/hero-stats"
SINCE = 1751328000  # 2025-07-01 UTC, before the first DLNS game in the registry
SHORT_MAX_S = 1800  # "short" games: at most 30 minutes
LONG_MIN_S = 2400  # "long" games: at least 40 minutes
FIELDS = ("hero_id", "bucket", "wins", "matches")
WINDOWS: dict[str, dict[str, int]] = {
    "all": {},
    "short": {"max_duration_s": SHORT_MAX_S},
    "long": {"min_duration_s": LONG_MIN_S},
}


def query(window: str) -> dict[str, object]:
    return {
        "bucket": "start_time_week",
        "match_mode": "ranked",
        "game_mode": "normal",
        "min_average_badge": ETERNUS_MIN_BADGE,
        "max_average_badge": MAX_BADGE,
        "min_unix_timestamp": SINCE,
    } | WINDOWS[window]


def project(rows: Any) -> list[dict[str, int]]:
    """Keep only the allowlisted aggregate fields of well-formed rows."""
    if not isinstance(rows, list):
        raise ValueError("hero-stats response is not a list")
    out = []
    for row in rows:
        if isinstance(row, dict) and all(isinstance(row.get(k), int) for k in FIELDS):
            out.append({k: int(row[k]) for k in FIELDS})
    return sorted(out, key=lambda r: (r["bucket"], r["hero_id"]))


def output_path() -> Path:
    return data_root() / "api_herostats" / "eternus_weekly.json"


def download(client: PoliteClient) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": "dlns-live/herostats/1",
        "source": "https://api.deadlock-api.com/v1/analytics/hero-stats (community Deadlock API)",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "windows": {},
    }
    for window in WINDOWS:
        params = query(window)
        rows = project(client.get(PATH, params=params).json())
        payload["windows"][window] = {"query": params, "rows": rows}
    path = output_path()
    _atomic_write(path, json.dumps(payload, indent=0).encode())
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=["download"])
    parser.parse_args(argv)
    with PoliteClient() as client:
        payload = download(client)
    for window, entry in payload["windows"].items():
        buckets = sorted({r["bucket"] for r in entry["rows"]})
        print(window, len(entry["rows"]), "rows", len(buckets), "weeks")
    print(f"wrote {output_path()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

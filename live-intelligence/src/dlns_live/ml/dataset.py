"""Build snapshot datasets (parquet + manifest) from the DLNS archive and the high-rank set.

    uv run python -m dlns_live.ml.dataset dlns
    uv run python -m dlns_live.ml.dataset highrank --stratum eternus

DLNS match data originates from the dlns-stats community project.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import gzip
import hashlib
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from dlns_live.acquire.highrank import iter_matches, sha256_file
from dlns_live.acquire.paths import data_root, dlns_archive_dir, dlns_registry_dir
from dlns_live.ml.features import PayloadError, snapshot_rows

DLNS_STATUSES = ("eligible", "eligible_no_sides")


def load_patches(registry: Path) -> list[tuple[int, str, bool]]:
    """``(effective epoch, patch_id, is_gameplay)`` sorted by time, from ``patches.csv``."""
    patches = []
    with open(registry / "patches.csv", newline="") as fh:
        for row in csv.DictReader(fh):
            when = datetime.fromisoformat(row["effective_utc"].replace("Z", "+00:00"))
            patches.append((int(when.timestamp()), row["patch_id"], row["is_gameplay"] == "true"))
    return sorted(patches)


def patch_for(start_time: int, patches: list[tuple[int, str, bool]], gameplay: bool) -> str:
    """Latest (gameplay) patch in effect at ``start_time``; ``"pre-registry"`` before the first."""
    subset = [p for p in patches if p[2]] if gameplay else patches
    index = bisect.bisect_right([p[0] for p in subset], start_time) - 1
    return subset[index][1] if index >= 0 else "pre-registry"


def _finish(rows: list[dict[str, Any]], patches: list[tuple[int, str, bool]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame["patch_id"] = [patch_for(s, patches, gameplay=False) for s in frame["start_time"]]
    frame["gameplay_patch_id"] = [patch_for(s, patches, gameplay=True) for s in frame["start_time"]]
    return frame.sort_values(["start_time", "match_id", "game_time_s"]).reset_index(drop=True)


def build_dlns(archive: Path, registry: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Snapshot rows of professional Night Shift games; ``group`` is the series (split unit)."""
    rows: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    seen: set[int] = set()
    with open(registry / "games.csv", newline="") as fh:
        games = list(csv.DictReader(fh))
    for game in games:
        if game["status"] not in DLNS_STATUSES:
            skipped[f"status:{game['status']}"] += 1
            continue
        match_id = int(game["match_id"])
        path = archive / f"{match_id}.json.gz"
        if match_id in seen:
            skipped["duplicate_match_id"] += 1
            continue
        if not path.exists():
            skipped["no_archive_payload"] += 1
            continue
        seen.add(match_id)
        with gzip.open(path, "rt") as fh:
            payload = json.load(fh)
        try:
            match_rows = snapshot_rows(payload)
        except PayloadError as exc:
            skipped[f"payload:{str(exc)[:40]}"] += 1
            continue
        if not match_rows:
            skipped["no_snapshot_before_end"] += 1
            continue
        for row in match_rows:
            row |= {"source": "dlns", "group": game["series_id"], "status": game["status"]}
        rows.extend(match_rows)
    frame = _finish(rows, load_patches(registry))
    info = {
        "source": "DLNS archive (dlns-stats community project data via the Deadlock API)",
        "statuses": list(DLNS_STATUSES),
        "matches": int(frame["match_id"].nunique()),
        "series": int(frame["group"].nunique()),
        "rows": len(frame),
        "skipped": dict(sorted(skipped.items())),
    }
    return frame, info


def build_highrank(root: Path, registry: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Snapshot rows of one high-rank stratum; ``group`` is the match (split unit)."""
    rows: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    seen: set[int] = set()
    for payload in iter_matches(root):
        if payload["match_id"] in seen:
            skipped["duplicate_match_id"] += 1
            continue
        seen.add(payload["match_id"])
        try:
            match_rows = snapshot_rows(payload)
        except PayloadError as exc:
            skipped[f"payload:{str(exc)[:40]}"] += 1
            continue
        if not match_rows:
            skipped["no_snapshot_before_end"] += 1
            continue
        for row in match_rows:
            row |= {"source": f"highrank:{root.name}", "group": str(row["match_id"]), "status": ""}
        rows.extend(match_rows)
    frame = _finish(rows, load_patches(registry))
    manifest_path = root / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    info = {
        "source": f"Deadlock API bulk metadata, stratum {root.name}",
        "source_manifest_content_sha256": source_manifest.get("content_sha256"),
        "source_manifest_matches": source_manifest.get("matches"),
        "matches": int(frame["match_id"].nunique()),
        "rows": len(frame),
        "skipped": dict(sorted(skipped.items())),
    }
    return frame, info


def write_dataset(frame: pd.DataFrame, info: dict[str, Any], name: str) -> Path:
    out_dir = data_root() / "datasets"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.parquet"
    frame.to_parquet(path, index=False)
    # A content hash over the values (not the parquet bytes) identifies the training data.
    content = hashlib.sha256(
        pd.util.hash_pandas_object(frame, index=False).values.tobytes()
    ).hexdigest()
    manifest = info | {
        "schema": "dlns-live/dataset-manifest/1",
        "name": name,
        "file": path.name,
        "file_sha256": sha256_file(path),
        "content_sha256": content,
        "first_start_time": datetime.fromtimestamp(int(frame["start_time"].min()), UTC).isoformat(),
        "last_start_time": datetime.fromtimestamp(int(frame["start_time"].max()), UTC).isoformat(),
        "matches_by_patch": {
            k: int(v) for k, v in frame.groupby("gameplay_patch_id")["match_id"].nunique().items()
        },
        "amber_win_rate": float(frame.groupby("match_id")["label"].first().mean()),
        "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (out_dir / f"{name}.manifest.json").write_text(json.dumps(manifest, indent=1))
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build snapshot datasets.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dlns")
    hr = sub.add_parser("highrank")
    hr.add_argument("--stratum", default="eternus")
    args = parser.parse_args(argv)
    registry = dlns_registry_dir()
    if args.command == "dlns":
        frame, info = build_dlns(dlns_archive_dir(), registry)
        name = "dlns"
    else:
        frame, info = build_highrank(data_root() / "api_highrank" / args.stratum, registry)
        name = f"highrank_{args.stratum}"
    path = write_dataset(frame, info, name)
    print(json.dumps(info, indent=1))
    print(f"wrote {path} ({len(frame)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

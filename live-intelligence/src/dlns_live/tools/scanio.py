"""Reading and writing cached scans (`data/scans/<name>/obs.jsonl`)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from dlns_live.config import writable_path

OBS, ENRICHED, ENRICHED_META = "obs.jsonl", "obs_enriched.jsonl", "obs_enriched.meta.json"
SOURCE_META = "source.json"


def _stamp(path: Path) -> dict:
    st = path.stat()
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}


def read_rows(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def write_rows(path: Path, rows: list[dict]) -> None:
    """Replace the file in one step: a reader never sees half of it. Both the file and its
    temporary neighbour must resolve inside the project (a symlink placed at either name
    is followed first, then refused if it leads out)."""
    path = writable_path(path)
    tmp = writable_path(path.with_suffix(path.suffix + ".tmp"))
    with open(tmp, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    os.replace(tmp, path)


def merge_rows(old: list[dict], new: list[dict]) -> list[dict]:
    """One row per timestamp, ordered by time; a new row replaces an old one."""
    by_time = {round(r["video_time_s"] * 1000): r for r in old}
    by_time.update({round(r["video_time_s"] * 1000): r for r in new})
    return [by_time[k] for k in sorted(by_time)]


def stamp(scan_dir: Path) -> dict:
    """Identifies the current `obs.jsonl`; taken before enrichment reads it."""
    return _stamp(scan_dir / OBS)


def mark_enriched(scan_dir: Path, made_from: dict) -> None:
    """Record which `obs.jsonl` the enriched copy was computed from (`made_from` is the
    stamp taken before reading it, not the file's state now)."""
    writable_path(scan_dir / ENRICHED_META).write_text(json.dumps(made_from))


def bind_source(scan_dir: Path, fingerprint: str) -> None:
    """Tie a scan folder to one recording. A folder that holds another recording's rows is
    refused: merging by timestamp across recordings would mix footage."""
    meta = writable_path(scan_dir / SOURCE_META)
    if meta.exists():
        known = json.loads(meta.read_text()).get("fingerprint")
        if known != fingerprint:
            raise SystemExit(
                f"{scan_dir} holds a scan of another recording ({known}); use another --out"
            )
        return
    if (scan_dir / OBS).exists():
        raise SystemExit(
            f"{scan_dir} holds a scan whose recording is not recorded; use --replace to "
            "start it over or another --out"
        )
    meta.write_text(json.dumps({"fingerprint": fingerprint}))


def enrichment_is_current(scan_dir: Path) -> bool:
    meta = scan_dir / ENRICHED_META
    if not (scan_dir / ENRICHED).exists() or not meta.exists():
        return False
    return json.loads(meta.read_text()) == _stamp(scan_dir / OBS)


def observations(scan_dir: Path, *, enriched: bool = True) -> list[dict]:
    """The scan's observations. With `enriched`, the copy that carries death probabilities,
    which must have been made from the current `obs.jsonl`: a stale copy is an error, not a
    silent fallback."""
    if enriched and (scan_dir / ENRICHED).exists():
        if not enrichment_is_current(scan_dir):
            raise RuntimeError(
                f"{scan_dir / ENRICHED} was not made from the current {OBS}; run "
                f"`python -m dlns_live.tools.enrich {scan_dir}` again"
            )
        return read_rows(scan_dir / ENRICHED)
    return read_rows(scan_dir / OBS)

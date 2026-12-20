"""Build the site's fixture dataset: a few real events exported through the real pipeline.

CI has no raw archive (it is git-ignored and lives in the ``match-archive`` release), so the
site's build, Vitest and Playwright run against this small committed slice instead of the full
export. It is real data from real matches: weeks 3 and 4 (EU and NA qualifiers and finals,
including the corrected week 4 EU finals side swap), week 68 (EU and NA) and Shift #06 APAC. Week 68
and Shift #06 APAC share ISO week 2026-W50, so home's ``current_events`` has two entries.

Usage (needs the local archive: ``tools/archive_release.sh pull``)::

    uv run python tools/make_site_fixture.py

Rerun it whenever a contract, the exporter or the registry rows of these events change, and
commit the result. The timestamp is fixed so reruns give identical files.
"""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
from pathlib import Path

from dlns.build import build_database
from dlns.export.cli import main as export_main

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "data" / "nightshift"
ARCHIVE = ROOT / "data" / "archive"
HEROES = ROOT / "data" / "assets" / "heroes.json"
OUT = ROOT / "site" / "tests" / "fixtures" / "data"

EVENTS = ("ns-week-03", "ns-week-04", "ns-week-68", "shift06-apac")
GENERATED_AT = "2026-12-17T00:00:00Z"

# Files filtered to the chosen events; fetch_state.csv, source_notes.csv and drafts.csv follow the
# kept games; the rest (teams, players, aliases, patches) are copied.
BY_EVENT = ("events.csv", "series.csv", "games.csv")


def _filter_csv(src: Path, dst: Path, keep: set[str], column: str) -> set[str]:
    """Copy the rows of ``src`` whose ``column`` is in ``keep``; return their first-column keys."""
    with src.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = [row for row in reader if row[column] in keep]
    with dst.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return {row[fields[0]] for row in rows}


def main() -> int:
    if not ARCHIVE.is_dir():
        print("no local archive; run tools/archive_release.sh pull first", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        registry = Path(tmp) / "registry"
        shutil.copytree(REGISTRY, registry)
        keep = set(EVENTS)
        for name in BY_EVENT:
            column = "event_id"
            kept = _filter_csv(REGISTRY / name, registry / name, keep, column)
            if name == "games.csv":
                games = kept
        _filter_csv(REGISTRY / "fetch_state.csv", registry / "fetch_state.csv", games, "game_key")
        with (registry / "games.csv").open(newline="", encoding="utf-8") as fh:
            match_ids = {row["match_id"] for row in csv.DictReader(fh) if row["match_id"]}
        _filter_csv(
            REGISTRY / "source_notes.csv", registry / "source_notes.csv", match_ids, "match_id"
        )
        _filter_csv(REGISTRY / "drafts.csv", registry / "drafts.csv", match_ids, "match_id")

        db = Path(tmp) / "fixture.duckdb"
        report = build_database(db, registry_dir=registry, archive_dir=ARCHIVE, heroes_path=HEROES)
        print(f"built {report.matches} matches from {len(games)} games in {', '.join(EVENTS)}")

        if OUT.exists():
            shutil.rmtree(OUT)
        return export_main(["--db", str(db), "--out", str(OUT), "--generated-at", GENERATED_AT])


if __name__ == "__main__":
    raise SystemExit(main())

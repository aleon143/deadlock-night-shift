"""Command line entry point: run the adapters, merge, validate, write, summarise."""

import argparse
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from dlns.discover import dlns_repo, dlns_week_pages
from dlns.discover.candidate import Candidate
from dlns.discover.merge import MergeReport, RegistryDraft, merge
from dlns.discover.report import format_report
from dlns.registry import errors_only, load_registry, validate_registry
from dlns.registry.csvio import write_table
from dlns.registry.loader import EVENTS, GAMES, SERIES, TEAM_ALIASES, TEAMS, Registry

SOURCES = ("repo", "pages")
DEFAULT_REGISTRY = Path("data/nightshift")


def main(argv: Sequence[str] | None = None) -> int:
    """Run discovery. Returns 0 on success, 1 if the result would not pass validation."""
    args = _parser().parse_args(argv)
    registry = load_registry(args.registry)
    blocking = errors_only(validate_registry(registry))
    if blocking:
        print("The registry has errors; fix them before running discovery:", file=sys.stderr)
        for issue in blocking:
            print(f"  {issue}", file=sys.stderr)
        return 1

    candidates: list[Candidate] = []
    skipped_rows: list[str] = []
    # The feed goes first: it records sides, region and stage, so its description of a
    # game is the one that gets stored when both sources list it.
    if "repo" in args.sources:
        feed = dlns_repo.load_feed(args.feed_dir) if args.feed_dir else dlns_repo.fetch_feed()
        candidates.extend(dlns_repo.candidates_from_feed(feed))
    if "pages" in args.sources:
        for html in _week_pages(args, registry):
            result = dlns_week_pages.candidates_from_week_page(
                dlns_week_pages.parse_week_page(html), args.today
            )
            candidates.extend(result.candidates)
            skipped_rows.extend(result.skipped)

    draft = RegistryDraft.from_registry(registry)
    report = merge(draft, candidates)
    print(format_report(report, skipped_rows))
    if not report.modifies_registry:
        print("\nNothing to write: the registry is up to date.")
        return 0
    problems = _validate_draft(draft, registry)
    if problems:
        print("\nNot written: the merged registry would have errors:", file=sys.stderr)
        for line in problems:
            print(f"  {line}", file=sys.stderr)
        return 1
    if args.dry_run:
        print("\nDry run: nothing written.")
        return 0
    _write(draft, args.registry, report)
    print(f"\nWrote {args.registry}. Review the diff before merging.")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m dlns.discover",
        description="Find Night Shift games in dlns-stats and propose them to the registry.",
    )
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY, help="registry folder")
    parser.add_argument(
        "--sources",
        type=_sources,
        default=SOURCES,
        help="comma-separated adapters to run: repo, pages (default: both)",
    )
    parser.add_argument(
        "--weeks",
        type=_week_range,
        help="week pages to read, e.g. 60-66 (default: last four weeks plus open series)",
    )
    parser.add_argument(
        "--feed-dir",
        type=Path,
        help="read matches.json / brackets.json from this folder instead of the pinned commit",
    )
    parser.add_argument(
        "--pages-dir",
        type=Path,
        help="read saved week pages (week<N>.html) from this folder instead of the site",
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=datetime.now(UTC).date(),
        help="UTC date used to tell running series from finished ones (default: today)",
    )
    parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    return parser


def _sources(text: str) -> tuple[str, ...]:
    chosen = tuple(part.strip() for part in text.split(",") if part.strip())
    unknown = [name for name in chosen if name not in SOURCES]
    if unknown or not chosen:
        raise argparse.ArgumentTypeError(f"choose from {', '.join(SOURCES)}")
    return chosen


def _week_range(text: str) -> list[int]:
    first, _, last = text.partition("-")
    try:
        start, end = int(first), int(last or first)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use a week number or a range such as 60-66") from exc
    if start < 1 or end < start:
        raise argparse.ArgumentTypeError("use a week number or a range such as 60-66")
    return list(range(start, end + 1))


def _week_pages(args: argparse.Namespace, registry: Registry) -> list[str]:
    """HTML of the week pages to reconcile, from disk or from the site."""
    events = [row.value for row in registry.events]
    series = [row.value for row in registry.series]
    if args.pages_dir is not None:
        saved = {
            int(path.stem.removeprefix("week")): path
            for path in args.pages_dir.glob("week*.html")
            if path.stem.removeprefix("week").isdigit()
        }
        if not saved:
            raise SystemExit(f"no week<N>.html files in {args.pages_dir}")
        weeks = args.weeks or dlns_week_pages.weeks_to_reconcile(max(saved), events, series)
        return [saved[week].read_text(encoding="utf-8") for week in weeks if week in saved]
    client = dlns_week_pages.WeekPageClient()
    weeks = args.weeks or dlns_week_pages.weeks_to_reconcile(
        max(client.latest_weeks()), events, series
    )
    pages = (client.week_html(week) for week in weeks)
    return [html for html in pages if html is not None]


def _validate_draft(draft: RegistryDraft, registry: Registry) -> list[str]:
    """Errors the merged registry would have, checked on a scratch copy before writing."""
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch)
        for path in registry.root.glob("*.csv"):
            (target / path.name).write_bytes(path.read_bytes())
        _write_tables(draft, target)
        return [str(issue) for issue in errors_only(validate_registry(load_registry(target)))]


def _write(draft: RegistryDraft, directory: Path, report: MergeReport) -> None:
    """Write only the tables this run touched, so untouched files keep their bytes."""
    touched = {change.table for change in report.changes}
    _write_tables(
        draft,
        directory,
        events=bool(report.new_events) or "events" in touched,
        series=bool(report.new_series) or "series" in touched,
        games=bool(report.new_games) or "games" in touched,
        teams=bool(report.new_teams),
        team_aliases=bool(report.new_aliases),
    )


def _write_tables(
    draft: RegistryDraft,
    directory: Path,
    *,
    events: bool = True,
    series: bool = True,
    games: bool = True,
    teams: bool = True,
    team_aliases: bool = True,
) -> None:
    if events:
        write_table(directory, EVENTS, draft.events)
    if series:
        write_table(directory, SERIES, draft.series)
    if games:
        write_table(directory, GAMES, draft.games)
    if teams:
        write_table(directory, TEAMS, draft.teams)
    if team_aliases:
        write_table(directory, TEAM_ALIASES, draft.team_aliases)

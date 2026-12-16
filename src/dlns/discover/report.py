"""Plain-text summary of a discovery run, written for the person reviewing the diff."""

from collections import Counter
from collections.abc import Iterable, Sequence

from dlns.discover.merge import Held, MergeReport


def format_report(report: MergeReport, skipped_rows: Sequence[str] = ()) -> str:
    """Counts first, then every change, conflict and held candidate in full.

    New rows are only counted per event (they are in the CSV diff); everything that needs
    a decision is listed line by line.
    """
    lines = [
        "Discovery summary",
        f"  new: {len(report.new_events)} events, {len(report.new_series)} series, "
        f"{len(report.new_games)} games, {len(report.new_teams)} teams, "
        f"{len(report.new_aliases)} aliases",
        f"  filled or updated cells: {len(report.changes)}",
        f"  conflicts (not applied): {len(report.conflicts)}",
        f"  held back: {len(report.held)}",
        f"  placeholders the registry already has a match for: {len(report.superseded)}",
        f"  page rows skipped: {len(skipped_rows)}",
        f"  already in the registry, unchanged: {report.identical}",
    ]
    if report.new_games:
        lines.append("")
        lines.append("New games per event (status counts):")
        per_event: dict[str, Counter[str]] = {}
        for game in report.new_games:
            per_event.setdefault(game.event_id, Counter())[game.status] += 1
        for event_id, statuses in per_event.items():
            detail = ", ".join(f"{count} {status}" for status, count in sorted(statuses.items()))
            lines.append(f"  {event_id}: {detail}")
    if report.new_teams:
        lines.append("")
        lines.append("New teams (check for duplicates of existing teams):")
        lines.extend(f"  {team.team_id}: {team.display_name}" for team in report.new_teams)
    if report.changes:
        lines.append("")
        lines.append("Filled or updated cells:")
        lines.extend(
            f"  {c.table} {c.key}: {c.column} '{c.old}' -> '{c.new}'  [{c.source_ref}]"
            for c in report.changes
        )
    if report.conflicts:
        lines.append("")
        lines.append("Conflicts (registry kept; edit the CSV if the source is right):")
        lines.extend(
            f"  {c.table} {c.key}: {c.column} is '{c.registry}', source says '{c.candidate}'"
            f"  [{c.source_ref}]"
            for c in report.conflicts
        )
    lines.extend(_held_section("Held back (not added):", report.held))
    lines.extend(
        _held_section("Placeholders ignored (the registry has the match):", report.superseded)
    )
    if skipped_rows:
        lines.append("")
        lines.append("Page rows skipped (no candidate could be built):")
        lines.extend(f"  {row}" for row in skipped_rows)
    return "\n".join(lines)


def _held_section(title: str, items: Iterable[Held]) -> list[str]:
    rows = [f"  {item.subject}: {item.reason}  [{item.source_ref}]" for item in items]
    return ["", title, *rows] if rows else []

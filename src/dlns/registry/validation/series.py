"""Rules for ``series.csv``."""

from dlns.registry.csvio import Row
from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import EVENTS, SERIES
from dlns.registry.models import Series
from dlns.registry.validation.context import Context, duplicate_issues

FILE = SERIES.filename


def check_series(ctx: Context) -> list[Issue]:
    """Unique ids, known event and teams, a real opponent, a winner who played."""
    issues = duplicate_issues(
        ctx.registry.series,
        lambda s: s.series_id,
        file=FILE,
        code=IssueCode.DUPLICATE_KEY,
        label="series_id",
    )
    for row in ctx.registry.series:
        issues.extend(_check_row(ctx, row))
    return issues


def _check_row(ctx: Context, row: Row[Series]) -> list[Issue]:
    series, line = row.value, row.line
    event = ctx.events.get(series.event_id)
    if event is None:
        if not ctx.is_missing(series.event_id, ctx.events, EVENTS.filename):
            return []
        message = f"event_id '{series.event_id}' is not in events.csv"
        return [error(IssueCode.UNKNOWN_REFERENCE, FILE, line, message)]
    issues = [
        issue
        for column, value in (("team_a", series.team_a), ("team_b", series.team_b))
        if (issue := ctx.team_issue(value, series.event_id, FILE, line, column)) is not None
    ]
    if series.team_a == series.team_b:
        message = "team_a and team_b are the same team"
        issues.append(error(IssueCode.SAME_TEAM_TWICE, FILE, line, message))
    winner = series.awarded_winner
    if winner is not None and winner not in (series.team_a, series.team_b):
        message = f"awarded_winner '{winner}' must be team_a or team_b of this series"
        issues.append(error(IssueCode.TEAM_NOT_IN_SERIES, FILE, line, message))
    if series.region and event.regions and series.region not in event.regions:
        allowed = ", ".join(event.regions)
        message = f"region {series.region} is not one of the event's regions ({allowed})"
        issues.append(error(IssueCode.REGION_NOT_IN_EVENT, FILE, line, message))
    return issues

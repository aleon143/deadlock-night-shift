"""Rules for ``source_notes.csv``."""

from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import GAMES, SOURCE_NOTES
from dlns.registry.validation.context import Context, duplicate_issues

FILE = SOURCE_NOTES.filename


def check_source_notes(ctx: Context) -> list[Issue]:
    """One note per match and source, each for a match id that a game in games.csv holds."""
    issues = duplicate_issues(
        ctx.registry.source_notes,
        lambda n: (n.match_id, n.source.value),
        file=FILE,
        code=IssueCode.DUPLICATE_KEY,
        label="(match_id, source)",
    )
    if GAMES.filename in ctx.incomplete:
        return issues
    match_ids = {g.match_id for g in ctx.games.values() if g.match_id is not None}
    for row in ctx.registry.source_notes:
        if row.value.match_id not in match_ids:
            message = f"match_id {row.value.match_id} is not the match_id of any game in games.csv"
            issues.append(error(IssueCode.UNKNOWN_REFERENCE, FILE, row.line, message))
    return issues

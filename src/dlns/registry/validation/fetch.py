"""Rules for ``fetch_state.csv``."""

from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import FETCH_STATE, GAMES
from dlns.registry.validation.context import Context, duplicate_issues

FILE = FETCH_STATE.filename


def check_fetch_state(ctx: Context) -> list[Issue]:
    """One row per game, each for an existing game that has a match_id to fetch."""
    issues = duplicate_issues(
        ctx.registry.fetch_state,
        lambda s: s.game_key,
        file=FILE,
        code=IssueCode.DUPLICATE_KEY,
        label="game_key",
    )
    for row in ctx.registry.fetch_state:
        game = ctx.games.get(row.value.game_key)
        if ctx.is_missing(row.value.game_key, ctx.games, GAMES.filename):
            message = f"game_key '{row.value.game_key}' is not in games.csv"
            issues.append(error(IssueCode.UNKNOWN_REFERENCE, FILE, row.line, message))
        elif game is not None and game.match_id is None:
            message = f"game {game.game_key} has no match_id, so it cannot be fetched"
            issues.append(error(IssueCode.BAD_FETCH_STATE, FILE, row.line, message))
    return issues

"""Rules across rows of ``games.csv``: uniqueness and per-series numbering."""

from collections import defaultdict

from dlns.registry.csvio import Row
from dlns.registry.enums import GameStatus
from dlns.registry.issues import Issue, IssueCode, diagnostic
from dlns.registry.loader import GAMES, SERIES
from dlns.registry.models import Game
from dlns.registry.series_result import missing_game_numbers
from dlns.registry.validation.context import Context, duplicate_issues

FILE = GAMES.filename


def check_game_uniqueness(ctx: Context) -> list[Issue]:
    """``game_key`` and ``match_id`` unique; a game number used once per series."""
    games = ctx.registry.games
    return [
        *duplicate_issues(
            games,
            lambda g: g.game_key,
            file=FILE,
            code=IssueCode.DUPLICATE_KEY,
            label="game_key",
        ),
        *duplicate_issues(
            games,
            lambda g: g.match_id,
            file=FILE,
            code=IssueCode.DUPLICATE_MATCH_ID,
            label="match_id",
        ),
        *duplicate_issues(
            games,
            _series_game_label,
            file=FILE,
            code=IssueCode.DUPLICATE_GAME_NUMBER,
            label="game number",
        ),
    ]


def series_diagnostics(ctx: Context) -> list[Issue]:
    """Allowed-but-notable facts per series: numbering gaps, numbers past the format,
    forfeits without an official winner. These never block a change."""
    by_series: dict[str, list[Row[Game]]] = defaultdict(list)
    for row in ctx.registry.games:
        if row.value.series_id is not None:
            by_series[row.value.series_id].append(row)
    lines = {row.value.series_id: row.line for row in ctx.registry.series}
    issues = []
    for series_id, rows in sorted(by_series.items()):
        series = ctx.series.get(series_id)
        if series is None:
            continue
        line = lines[series_id]
        numbers = sorted({n for row in rows if (n := row.value.game_number) is not None})
        missing = missing_game_numbers(row.value for row in rows)
        if missing:
            listed = ", ".join(str(n) for n in missing)
            message = f"series {series_id} has no row for game {listed} (gaps are allowed)"
            issues.append(diagnostic(IssueCode.GAME_NUMBER_GAP, SERIES.filename, line, message))
        limit = series.format.max_games
        if limit is not None and numbers and numbers[-1] > limit:
            message = f"series {series_id} has game {numbers[-1]} but is {series.format}"
            issues.append(
                diagnostic(IssueCode.GAME_NUMBER_OVER_FORMAT, SERIES.filename, line, message)
            )
        has_forfeit = any(row.value.status is GameStatus.FORFEIT for row in rows)
        if has_forfeit and series.awarded_winner is None:
            message = f"series {series_id} has forfeited games but no awarded_winner"
            issues.append(
                diagnostic(IssueCode.FORFEIT_WITHOUT_AWARD, SERIES.filename, line, message)
            )
    return issues


def _series_game_label(game: Game) -> str | None:
    if game.series_id is None or game.game_number is None:
        return None
    return f"{game.game_number} of series {game.series_id}"

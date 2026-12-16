"""Row-level rules for ``games.csv``: key format, grouping, status fields and teams."""

from dlns.registry.csvio import Row
from dlns.registry.enums import GameStatus
from dlns.registry.issues import Issue, IssueCode, diagnostic, error
from dlns.registry.loader import EVENTS, GAMES, SERIES
from dlns.registry.models import GAME_KEY_RE, Game
from dlns.registry.validation.context import Context

FILE = GAMES.filename

UNGROUPED_STATUSES = frozenset(
    {
        GameStatus.PENDING_API,
        GameStatus.ELIGIBLE_NO_SIDES,
        GameStatus.UNAVAILABLE,
        GameStatus.REJECTED,
    }
)
NEEDS_MATCH_ID = frozenset(
    {GameStatus.PENDING_API, GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES}
)


def expected_game_keys(game: Game) -> list[str]:
    """Keys a game may carry: ``<series_id>-g<n>`` and/or ``<event_id>-m<match_id>``.

    An ungrouped game attached to a series later keeps its ``-m`` key, so a grouped game
    with a match id accepts both forms.
    """
    keys = []
    if game.series_id is not None and game.game_number is not None:
        keys.append(f"{game.series_id}-g{game.game_number}")
    if game.match_id is not None:
        keys.append(f"{game.event_id}-m{game.match_id}")
    return keys


def check_game_rows(ctx: Context) -> list[Issue]:
    """Apply every row-level rule to every game."""
    issues: list[Issue] = []
    for row in ctx.registry.games:
        issues.extend(_check_row(ctx, row))
    return issues


def _check_row(ctx: Context, row: Row[Game]) -> list[Issue]:
    game, line = row.value, row.line
    if game.event_id not in ctx.events:
        if not ctx.is_missing(game.event_id, ctx.events, EVENTS.filename):
            return []
        message = f"event_id '{game.event_id}' is not in events.csv"
        return [error(IssueCode.UNKNOWN_REFERENCE, FILE, line, message)]
    if _is_renumbered(game):
        message = f"game_key '{game.game_key}' is kept, but game_number is now {game.game_number}"
        issues = [diagnostic(IssueCode.GAME_RENUMBERED, FILE, line, message)]
        key_problems: list[Problem] = []
    else:
        issues = []
        key_problems = _key_problems(game)
    messages = [
        *key_problems,
        *(_grouped_problems(ctx, game) if game.is_grouped else _ungrouped_problems(game)),
        *_status_problems(game),
    ]
    issues.extend(error(code, FILE, line, message) for code, message in messages)
    issues.extend(_team_issues(ctx, row))
    return issues


Problem = tuple[IssueCode, str]


def _is_renumbered(game: Game) -> bool:
    """Whether a game's number was corrected after its key was assigned.

    Keys never change once assigned, because other rows refer to them. A ``-g<n>`` key of the
    same series with another number is therefore allowed and only reported.
    """
    if not game.is_grouped or game.game_key in expected_game_keys(game):
        return False
    prefix, _, number = game.game_key.rpartition("-g")
    return prefix == game.series_id and number.isdigit()


def _key_problems(game: Game) -> list[Problem]:
    allowed = expected_game_keys(game)
    if game.game_key in allowed:
        return []
    match = GAME_KEY_RE.match(game.game_key)
    if allowed:
        hint = " or ".join(allowed)
    elif match and match["kind"] == "m":
        hint = "a key ending in -m<match_id>, which needs match_id"
    else:
        hint = "a key built from series_id and game_number"
    return [(IssueCode.BAD_GAME_KEY, f"game_key '{game.game_key}' should be {hint}")]


def _grouped_problems(ctx: Context, game: Game) -> list[Problem]:
    series = ctx.series.get(game.series_id or "")
    problems: list[Problem] = []
    if series is None:
        if ctx.is_missing(game.series_id or "", ctx.series, SERIES.filename):
            message = f"series_id '{game.series_id}' is not in series.csv"
            problems.append((IssueCode.UNKNOWN_REFERENCE, message))
    elif series.event_id != game.event_id:
        message = f"event_id '{game.event_id}' differs from the series' '{series.event_id}'"
        problems.append((IssueCode.UNKNOWN_REFERENCE, message))
    if game.game_number is None:
        problems.append((IssueCode.STATUS_FIELDS, "game_number is required in a series"))
    return problems


def _ungrouped_problems(game: Game) -> list[Problem]:
    problems: list[Problem] = []
    if game.game_number is not None:
        problems.append((IssueCode.UNGROUPED_GAME, "game_number needs a series_id"))
    if game.status not in UNGROUPED_STATUSES:
        allowed = ", ".join(sorted(UNGROUPED_STATUSES))
        message = f"a game without series_id cannot be {game.status} (allowed: {allowed})"
        problems.append((IssueCode.UNGROUPED_GAME, message))
    if game.match_id is None:
        message = "a game without series_id needs match_id (its key is built from it)"
        problems.append((IssueCode.UNGROUPED_GAME, message))
    if game.source_ref is None:
        message = "a game without series_id needs source_ref (where it was found)"
        problems.append((IssueCode.UNGROUPED_GAME, message))
    return problems


def _status_problems(game: Game) -> list[Problem]:
    status = game.status
    problems: list[str] = []
    if status in NEEDS_MATCH_ID and game.match_id is None:
        problems.append(f"status {status} needs match_id")
    if status is GameStatus.FORFEIT and game.match_id is not None:
        problems.append("status forfeit is for games never played: leave match_id blank")
    if status is GameStatus.ELIGIBLE and (game.amber_team is None or game.sapphire_team is None):
        problems.append("status eligible needs amber_team and sapphire_team")
    if status is GameStatus.REJECTED and game.note is None:
        problems.append("status rejected needs a note giving the reason")
    return [(IssueCode.STATUS_FIELDS, message) for message in problems]


def _team_issues(ctx: Context, row: Row[Game]) -> list[Issue]:
    game, line = row.value, row.line
    sides = {"amber_team": game.amber_team, "sapphire_team": game.sapphire_team}
    if (game.amber_team is None) != (game.sapphire_team is None):
        message = "fill in both amber_team and sapphire_team, or neither"
        return [error(IssueCode.STATUS_FIELDS, FILE, line, message)]
    issues = [
        issue
        for column, value in sides.items()
        if value is not None
        and (issue := ctx.team_issue(value, game.event_id, FILE, line, column)) is not None
    ]
    if game.amber_team is not None and game.amber_team == game.sapphire_team:
        message = "amber_team and sapphire_team are the same team"
        issues.append(error(IssueCode.SAME_TEAM_TWICE, FILE, line, message))
    series = ctx.series.get(game.series_id or "")
    if series is not None:
        playing = {series.team_a, series.team_b}
        for column, value in sides.items():
            if value is not None and value not in playing:
                message = f"{column} '{value}' is not one of the series teams"
                issues.append(error(IssueCode.TEAM_NOT_IN_SERIES, FILE, line, message))
    return issues

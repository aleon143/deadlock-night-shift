"""Retry bookkeeping for API fetches (plan §10, "Fetch state").

Pure functions: the current time is always passed in, so tests control the clock.
A game is attempted at most once per ISO week (UTC). After four consecutive failed
weeks it becomes ``unavailable``; a manual reset puts it back to ``pending_api``.
Weeks without a run do not break a failure streak: the count is of failed attempts since
the last success, and attempts are at most weekly.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from dlns.registry.enums import GameStatus
from dlns.registry.models import FetchState, Game, default_fetch_state

FAILED_WEEKS_LIMIT = 4
FETCH_RESULT_STATUSES = frozenset(
    {GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES, GameStatus.REJECTED}
)

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """The real clock; pass another :data:`Clock` in tests."""
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Fetched:
    """The API served the match; enrichment decided the game's new status."""

    status: GameStatus

    def __post_init__(self) -> None:
        if self.status not in FETCH_RESULT_STATUSES:
            raise ValueError(
                f"a fetched game becomes eligible, eligible_no_sides or rejected, not {self.status}"
            )


@dataclass(frozen=True, slots=True)
class FetchFailed:
    """The API did not serve the match (not stored yet, HTTP error, ...)."""

    error: str


Outcome = Fetched | FetchFailed


@dataclass(frozen=True, slots=True)
class AttemptResult:
    """Fetch state to write back, and the game status to record in games.csv."""

    state: FetchState
    status: GameStatus


def iso_week(moment: datetime) -> str:
    """ISO week of ``moment`` in UTC, e.g. ``2026-W50``."""
    year, week, _ = _as_utc(moment).isocalendar()
    return f"{year}-W{week:02d}"


def next_week_start(moment: datetime) -> datetime:
    """Monday 00:00 UTC of the ISO week after ``moment``: the next time a retry is allowed."""
    utc = _as_utc(moment)
    monday = utc.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=utc.weekday())
    return monday + timedelta(weeks=1)


def is_due(state: FetchState, now: datetime) -> bool:
    """True if the game was not attempted in ``now``'s ISO week and no later retry is set."""
    if state.next_retry_utc is not None and _as_utc(now) < state.next_retry_utc:
        return False
    return state.last_attempt_week != iso_week(now)


def due_games(games: Iterable[Game], states: Mapping[str, FetchState], now: datetime) -> list[str]:
    """Keys of ``pending_api`` games that may be attempted at ``now``."""
    return [
        game.game_key
        for game in games
        if game.status is GameStatus.PENDING_API
        and is_due(states.get(game.game_key) or default_fetch_state(game.game_key), now)
    ]


def record_attempt(state: FetchState, outcome: Outcome, now: datetime) -> AttemptResult:
    """Apply one attempt's outcome. Raises ``ValueError`` if the game is not due."""
    if not is_due(state, now):
        if state.last_attempt_week == iso_week(now):
            raise ValueError(f"{state.game_key} was already attempted in {iso_week(now)}")
        raise ValueError(f"{state.game_key} must not be retried before {state.next_retry_utc}")
    attempted: dict[str, object] = {
        "attempts": state.attempts + 1,
        "last_attempt_week": iso_week(now),
    }
    if isinstance(outcome, Fetched):
        update: dict[str, object] = {
            "consecutive_failed_weeks": 0,
            "next_retry_utc": None,
            "last_error": None,
        }
        return AttemptResult(state.model_copy(update=attempted | update), outcome.status)
    failures = state.consecutive_failed_weeks + 1
    gave_up = failures >= FAILED_WEEKS_LIMIT
    failed: dict[str, object] = {
        "consecutive_failed_weeks": failures,
        "next_retry_utc": None if gave_up else next_week_start(now),
        "last_error": outcome.error,
    }
    status = GameStatus.UNAVAILABLE if gave_up else GameStatus.PENDING_API
    return AttemptResult(state.model_copy(update=attempted | failed), status)


def manual_reset(state: FetchState) -> AttemptResult:
    """Give an ``unavailable`` game a fresh start: attemptable now, failure count cleared.

    ``attempts`` and ``last_error`` are kept as history.
    """
    update = {"consecutive_failed_weeks": 0, "last_attempt_week": None, "next_retry_utc": None}
    return AttemptResult(state.model_copy(update=update), GameStatus.PENDING_API)


def _as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("use a timezone-aware datetime")
    return moment.astimezone(UTC)

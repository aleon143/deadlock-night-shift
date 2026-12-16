"""Fetch-state rules of plan §10, with a fake clock."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from dlns.registry.enums import GameStatus
from dlns.registry.fetch_state import (
    Fetched,
    FetchFailed,
    due_games,
    is_due,
    iso_week,
    manual_reset,
    next_week_start,
    record_attempt,
)
from dlns.registry.models import FetchState, Game, default_fetch_state

THURSDAY = datetime(2026, 12, 17, 6, 0, tzinfo=UTC)  # ISO 2026-W51, weekly sync time
KEY = "shift06-apac-finals-g1"


def week(n: int) -> datetime:
    """The weekly run ``n`` weeks after THURSDAY."""
    return THURSDAY + timedelta(weeks=n)


def test_iso_week_and_next_retry() -> None:
    assert iso_week(THURSDAY) == "2026-W51"
    assert iso_week(datetime(2027, 1, 1, tzinfo=UTC)) == "2026-W53"
    assert next_week_start(THURSDAY) == datetime(2026, 12, 21, tzinfo=UTC)


def test_iso_week_uses_utc() -> None:
    sunday_night_in_new_york = datetime(2026, 12, 20, 22, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert iso_week(sunday_night_in_new_york) == "2026-W52"  # already Monday in UTC


def test_naive_time_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        iso_week(datetime(2026, 12, 17))


def test_same_week_twice_attempts_once() -> None:
    first = record_attempt(default_fetch_state(KEY), FetchFailed("HTTP 404"), THURSDAY)
    later_same_week = THURSDAY + timedelta(days=3)
    assert not is_due(first.state, later_same_week)
    with pytest.raises(ValueError, match="already attempted"):
        record_attempt(first.state, FetchFailed("HTTP 404"), later_same_week)
    assert first.state.attempts == 1
    assert first.status is GameStatus.PENDING_API
    assert first.state.next_retry_utc == datetime(2026, 12, 21, tzinfo=UTC)


def test_four_failed_weeks_make_the_game_unavailable() -> None:
    state = default_fetch_state(KEY)
    statuses = []
    for n in range(4):
        result = record_attempt(state, FetchFailed(f"HTTP 404 week {n}"), week(n))
        state = result.state
        statuses.append(result.status)
    assert statuses == [GameStatus.PENDING_API] * 3 + [GameStatus.UNAVAILABLE]
    assert (state.attempts, state.consecutive_failed_weeks) == (4, 4)
    assert state.last_error == "HTTP 404 week 3"
    assert state.next_retry_utc is None


def test_recovery_in_week_three() -> None:
    state = default_fetch_state(KEY)
    for n in range(2):
        state = record_attempt(state, FetchFailed("not stored yet"), week(n)).state
    result = record_attempt(state, Fetched(GameStatus.ELIGIBLE), week(2))
    assert result.status is GameStatus.ELIGIBLE
    assert result.state == FetchState(
        game_key=KEY, attempts=3, consecutive_failed_weeks=0, last_attempt_week=iso_week(week(2))
    )


def test_manual_reset_returns_to_pending() -> None:
    state = default_fetch_state(KEY)
    for n in range(4):
        state = record_attempt(state, FetchFailed("gone"), week(n)).state
    reset = manual_reset(state)
    assert reset.status is GameStatus.PENDING_API
    assert (reset.state.attempts, reset.state.consecutive_failed_weeks) == (4, 0)
    assert reset.state.last_error == "gone"
    assert is_due(reset.state, week(3))


def test_fetched_status_must_come_from_enrichment() -> None:
    with pytest.raises(ValueError, match="eligible"):
        Fetched(GameStatus.PENDING_API)


def test_due_games_selects_pending_games_not_tried_this_week() -> None:
    def game(key: str, status: str) -> Game:
        return Game.model_validate(
            {
                "game_key": key,
                "event_id": "e",
                "match_id": int(key[3:]),
                "status": status,
                "source": "manual",
                "source_ref": "x",
            }
        )

    games = [game("e-m1", "pending_api"), game("e-m2", "pending_api"), game("e-m3", "eligible")]
    tried = record_attempt(default_fetch_state("e-m2"), FetchFailed("x"), THURSDAY).state
    assert due_games(games, {"e-m2": tried}, THURSDAY) == ["e-m1"]
    assert due_games(games, {"e-m2": tried}, week(1)) == ["e-m1", "e-m2"]


def test_a_later_retry_time_is_respected() -> None:
    """A deferral past the next ISO week holds until that moment, then the game is due."""
    retry = THURSDAY + timedelta(weeks=2)
    state = default_fetch_state("e-m1").model_copy(
        update={"last_attempt_week": "2026-W01", "next_retry_utc": retry}
    )
    assert not is_due(state, retry - timedelta(seconds=1))
    assert is_due(state, retry)
    with pytest.raises(ValueError, match="must not be retried before"):
        record_attempt(state, FetchFailed("x"), THURSDAY)

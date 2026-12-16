"""Single-row parsing: types, blanks, placeholders, UTC timestamps, CSV round trip."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from dlns.registry.csvio import read_table, write_table
from dlns.registry.enums import GameStatus, SeriesFormat
from dlns.registry.loader import EVENTS, FETCH_STATE, GAMES, PATCHES
from dlns.registry.models import Event, FetchState, Game, Patch

GAME = {
    "game_key": "ev-m123",
    "event_id": "ev",
    "match_id": "123",
    "status": "pending_api",
    "source": "manual",
    "source_ref": "VOD",
}


def test_blank_cells_mean_no_value() -> None:
    game = Game.model_validate(GAME | {"series_id": "", "amber_team": "  ", "note": ""})
    assert game.series_id is None
    assert game.amber_team is None
    assert game.match_id == 123
    assert game.status is GameStatus.PENDING_API


@pytest.mark.parametrize("placeholder", ["-791232009000", "0"])
def test_placeholder_match_ids_are_refused(placeholder: str) -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        Game.model_validate(GAME | {"match_id": placeholder})


def test_event_regions_split_on_semicolons() -> None:
    event = Event.model_validate(
        {
            "event_id": "w1",
            "name": "Week 1",
            "kind": "week",
            "regions": "NA; EU",
            "start_date": "2025-08-14",
        }
    )
    assert event.regions == ("NA", "EU")
    assert event.start_date == date(2025, 8, 14)


def test_event_end_before_start_is_refused() -> None:
    with pytest.raises(ValidationError, match="end_date is before start_date"):
        Event.model_validate(
            {
                "event_id": "w1",
                "name": "W",
                "kind": "week",
                "start_date": "2025-08-14",
                "end_date": "2025-08-13",
            }
        )


PATCH = {"patch_id": "p1", "label": "Update", "is_gameplay": "true"}


@pytest.mark.parametrize("stamp", ["2026-12-11T20:30:00Z", "2026-12-11T20:30:00+00:00"])
def test_patch_time_accepts_utc(stamp: str) -> None:
    patch = Patch.model_validate(PATCH | {"effective_utc": stamp})
    assert patch.effective_utc == datetime(2026, 12, 11, 20, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("stamp", "reason"),
    [
        ("2026-12-11", "timezone"),
        ("2026-12-11T20:30:00", "timezone"),
        ("2026-12-11T20:30:00+02:00", "UTC"),
    ],
)
def test_patch_time_must_be_a_utc_timestamp(stamp: str, reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        Patch.model_validate(PATCH | {"effective_utc": stamp})


def test_fetch_state_failures_cannot_exceed_attempts() -> None:
    with pytest.raises(ValidationError, match="larger than attempts"):
        FetchState.model_validate(
            {"game_key": "ev-m1", "attempts": "1", "consecutive_failed_weeks": "2"}
        )


def test_fetch_state_week_format() -> None:
    with pytest.raises(ValidationError, match="last_attempt_week"):
        FetchState.model_validate({"game_key": "ev-m1", "last_attempt_week": "2026-50"})


def test_series_format_win_conditions() -> None:
    assert [f.wins_needed for f in SeriesFormat] == [1, 2, 3, None]
    assert [f.max_games for f in SeriesFormat] == [1, 3, 5, None]


def test_tables_round_trip(tmp_path: Path) -> None:
    events = [
        Event.model_validate(
            {
                "event_id": "w1",
                "name": "Week 1, NA",
                "kind": "week",
                "regions": "NA;EU",
                "start_date": "2025-08-14",
            }
        )
    ]
    games = [Game.model_validate(GAME)]
    patches = [Patch.model_validate(PATCH | {"effective_utc": "2026-12-11T20:30:00Z"})]
    states = [
        FetchState.model_validate({"game_key": "ev-m123", "next_retry_utc": "2026-12-14T00:00:00Z"})
    ]
    for spec, records in (
        (EVENTS, events),
        (GAMES, games),
        (PATCHES, patches),
        (FETCH_STATE, states),
    ):
        write_table(tmp_path, spec, records)  # type: ignore[arg-type]
        rows, issues = read_table(tmp_path, spec)  # type: ignore[arg-type]
        assert issues == []
        assert [row.value for row in rows] == records
        assert [row.line for row in rows] == [2]
    assert "NA;EU" in (tmp_path / "events.csv").read_text()
    assert not list(tmp_path.glob("*.tmp"))

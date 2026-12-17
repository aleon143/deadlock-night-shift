"""Series result rule of plan §11."""

import pytest
from pydantic import ValidationError

from dlns.domain.sides import Side
from dlns.registry.models import Game, Series
from dlns.registry.series_result import (
    ResultBasis,
    eligible_game_winners,
    missing_game_numbers,
    series_result,
)

A, B = "floormen", "cloud9"


def make_series(fmt: str = "bo3", status: str = "completed", awarded: str = "") -> Series:
    return Series.model_validate(
        {
            "series_id": "s",
            "event_id": "e",
            "stage": "finals",
            "team_a": A,
            "team_b": B,
            "format": fmt,
            "status": status,
            "awarded_winner": awarded,
        }
    )


def test_forfeit_uses_awarded_winner() -> None:
    result = series_result(make_series(awarded=B), [], [])
    assert (result.winner, result.basis) == (B, ResultBasis.AWARDED)


def test_awarded_winner_beats_game_count() -> None:
    result = series_result(make_series(awarded=B, status="in_progress"), [A, A], [])
    assert result.winner == B


@pytest.mark.parametrize(
    ("fmt", "winners", "expected"),
    [
        ("bo1", [A], A),
        ("bo3", [A, B, A], A),
        ("bo3", [B, B], B),
        ("bo5", [A, B, B, A, B], B),
        ("bo5", [A, A, A], A),
    ],
)
def test_inferred_when_completed_and_win_condition_met(
    fmt: str, winners: list[str], expected: str
) -> None:
    result = series_result(make_series(fmt), winners, [])
    assert (result.winner, result.basis) == (expected, ResultBasis.INFERRED)


@pytest.mark.parametrize("status", ["scheduled", "in_progress", "unresolved"])
def test_partial_series_is_unresolved(status: str) -> None:
    result = series_result(make_series(status=status), [A, A], [])
    assert (result.winner, result.basis) == (None, ResultBasis.UNRESOLVED)
    assert status in result.reason


def test_missing_deciding_game_is_unresolved() -> None:
    """Week 57 pattern: 1-1 in eligible games, the deciding game has no data."""
    result = series_result(make_series("bo3"), [A, B], [])
    assert result.basis is ResultBasis.UNRESOLVED
    assert "1-1" in result.reason


def test_more_wins_is_not_enough_below_the_win_condition() -> None:
    assert series_result(make_series("bo5"), [A, A, B], []).basis is ResultBasis.UNRESOLVED


def test_unknown_format_that_fits_no_format_is_unresolved() -> None:
    # 3-0 is not a finished bo3 (it ends at 2 wins) nor a bo1.
    result = series_result(make_series("unknown"), [A, A, A], [])
    assert result.basis is ResultBasis.UNRESOLVED
    assert result.reason == "format is unknown and cannot be inferred from the games"


@pytest.mark.parametrize(
    ("winners", "expected"),
    [([A, A], ("bo3", A)), ([B, A, B], ("bo3", B)), ([A], ("bo1", A))],
)
def test_unknown_format_is_inferred_from_the_games(
    winners: list[str], expected: tuple[str, str]
) -> None:
    # Owner decision 2026-12-17: 2 wins in at most 3 games is a bo3, a single game a bo1.
    fmt, winner = expected
    result = series_result(make_series("unknown"), winners, [])
    assert (result.winner, result.basis) == (winner, ResultBasis.INFERRED)
    assert f"format {fmt} inferred from the games" in result.reason


@pytest.mark.parametrize("winners", [[A, B], [], [A, B, A, B]])
def test_unknown_format_with_no_clear_winner_stays_unresolved(winners: list[str]) -> None:
    assert series_result(make_series("unknown"), winners, []).basis is ResultBasis.UNRESOLVED


def test_unknown_format_inference_needs_a_completed_series() -> None:
    result = series_result(make_series("unknown", status="in_progress"), [A, A], [])
    assert result.basis is ResultBasis.UNRESOLVED


def test_both_teams_reaching_the_condition_is_unresolved() -> None:
    assert series_result(make_series("bo1"), [A, B], []).basis is ResultBasis.UNRESOLVED


def test_winner_outside_the_series_is_unresolved() -> None:
    assert series_result(make_series("bo1"), ["pkp"], []).basis is ResultBasis.UNRESOLVED


def game(n: int, match_id: int | None, status: str) -> Game:
    return Game.model_validate(
        {
            "game_key": f"s-g{n}",
            "event_id": "e",
            "series_id": "s",
            "game_number": n,
            "match_id": match_id,
            "amber_team": A,
            "sapphire_team": B,
            "status": status,
            "source": "manual",
        }
    )


def test_winners_come_from_eligible_games_only() -> None:
    games = [game(1, 11, "eligible"), game(2, 22, "eligible"), game(3, 33, "pending_api")]
    games.append(game(4, None, "forfeit"))
    sides = {11: Side.SAPPHIRE, 22: Side.AMBER, 33: Side.AMBER}
    assert eligible_game_winners(games, sides) == [B, A]


def test_numbering_gap_is_unresolved_even_when_a_team_has_enough_wins() -> None:
    """Games 1 and 3 of a bo3, both won by one team: game 2 is unknown (plan §10)."""
    games = [game(1, 11, "eligible"), game(3, 33, "eligible")]
    winners = eligible_game_winners(games, {11: Side.AMBER, 33: Side.AMBER})
    missing = missing_game_numbers(games)
    assert (winners, missing) == ([A, A], [2])
    result = series_result(make_series("bo3"), winners, missing)
    assert (result.basis, result.reason) == (ResultBasis.UNRESOLVED, "no row for game 2")
    assert series_result(make_series(awarded=A), winners, missing).winner == A


def test_a_pasted_match_id_is_not_a_game_number() -> None:
    with pytest.raises(ValidationError, match="less than or equal to 99"):
        game(152324662, 11, "eligible")

"""Series result rule (plan §11).

``awarded_winner`` if set; otherwise a winner is inferred only when the series is
``completed``, its game numbering has no gaps, and exactly one team reached the format's win
condition from eligible games; otherwise the series is unresolved and left out of records and
standings.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from dlns.domain.sides import Side
from dlns.registry.enums import GameStatus, SeriesStatus
from dlns.registry.models import Game, Series


class ResultBasis(StrEnum):
    """How a series result was reached."""

    AWARDED = "awarded"
    INFERRED = "inferred"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class SeriesResult:
    """Winner (a team id) or ``None``, how it was decided, and why in plain words."""

    winner: str | None
    basis: ResultBasis
    reason: str


def missing_game_numbers(games: Iterable[Game]) -> list[int]:
    """Numbers skipped by one series' games, e.g. ``[2]`` when only games 1 and 3 are known."""
    numbers = {game.game_number for game in games if game.game_number is not None}
    return sorted(set(range(1, max(numbers, default=0) + 1)) - numbers)


def series_result(
    series: Series, game_winners: Iterable[str], missing_games: Collection[int]
) -> SeriesResult:
    """Decide ``series``.

    ``game_winners`` holds the winning team id of each eligible game
    (:func:`eligible_game_winners`); ``missing_games`` the gaps in the numbering
    (:func:`missing_game_numbers`).
    """
    if series.awarded_winner is not None:
        return SeriesResult(series.awarded_winner, ResultBasis.AWARDED, "official result")
    if series.status is not SeriesStatus.COMPLETED:
        return _unresolved(f"series is {series.status}, not completed")
    if missing_games:
        listed = ", ".join(str(n) for n in sorted(missing_games))
        return _unresolved(f"no row for game {listed}")
    winners = list(game_winners)
    needed = series.format.wins_needed
    inferred_format = ""
    if needed is None:
        # Owner decision 2026-12-17: an unknown format is inferred from the eligible games.
        # A team with 2 wins in at most 3 games played a bo3; a single game is a bo1.
        needed, inferred_format = _infer_wins_needed(winners)
        if needed is None:
            return _unresolved("format is unknown and cannot be inferred from the games")
    wins = Counter(winners)
    strangers = set(wins) - {series.team_a, series.team_b}
    if strangers:
        return _unresolved(f"games won by teams outside the series: {sorted(strangers)}")
    reached = [team for team in (series.team_a, series.team_b) if wins[team] >= needed]
    if len(reached) != 1:
        score = f"{wins[series.team_a]}-{wins[series.team_b]}"
        return _unresolved(f"no single team reached {needed} wins ({score} in eligible games)")
    winner = reached[0]
    reason = f"{winner} reached {needed} wins"
    if inferred_format:
        reason += f" (format {inferred_format} inferred from the games)"
    return SeriesResult(winner, ResultBasis.INFERRED, reason)


def _infer_wins_needed(winners: list[str]) -> tuple[int | None, str]:
    """Wins needed for a series whose format no source states, from its eligible game winners."""
    wins = Counter(winners)
    if len(winners) <= 3 and sorted(wins.values(), reverse=True)[:1] == [2]:
        return 2, "bo3"
    if len(winners) == 1:
        return 1, "bo1"
    return None, ""


def eligible_game_winners(games: Iterable[Game], winning_side: Mapping[int, Side]) -> list[str]:
    """Winning team ids of ``eligible`` games, given each match's winning side from the API."""
    winners = []
    for game in games:
        side = winning_side.get(game.match_id) if game.match_id is not None else None
        if game.status is not GameStatus.ELIGIBLE or side is None:
            continue
        team = game.team_on(side)
        if team is not None:
            winners.append(team)
    return winners


def _unresolved(reason: str) -> SeriesResult:
    return SeriesResult(None, ResultBasis.UNRESOLVED, reason)

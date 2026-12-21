"""Comebacks and throws: the win probability read against the result.

A comeback and a throw are one match seen from its two sides: when the winner's chance fell to
4 %, the loser's had reached 96 %. Records rank matches by the losing team's highest chance
(``biggest_comeback``, naming both teams); team pages count each team's comebacks and throws.

Chances are each side's own, in whole percent, from the same rounding the match page shows:
amber's chance rounded once, sapphire's is ``100 - amber`` (so the two always add up to 100).
The 0:00 prior (50 %) is a point, so a side's lowest chance is at most 50 and its highest at
least 50. Only eligible games count: they are the ones whose sides and teams are known.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from dlns.export.common import JsonObject
from dlns.export.winprob import DIGITS
from dlns.winprob.moments import Point

#: A win after the team's chance fell to this or lower is a comeback (whole percent) [A, tune].
COMEBACK_MAX_CHANCE = 25
#: A loss after the team's chance rose to this or higher is a throw (whole percent) [A, tune].
THROW_MIN_CHANCE = 75

SIDES = ("amber", "sapphire")


def amber_percent(p_amber: float) -> int:
    """Amber's chance in whole percent, as the match page shows it.

    The page rounds the exported probability (:data:`~dlns.export.winprob.DIGITS` decimals),
    halves up, so the export's rounding comes first: 0.79495 -> 0.795 -> 80, not 79.
    """
    return int(round(p_amber, DIGITS) * 100 + 0.5)


@dataclass(frozen=True)
class Range:
    """A side's lowest and highest chance over a match, whole percent."""

    low: int
    high: int


def side_ranges(points: Iterable[Point]) -> dict[str, Range]:
    """Each side's lowest and highest chance over the series."""
    amber = [amber_percent(p.p_amber) for p in points]
    if not amber:
        raise ValueError("a series has at least its 0:00 point")
    return {
        "amber": Range(min(amber), max(amber)),
        "sapphire": Range(100 - max(amber), 100 - min(amber)),
    }


@dataclass(frozen=True)
class TeamGame:
    """One eligible game from a team's side: the team facts row's keys this module reads."""

    match_id: int
    side: str
    won: bool
    team_id: str
    opponent_team_id: str


def team_games(team_rows: Iterable[Mapping[str, object]]) -> list[TeamGame]:
    """Eligible team facts rows as :class:`TeamGame`."""
    return [
        TeamGame(
            match_id=int(str(row["match_id"])),
            side=str(row["side"]),
            won=bool(row["wins"]),
            team_id=str(row["team_id"]),
            opponent_team_id=str(row["opponent_team_id"]),
        )
        for row in team_rows
        if row["status"] == "eligible"
    ]


def match_comebacks(
    series: Mapping[int, tuple[Point, ...]], games: Iterable[TeamGame]
) -> list[JsonObject]:
    """Per match with a series and a known winner: the loser's highest chance and both teams.

    ``came_back`` and ``threw`` are team ids here; the page swaps in team refs. By match id.
    """
    winners = {g.match_id: g for g in games if g.won}
    out: list[JsonObject] = []
    for match_id in sorted(winners):
        points = series.get(match_id)
        if points is None:
            continue
        winner = winners[match_id]
        loser_side = SIDES[1 - SIDES.index(winner.side)]
        out.append(
            {
                "match_id": match_id,
                "value": side_ranges(points)[loser_side].high,
                "came_back": winner.team_id,
                "threw": winner.opponent_team_id,
            }
        )
    return out


def team_summary(
    series: Mapping[int, tuple[Point, ...]],
    games: Iterable[TeamGame],
    opponent: Callable[[str], JsonObject],
) -> JsonObject:
    """One team's ``comebacks_and_throws`` block over its eligible games with a series."""
    counted = 0
    comebacks = 0
    throws = 0
    best: tuple[int, int, str] | None = None  # (chance, match_id, opponent) of the lowest win
    worst: tuple[int, int, str] | None = None  # (-chance, match_id, opponent) of the highest loss
    for game in sorted(games, key=lambda g: g.match_id):
        points = series.get(game.match_id)
        if points is None:
            continue
        counted += 1
        own = side_ranges(points)[game.side]
        if game.won:
            comebacks += own.low <= COMEBACK_MAX_CHANCE
            candidate = (own.low, game.match_id, game.opponent_team_id)
            best = candidate if best is None or candidate < best else best
        else:
            throws += own.high >= THROW_MIN_CHANCE
            candidate = (-own.high, game.match_id, game.opponent_team_id)
            worst = candidate if worst is None or candidate < worst else worst
    return {
        "games": counted,
        "comebacks": comebacks,
        "throws": throws,
        "biggest_comeback": None
        if best is None
        else {"match_id": best[1], "chance": best[0], "opponent": opponent(best[2])},
        "biggest_throw": None
        if worst is None
        else {"match_id": worst[1], "chance": -worst[0], "opponent": opponent(worst[2])},
    }

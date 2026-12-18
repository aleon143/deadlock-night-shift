"""``pages/ratings.json``: team Elo ratings (plan section 11, F16). Illustrative, not predictive.

Every ``eligible`` game (the team facts: both teams and sides known) is replayed once, in
``start_time`` order with ties broken by match id. A team enters at :data:`INITIAL_RATING` on its
first game. After each game both teams move by ``K_FACTOR * (result - expected)``, where
``expected = 1 / (1 + 10 ** ((opponent - rating) / 400))`` and the result is 1 for a win and 0
for a loss; there is no margin of victory, so the two changes always cancel. The replay keeps
full precision; the payload rounds every rating to :data:`DIGITS` decimals.

``eligible_no_sides`` games never count: they have no team identity.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from dlns.export.common import JsonObject, payload_base
from dlns.export.context import PageContext

#: Rating of a team before its first game.
INITIAL_RATING = 1500
#: Largest change one game can make.
K_FACTOR = 32
#: Decimals kept in the payload.
DIGITS = 2


def expected_score(rating: float, opponent: float) -> float:
    """Elo's expected score of a team rated ``rating`` against one rated ``opponent``."""
    return 1.0 / (1.0 + float(10.0 ** ((opponent - rating) / 400.0)))


def updated(rating: float, opponent: float, won: bool) -> float:
    """The team's rating after one game against ``opponent`` (both ratings taken before it)."""
    return rating + K_FACTOR * ((1.0 if won else 0.0) - expected_score(rating, opponent))


@dataclass(frozen=True)
class RatedGame:
    """One eligible game: who won, who lost, when and where."""

    match_id: int
    start_time: str
    winner: str
    loser: str
    event_id: str
    series_id: str | None


@dataclass(frozen=True)
class Step:
    """One game from one team's point of view, at full precision."""

    game: RatedGame
    opponent: str
    won: bool
    before: float
    after: float
    opponent_before: float


def rated_games(team_rows: Iterable[JsonObject], start_time: dict[int, str]) -> list[RatedGame]:
    """The eligible games of the team facts (two rows per match, one of them won).

    Raises:
        ValueError: a match without exactly two team rows and one winner.
    """
    by_match: dict[int, list[JsonObject]] = defaultdict(list)
    for row in team_rows:
        by_match[row["match_id"]].append(row)
    games = []
    for match_id, rows in by_match.items():
        winners = [r for r in rows if r["wins"] == 1]
        losers = [r for r in rows if r["wins"] == 0]
        if len(rows) != 2 or len(winners) != 1 or len(losers) != 1:
            raise ValueError(f"match {match_id}: expected one winning and one losing team row")
        win = winners[0]
        games.append(
            RatedGame(
                match_id=match_id,
                start_time=start_time[match_id],
                winner=win["team_id"],
                loser=losers[0]["team_id"],
                event_id=win["event_id"],
                series_id=win["series_id"],
            )
        )
    return games


def replay(games: Sequence[RatedGame]) -> dict[str, list[Step]]:
    """Every team's steps, oldest first, replaying ``games`` in (start time, match id) order."""
    rating: dict[str, float] = {}
    steps: dict[str, list[Step]] = defaultdict(list)
    for game in sorted(games, key=lambda g: (g.start_time, g.match_id)):
        w = rating.get(game.winner, float(INITIAL_RATING))
        lo = rating.get(game.loser, float(INITIAL_RATING))
        rating[game.winner] = updated(w, lo, won=True)
        rating[game.loser] = updated(lo, w, won=False)
        steps[game.winner].append(Step(game, game.loser, True, w, rating[game.winner], lo))
        steps[game.loser].append(Step(game, game.winner, False, lo, rating[game.loser], w))
    return dict(steps)


def _round(value: float) -> float:
    return round(value, DIGITS)


def ratings_page(ctx: PageContext, generated_at: str) -> JsonObject:
    """The ratings payload: every team with an eligible game, highest rating first."""
    games = rated_games(ctx.facts.team, ctx.start_time)
    teams = []
    for team_id, steps in replay(games).items():
        last = steps[-1]
        teams.append(
            {
                "team": ctx.refs.team(team_id),
                "rating": _round(last.after),
                "games": len(steps),
                "wins": sum(s.won for s in steps),
                "peak": _round(max([float(INITIAL_RATING), *(s.after for s in steps)])),
                "last_change": _round(_round(last.after) - _round(last.before)),
                "last_played": last.game.start_time,
                "history": [_step_json(ctx, s) for s in steps],
            }
        )
    rank_teams(teams)
    return payload_base("ratings", generated_at) | {
        "method": {"initial_rating": INITIAL_RATING, "k_factor": K_FACTOR, "games": len(games)},
        "teams": teams,
    }


def rank_teams(teams: list[JsonObject]) -> None:
    """Sort ``teams`` by rating (highest first, then team id) and set competition ranks.

    Equal (rounded) ratings share a rank, and the next rank skips: 1, 1, 3.
    """
    teams.sort(key=lambda t: (-t["rating"], t["team"]["team_id"]))
    for team in teams:
        team["rank"] = 1 + sum(other["rating"] > team["rating"] for other in teams)


def _step_json(ctx: PageContext, step: Step) -> JsonObject:
    game = step.game
    return {
        "match_id": game.match_id,
        "start_time": game.start_time,
        "event": ctx.refs.event(game.event_id),
        "series_id": game.series_id,
        "opponent": ctx.refs.team(step.opponent),
        "won": step.won,
        "before": _round(step.before),
        "after": _round(step.after),
        "opponent_before": _round(step.opponent_before),
    }

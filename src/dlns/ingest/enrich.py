"""Enrichment: the second validation stage, run on a served payload (plan §9 and §10).

Structural validation only sees the registry; this stage checks the match itself. A game is
kept only if its match is a 12-player Normal private lobby; anything else is ``rejected`` with
the reason, so the row and its explanation stay visible. A passing game becomes ``eligible``
when the registry names both teams and ``eligible_no_sides`` otherwise.

The side check compares each roster with the accounts its team fielded in earlier archived
games. A likely amber/sapphire swap in the registry is only flagged: deciding which side a
team played needs a person and a VOD, not a heuristic.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from dlns.api import MatchInfo
from dlns.domain.sides import Side, side_of_team
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game

PLAYERS_PER_MATCH = 12
PRIVATE_LOBBY_MATCH_MODE = 2
NORMAL_GAME_MODE = 1

# Names of the API's numeric codes, for readable rejection reasons. Source: the deadlock-api
# data lake column types (``match_mode`` and ``game_mode`` enums), checked 2026-12-15.
MATCH_MODE_NAMES = {
    0: "Invalid",
    1: "Unranked",
    2: "PrivateLobby",
    3: "CoopBot",
    4: "Ranked",
    5: "ServerTest",
    6: "Tutorial",
    7: "HeroLabs",
    8: "NewPlayerPlacement",
}
GAME_MODE_NAMES = {
    0: "Invalid",
    1: "Normal",
    2: "OneVsOneTest",
    3: "Sandbox",
    4: "StreetBrawl",
    5: "ExploreNYC",
}

ROSTER_LOOKBACK = 3
"""Earlier appearances of a team pooled as its known roster; few, because rosters change."""


def rejection_reason(game: Game, match: MatchInfo) -> str | None:
    """Why ``match`` cannot count as ``game``, or ``None`` if it passes every check."""
    problems = []
    if match.match_id != game.match_id:
        problems.append(f"API returned match {match.match_id} for match_id {game.match_id}")
    if match.match_mode != PRIVATE_LOBBY_MATCH_MODE:
        problems.append(f"match mode is {_named(match.match_mode, MATCH_MODE_NAMES)}")
    if match.game_mode != NORMAL_GAME_MODE:
        problems.append(f"game mode is {_named(match.game_mode, GAME_MODE_NAMES)}")
    if len(match.players) != PLAYERS_PER_MATCH:
        problems.append(f"{len(match.players)} players, not {PLAYERS_PER_MATCH}")
    if not problems:
        return None
    return "not a 12-player Normal private lobby: " + "; ".join(problems)


def _named(code: int, names: dict[int, str]) -> str:
    return f"{names.get(code, 'unknown')} ({code})"


@dataclass(frozen=True, slots=True)
class Lineup:
    """Who played on which side of one match: all the side check needs from a payload.

    Kept instead of the parsed payload so the history of hundreds of matches fits in memory.
    """

    match_id: int
    start_time: int
    amber: frozenset[int]
    sapphire: frozenset[int]

    @classmethod
    def of(cls, match: MatchInfo) -> Lineup:
        """The lineup of a parsed match."""
        sides: dict[Side, set[int]] = {Side.AMBER: set(), Side.SAPPHIRE: set()}
        for player in match.players:
            sides[side_of_team(player.team)].add(player.account_id)
        return cls(
            match.match_id,
            match.start_time,
            frozenset(sides[Side.AMBER]),
            frozenset(sides[Side.SAPPHIRE]),
        )

    def on(self, side: Side) -> frozenset[int]:
        """Account ids that played ``side``."""
        return self.amber if side is Side.AMBER else self.sapphire


LineupLoader = Callable[[int], Lineup | None]
"""Lineup of an archived match id, or ``None`` if it is not archived or not a valid match."""


class RosterHistory:
    """Where each team's earlier lineups come from, loaded lazily and remembered.

    ``games`` are the candidate appearances: games naming both teams. Only matches the loader
    can provide count, so unarchived or rejected matches never shape a team's roster.
    """

    def __init__(self, games: Iterable[Game], load: LineupLoader) -> None:
        self._appearances: dict[str, list[tuple[Game, Side]]] = {}
        for game in games:
            if game.match_id is None:
                continue
            for side in Side:
                team = game.team_on(side)
                if team is not None:
                    self._appearances.setdefault(team, []).append((game, side))
        self._load = load
        self._lineups: dict[int, Lineup | None] = {}

    def remember(self, lineup: Lineup) -> None:
        """Record a lineup already at hand, so it is not loaded again."""
        self._lineups[lineup.match_id] = lineup

    def known_roster(self, team_id: str, before: int) -> frozenset[int]:
        """Accounts ``team_id`` fielded in its last appearances that started before ``before``."""
        earlier: list[tuple[int, frozenset[int]]] = []
        for game, side in self._appearances.get(team_id, []):
            lineup = self._lineup(game.match_id)
            if lineup is not None and lineup.start_time < before:
                earlier.append((lineup.start_time, lineup.on(side)))
        earlier.sort(key=lambda item: item[0], reverse=True)
        return frozenset().union(*(accounts for _, accounts in earlier[:ROSTER_LOOKBACK]))

    def _lineup(self, match_id: int | None) -> Lineup | None:
        if match_id is None:
            return None
        if match_id not in self._lineups:
            self._lineups[match_id] = self._load(match_id)
        return self._lineups[match_id]


@dataclass(frozen=True, slots=True)
class SideFlag:
    """A diagnostic: the registry's sides for a game look swapped. Never applied automatically."""

    game_key: str
    match_id: int
    message: str


def check_sides(game: Game, lineup: Lineup, history: RosterHistory) -> SideFlag | None:
    """Flag ``game`` if its teams' known rosters sit on the opposite sides of ``lineup``.

    For each team with history, count its known accounts on the side the registry gives it
    and on the other side. The game is flagged when at least one team points to a swap and
    neither points to the registry's sides; a team without history gives no evidence.
    """
    if game.amber_team is None or game.sapphire_team is None:
        return None
    swapped: list[str] = []
    for side in Side:
        team = game.team_on(side)
        if team is None:
            continue
        known = history.known_roster(team, before=lineup.start_time)
        if not known:
            continue
        stated = len(known & lineup.on(side))
        opposite = len(known & lineup.on(side.opponent))
        if stated > opposite:
            return None
        if opposite > stated:
            swapped.append(
                f"{team} (registry: {side}) has {opposite} recent players on {side.opponent} "
                f"and {stated} on {side}"
            )
    if not swapped:
        return None
    message = "sides look swapped: " + "; ".join(swapped)
    return SideFlag(game.game_key, lineup.match_id, message)


@dataclass(frozen=True, slots=True)
class Enrichment:
    """What a served payload means for its game."""

    status: GameStatus
    reason: str | None = None
    """Why the game was rejected; ``None`` when it passed."""
    side_flag: SideFlag | None = None


def enrich(game: Game, match: MatchInfo, history: RosterHistory) -> Enrichment:
    """Decide ``game``'s status from its parsed match and run the side check."""
    reason = rejection_reason(game, match)
    if reason is not None:
        return Enrichment(GameStatus.REJECTED, reason=reason)
    if game.amber_team is None or game.sapphire_team is None:
        return Enrichment(GameStatus.ELIGIBLE_NO_SIDES)
    lineup = Lineup.of(match)
    history.remember(lineup)
    return Enrichment(GameStatus.ELIGIBLE, side_flag=check_sides(game, lineup, history))

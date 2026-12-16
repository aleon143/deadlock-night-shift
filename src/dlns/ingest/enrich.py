"""Enrichment: the second validation stage, run on a served payload (plan §9 and §10).

Structural validation only sees the registry; this stage checks the match itself. A game is
kept only if its match is a 12-player Normal private lobby; anything else is ``rejected`` with
the reason, so the row and its explanation stay visible. A passing game becomes ``eligible``
when the registry names both teams and ``eligible_no_sides`` otherwise.

The side check compares each roster with the accounts its team fielded in earlier archived
games, using the one rule of :mod:`dlns.ingest.sides`. Sync only flags a likely amber/sapphire
swap; the offline ``reenrich`` command (:mod:`dlns.ingest.reenrich`) is what fills blank sides
and swaps clear-cut errors, because it reads every game in the order they were played.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from dlns.api import MatchInfo
from dlns.domain.match_shape import shape_problems
from dlns.ingest.sides import (
    CONFIRMED_MARK,
    Appearance,
    Lineup,
    RosterHistory,
    Votes,
    contradicts,
    count_votes,
    is_clear_swap,
    sides_confirmed,
)
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game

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


def rejection_reason(game: Game, match: MatchInfo) -> str | None:
    """Why ``match`` cannot count as ``game``, or ``None`` if it passes every check.

    The lineup check is the one the build applies (:func:`dlns.domain.match_shape.shape_problems`):
    a match accepted here must never stop a build, or one bad game would block every other.
    """
    problems = []
    if match.match_id != game.match_id:
        problems.append(f"API returned match {match.match_id} for match_id {game.match_id}")
    if match.match_mode != PRIVATE_LOBBY_MATCH_MODE:
        problems.append(f"match mode is {_named(match.match_mode, MATCH_MODE_NAMES)}")
    if match.game_mode != NORMAL_GAME_MODE:
        problems.append(f"game mode is {_named(match.game_mode, GAME_MODE_NAMES)}")
    reasons = []
    if problems:
        reasons.append("not a Normal private lobby: " + "; ".join(problems))
    shape = shape_problems(match)
    if shape:
        reasons.append("unusable lineup: " + "; ".join(shape))
    return "; ".join(reasons) or None


def add_note(note: str | None, text: str) -> str:
    """``note`` with ``text`` appended: what the robot did to a row stays next to what a
    person or a source wrote before."""
    return text if note is None else f"{note}; {text}"


def _named(code: int, names: dict[int, str]) -> str:
    return f"{names.get(code, 'unknown')} ({code})"


LineupLoader = Callable[[int], Lineup | None]
"""Lineup of an archived match id, or ``None`` if it is not archived or not a valid match."""


class ArchivedRosterHistory(RosterHistory):
    """A roster history read from the archive on demand, for a sync run.

    A weekly sync enriches a handful of games, so only the games of the teams it asks about
    are loaded, each once. ``games`` are the candidate appearances: games naming both teams.
    Only matches the loader can provide count, so unarchived or rejected matches never shape
    a team's roster.
    """

    def __init__(self, games: Iterable[Game], load: LineupLoader) -> None:
        super().__init__()
        self._unread: dict[str, list[Game]] = {}
        for game in games:
            if game.match_id is None or game.amber_team is None or game.sapphire_team is None:
                continue
            for team in (game.amber_team, game.sapphire_team):
                self._unread.setdefault(team, []).append(game)
        self._load = load
        self._at_hand: dict[int, Lineup] = {}
        self._read: set[int] = set()

    def remember(self, lineup: Lineup) -> None:
        """Keep a lineup already at hand, so it is not loaded again."""
        self._at_hand[lineup.match_id] = lineup

    def recent(self, team_id: str, before: int) -> list[Appearance]:
        """The team's last games before ``before``, reading its games from the archive first."""
        for game in self._unread.pop(team_id, []):
            if game.match_id is None or game.amber_team is None or game.sapphire_team is None:
                continue
            if game.match_id in self._read:  # already recorded when its other team was asked for
                continue
            self._read.add(game.match_id)
            lineup = self._at_hand.get(game.match_id) or self._load(game.match_id)
            if lineup is not None:
                self.record(lineup, game.amber_team, game.sapphire_team)
        return super().recent(team_id, before)


@dataclass(frozen=True, slots=True)
class SideFlag:
    """A diagnostic: the registry's sides for a game look swapped. Sync never applies it."""

    game_key: str
    match_id: int
    message: str


def check_sides(game: Game, lineup: Lineup, history: RosterHistory) -> SideFlag | None:
    """Flag ``game`` if more known players sit on the reverse sides than on the registry's.

    The flag says whether the evidence is clear-cut (``reenrich`` will swap the sides) or
    weak (a person decides). A game whose sides a person confirmed is never flagged.
    """
    if game.amber_team is None or game.sapphire_team is None or sides_confirmed(game.note):
        return None
    votes = count_votes(lineup, game.amber_team, game.sapphire_team, history)
    if not contradicts(votes):
        return None
    return SideFlag(game.game_key, lineup.match_id, flag_message(game, votes))


def flag_message(game: Game, votes: Votes) -> str:
    """The text of a side flag: the vote and what happens next."""
    if is_clear_swap(votes):
        advice = "clear-cut: `dlns ingest reenrich` swaps them"
    else:
        advice = f'weak evidence: check the VOD, then swap by hand or note "{CONFIRMED_MARK}"'
    return (
        f"sides look swapped: {votes.reverse} known players support {game.sapphire_team} on "
        f"amber and {game.amber_team} on sapphire, {votes.stated} the registry's sides ({advice})"
    )


def absent_message(teams: Sequence[str]) -> str:
    """The text of a team flag: a named team fields none of its recent players."""
    return (
        f"no recent player of {' or '.join(teams)} is in this lobby: check that the source "
        f'named the right teams, then correct them or note "{CONFIRMED_MARK}"'
    )


@dataclass(frozen=True, slots=True)
class Enrichment:
    """What a served payload means for its game."""

    status: GameStatus
    reason: str | None = None
    """Why the game was rejected; ``None`` when it passed."""
    side_flag: SideFlag | None = None


def enrich(game: Game, match: MatchInfo, history: ArchivedRosterHistory) -> Enrichment:
    """Decide ``game``'s status from its parsed match and run the side check."""
    reason = rejection_reason(game, match)
    if reason is not None:
        return Enrichment(GameStatus.REJECTED, reason=reason)
    if game.amber_team is None or game.sapphire_team is None:
        return Enrichment(GameStatus.ELIGIBLE_NO_SIDES)
    lineup = Lineup.of(match)
    history.remember(lineup)
    return Enrichment(GameStatus.ELIGIBLE, side_flag=check_sides(game, lineup, history))

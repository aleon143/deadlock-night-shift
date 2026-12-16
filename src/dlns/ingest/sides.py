"""Roster evidence: which team played which side, judged from who played before.

The sources give a game's two teams more reliably than its sides: week pages print no usable
side at all, and the feed has whole games with amber and sapphire exchanged. A payload always
says which six accounts played each side, so players seen earlier for one of the two teams
show which orientation is real. This module is the one rule for reading that evidence. Sync
uses it to flag a game; re-enrichment uses it to fill blank sides and to swap clear-cut
errors (owner decisions of 2026-12-16, ``docs/ingest.md``).

Everything here is pure and deterministic: no archive, no registry, no clock.

How a game is read:

* A team's *known players* are the accounts it fielded in its last :data:`ROSTER_LOOKBACK`
  games that started before the game in question. Later games never count, so a decision
  cannot depend on what it helped decide.
* Each player of the game votes at most once: for the team, of the game's two, they
  appeared for most recently. A player who moved from one team to the other therefore counts
  for the new team only, and a player seen for neither does not vote.
* A vote supports the *stated* orientation if the player sits on the side stated for their
  team, and the *reverse* orientation otherwise.
* Votes cannot tell that a source named the wrong team altogether, so a team that has earlier
  games and none of its known players in the lobby is reported (:func:`absent_teams`) and
  blank sides are not filled for that game.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from dlns.api import MatchInfo
from dlns.domain.sides import Side, side_of_team

ROSTER_LOOKBACK = 3
"""Earlier games of a team whose players count as known.

Three is one evening's best-of-three. Rosters change from week to week, so older lineups
mostly add players who have since left; on the 2026-12 archive a lookback of 6 or of every
earlier game gives the same side for every game decided here.
"""

MIN_SUPPORT = 3
"""Known players an orientation needs before blank sides are filled with it.

Half a side: one or two familiar accounts can be stand-ins playing for the opponent.
"""

MIN_RATIO = 2
"""How many times the opposing count the winning orientation must reach (4 vs 2 passes,
3 vs 2 does not): a roster split close to evenly is a merger or a mix-up, not evidence."""

SWAP_MIN_SUPPORT = 6
"""Known players the reverse orientation needs before sides stated by a source are swapped.

Contradicting a source takes more than filling a blank: a full side's worth of players.
"""

SWAP_MAX_STATED = 1
"""Most known players that may still support the stated sides when they are swapped
(one stand-in); with more, the evidence is mixed and a person decides."""

CONFIRMED_MARK = "sides confirmed"
"""Text in a game's ``note`` that tells the robot a person has checked the sides.

Without it, reverting a swap by hand would be undone by the next re-enrichment.
"""


@dataclass(frozen=True, slots=True)
class Lineup:
    """Who played on which side of one match: all the roster evidence needs from a payload.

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


@dataclass(frozen=True, slots=True)
class Appearance:
    """One earlier game of a team: when it started and the six accounts the team fielded."""

    start_time: int
    accounts: frozenset[int]


class RosterHistory:
    """The games each team is known to have played, with the accounts it fielded.

    Only games whose teams and sides are trusted belong here; what that means is the caller's
    decision (re-enrichment records a game once it is ``eligible``).
    """

    def __init__(self) -> None:
        self._by_team: dict[str, list[Appearance]] = {}

    def record(self, lineup: Lineup, amber_team: str, sapphire_team: str) -> None:
        """Add one game: ``amber_team`` fielded the amber accounts, ``sapphire_team`` the rest."""
        for side, team in ((Side.AMBER, amber_team), (Side.SAPPHIRE, sapphire_team)):
            appearance = Appearance(lineup.start_time, lineup.on(side))
            self._by_team.setdefault(team, []).append(appearance)

    def recent(self, team_id: str, before: int) -> list[Appearance]:
        """The last :data:`ROSTER_LOOKBACK` games of ``team_id`` that started before ``before``."""
        earlier = [a for a in self._by_team.get(team_id, []) if a.start_time < before]
        earlier.sort(key=lambda appearance: appearance.start_time, reverse=True)
        return earlier[:ROSTER_LOOKBACK]


@dataclass(frozen=True, slots=True)
class Votes:
    """Known players behind each orientation of one game."""

    stated: int
    """Players on the side stated for their team."""
    reverse: int
    """Players on the side stated for the other team."""


class Reading(StrEnum):
    """Which orientation the votes establish under the majority rule."""

    STATED = "stated"
    REVERSE = "reverse"
    UNDECIDED = "undecided"


def count_votes(
    lineup: Lineup, amber_team: str, sapphire_team: str, history: RosterHistory
) -> Votes:
    """Count the known players for and against "``amber_team`` played amber" in ``lineup``.

    A player seen for both teams in games that started at the same second gives no usable
    evidence and does not vote.
    """
    latest: dict[int, tuple[int, Side | None]] = {}
    for side, team in ((Side.AMBER, amber_team), (Side.SAPPHIRE, sapphire_team)):
        for appearance in history.recent(team, before=lineup.start_time):
            for account in appearance.accounts:
                seen = latest.get(account)
                if seen is None or appearance.start_time > seen[0]:
                    latest[account] = (appearance.start_time, side)
                elif appearance.start_time == seen[0] and seen[1] is not side:
                    latest[account] = (appearance.start_time, None)
    stated = reverse = 0
    for side in Side:
        for account in lineup.on(side):
            expected = latest.get(account, (0, None))[1]
            if expected is side:
                stated += 1
            elif expected is side.opponent:
                reverse += 1
    return Votes(stated, reverse)


def absent_teams(lineup: Lineup, teams: Iterable[str], history: RosterHistory) -> list[str]:
    """The ``teams`` that have earlier games but none of their known players in ``lineup``.

    Votes only compare the game's two teams, so they cannot see that a source named the wrong
    team: the six strangers then look like a new roster. A team that played recently and
    fields nobody from those games is the sign of it (or of a complete roster change, which
    is rare enough to ask a person about).
    """
    present = lineup.amber | lineup.sapphire
    absent = []
    for team in teams:
        recent = history.recent(team, before=lineup.start_time)
        if recent and not any(appearance.accounts & present for appearance in recent):
            absent.append(team)
    return absent


def majority(votes: Votes) -> Reading:
    """The orientation with at least :data:`MIN_SUPPORT` known players and at least
    :data:`MIN_RATIO` times the other's count, or ``UNDECIDED``.

    This is the rule for filling blank sides: 3 vs 1, 4 vs 2 and 9 vs 1 decide; 2 vs 0 and
    3 vs 2 do not.
    """
    if _wins(votes.stated, votes.reverse):
        return Reading.STATED
    if _wins(votes.reverse, votes.stated):
        return Reading.REVERSE
    return Reading.UNDECIDED


def _wins(winning: int, losing: int) -> bool:
    return winning >= MIN_SUPPORT and winning >= MIN_RATIO * losing


def contradicts(votes: Votes) -> bool:
    """Whether more known players sit on the reverse sides than on the stated ones."""
    return votes.reverse > votes.stated


def is_clear_swap(votes: Votes) -> bool:
    """Whether stated sides are wrong beyond doubt: a full side's worth of known players on
    the reverse sides and at most one on the stated ones (6 vs 0, 11 vs 1)."""
    return votes.reverse >= SWAP_MIN_SUPPORT and votes.stated <= SWAP_MAX_STATED


def sides_confirmed(note: str | None) -> bool:
    """Whether a person marked the game's sides as checked (:data:`CONFIRMED_MARK`)."""
    return note is not None and CONFIRMED_MARK in note.lower()

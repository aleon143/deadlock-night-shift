"""The ``reenrich`` job: revisit archived games offline and settle their sides (plan §10).

Sync enriches a game once, when its match is first served. Three things can change what that
game should be afterwards, none of which needs the API:

* discovery fills in sides that were blank, and the game must be promoted to ``eligible``;
* the checks get stricter, and an archived match must be ``rejected`` after all;
* earlier games give roster evidence for a game's sides (:mod:`dlns.ingest.sides`): blank
  sides of a series game can be inferred, and stated sides that are clearly reversed swapped.

The job reads every ``eligible`` and ``eligible_no_sides`` game from the archive in the order
the matches started, so each decision rests only on earlier games, including those decided a
moment before. That makes the result independent of the registry's row order and a second run
a no-op. Every change is written to the game's ``note``; ``game_key`` and ``fetch_state.csv``
are never touched, so the fetch history stays as sync recorded it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from dlns.api import MatchInfo
from dlns.ingest.archive import Archive
from dlns.ingest.enrich import SideFlag, absent_message, add_note, flag_message, rejection_reason
from dlns.ingest.sides import (
    Lineup,
    Reading,
    RosterHistory,
    Votes,
    absent_teams,
    contradicts,
    count_votes,
    is_clear_swap,
    majority,
    sides_confirmed,
)
from dlns.ingest.sync import load_valid_registry, parse_archived
from dlns.registry.csvio import write_table
from dlns.registry.enums import GameStatus
from dlns.registry.loader import GAMES
from dlns.registry.models import Game, Series

REVISITED = frozenset({GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES})
"""Statuses sync gives an archived, accepted match. Pending games belong to sync (it records
the attempt); rejected ones are reopened by a person (``docs/ingest.md``)."""


class Action(StrEnum):
    """What re-enrichment changed in a game."""

    INFERRED = "sides inferred"
    SWAPPED = "sides swapped"
    PROMOTED = "promoted"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Change:
    """One changed game: what was done, the row's new values and the evidence."""

    game_key: str
    match_id: int
    action: Action
    status: GameStatus
    amber_team: str | None
    sapphire_team: str | None
    detail: str


@dataclass(frozen=True, slots=True)
class Undecided:
    """A series game left without sides: the votes for each orientation did not decide."""

    game_key: str
    match_id: int
    team_a: str
    team_b: str
    votes: Votes
    """``stated`` counts players supporting ``team_a`` on amber, ``reverse`` on sapphire."""
    absent: tuple[str, ...] = ()
    """Teams with earlier games and no known player in the lobby: the teams are in doubt."""


@dataclass(frozen=True, slots=True)
class Skipped:
    """A game that could not be revisited, and why; its row is left as it was."""

    game_key: str
    match_id: int
    reason: str


@dataclass(frozen=True, slots=True)
class ReenrichReport:
    """Everything a run did and everything it left for a person."""

    visited: int
    changes: tuple[Change, ...] = field(default=())
    side_flags: tuple[SideFlag, ...] = field(default=())
    undecided: tuple[Undecided, ...] = field(default=())
    skipped: tuple[Skipped, ...] = field(default=())

    def of(self, action: Action) -> list[Change]:
        """The changes of one kind."""
        return [change for change in self.changes if change.action is action]

    def to_json(self) -> dict[str, Any]:
        """A JSON-ready summary: the changes, then what is left open."""
        return {
            "visited": self.visited,
            "changed": len(self.changes),
            "changes": [
                {
                    "game_key": c.game_key,
                    "match_id": c.match_id,
                    "action": c.action.value,
                    "status": c.status.value,
                    "amber_team": c.amber_team,
                    "sapphire_team": c.sapphire_team,
                    "detail": c.detail,
                }
                for c in self.changes
            ],
            "side_flags": [
                {"game_key": f.game_key, "match_id": f.match_id, "message": f.message}
                for f in self.side_flags
            ],
            "undecided": [
                {
                    "game_key": u.game_key,
                    "match_id": u.match_id,
                    "team_a": u.team_a,
                    "team_b": u.team_b,
                    "team_a_amber_votes": u.votes.stated,
                    "team_a_sapphire_votes": u.votes.reverse,
                    "absent_teams": list(u.absent),
                }
                for u in self.undecided
            ],
            "skipped": [
                {"game_key": s.game_key, "match_id": s.match_id, "reason": s.reason}
                for s in self.skipped
            ],
        }

    def to_markdown(self) -> str:
        """A Markdown summary suitable for ``$GITHUB_STEP_SUMMARY``."""
        lines = [
            "## Ingest `reenrich`",
            "",
            "| Visited | Sides inferred | Sides swapped | Promoted | Rejected "
            "| Side flags | Undecided | Skipped |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|",
            f"| {self.visited} | "
            + " | ".join(str(len(self.of(action))) for action in Action)
            + f" | {len(self.side_flags)} | {len(self.undecided)} | {len(self.skipped)} |",
        ]
        sections: list[tuple[str, str, list[tuple[str, int, str]]]] = [
            (
                "Changed",
                "Change",
                [(c.game_key, c.match_id, _change_text(c)) for c in self.changes],
            ),
            (
                "Side flags (review the registry)",
                "Reason",
                [(f.game_key, f.match_id, f.message) for f in self.side_flags],
            ),
            (
                "Series games still without sides",
                "Known players",
                [(u.game_key, u.match_id, _undecided_text(u)) for u in self.undecided],
            ),
            ("Skipped", "Reason", [(s.game_key, s.match_id, s.reason) for s in self.skipped]),
        ]
        for title, column, rows in sections:
            if rows:
                lines += ["", f"### {title}", "", f"| Game | Match | {column} |", "|---|---:|---|"]
                lines += [f"| `{key}` | {mid} | {_cell(text)} |" for key, mid, text in rows]
        if not self.changes:
            lines += ["", "Nothing changed."]
        return "\n".join(lines) + "\n"


def _change_text(change: Change) -> str:
    if change.action is Action.REJECTED:
        return f"rejected: {change.detail}"
    sides = f"amber {change.amber_team}, sapphire {change.sapphire_team}"
    return f"{change.action.value}: {sides} ({change.detail})"


def _undecided_text(game: Undecided) -> str:
    text = (
        f"{game.votes.stated} for {game.team_a} on amber, "
        f"{game.votes.reverse} for {game.team_b} on amber"
    )
    return f"{text}; {absent_message(game.absent)}" if game.absent else text


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def run_reenrich(registry_dir: Path, archive: Archive) -> ReenrichReport:
    """Revisit the archived games of the registry in ``registry_dir`` and write changes back.

    Makes no network call. ``games.csv`` is rewritten atomically, and only if a game changed.
    Raises :class:`dlns.ingest.sync.InvalidRegistryError` before touching anything if the
    registry has structural errors.
    """
    registry = load_valid_registry(registry_dir)
    games = [row.value for row in registry.games]
    series = {row.value.series_id: row.value for row in registry.series}

    matches: list[tuple[Game, MatchInfo]] = []
    skipped: list[Skipped] = []
    for game in games:
        if game.status not in REVISITED or game.match_id is None:
            continue
        if not archive.has(game.match_id):
            skipped.append(Skipped(game.game_key, game.match_id, "match is not in the archive"))
            continue
        match = parse_archived(archive, game.match_id)
        if isinstance(match, str):
            skipped.append(Skipped(game.game_key, game.match_id, match))
        else:
            matches.append((game, match))
    matches.sort(key=lambda pair: (pair[1].start_time, pair[1].match_id))

    visit = _Visit(RosterHistory())
    updated: dict[str, Game] = {}
    for game, match in matches:
        revisited = visit.game(game, match, series.get(game.series_id or ""))
        if revisited != game:
            updated[game.game_key] = revisited
    if updated:
        write_table(registry_dir, GAMES, [updated.get(g.game_key, g) for g in games])
    return ReenrichReport(
        visited=len(matches),
        changes=tuple(visit.changes),
        side_flags=tuple(visit.flags),
        undecided=tuple(visit.undecided),
        skipped=tuple(skipped),
    )


@dataclass(slots=True)
class _Visit:
    """One pass over the games in start order: the growing history and what was found."""

    history: RosterHistory
    changes: list[Change] = field(default_factory=list)
    flags: list[SideFlag] = field(default_factory=list)
    undecided: list[Undecided] = field(default_factory=list)

    def game(self, game: Game, match: MatchInfo, series: Series | None) -> Game:
        """``game`` as it should be now; an ``eligible`` result joins the roster history."""
        reason = rejection_reason(game, match)
        if reason is not None:
            note = add_note(game.note, f"rejected: {reason}")
            rejected = game.model_copy(update={"status": GameStatus.REJECTED, "note": note})
            self._changed(rejected, Action.REJECTED, reason)
            return rejected
        lineup = Lineup.of(match)
        if game.amber_team is not None and game.sapphire_team is not None:
            result = self._check_stated(game, lineup, game.amber_team, game.sapphire_team)
        elif series is not None:
            result = self._infer(game, lineup, series)
        else:
            result = game  # ungrouped: no teams to place
        if result.amber_team is not None and result.sapphire_team is not None:
            self.history.record(lineup, result.amber_team, result.sapphire_team)
        return result

    def _check_stated(self, game: Game, lineup: Lineup, amber: str, sapphire: str) -> Game:
        """Swap clear-cut reversed sides, flag weaker doubts, promote a game that has sides."""
        result = game.model_copy(update={"status": GameStatus.ELIGIBLE})
        votes = count_votes(lineup, amber, sapphire, self.history)
        if sides_confirmed(game.note) or not contradicts(votes):
            absent = absent_teams(lineup, (amber, sapphire), self.history)
            if absent and not sides_confirmed(game.note):
                self.flags.append(SideFlag(game.game_key, lineup.match_id, absent_message(absent)))
            if game.status is not GameStatus.ELIGIBLE:
                detail = "the registry now names both sides"
                self._changed(result, Action.PROMOTED, detail)
            return result
        if not is_clear_swap(votes):
            self.flags.append(SideFlag(game.game_key, lineup.match_id, flag_message(game, votes)))
            return result
        detail = f"{votes.reverse} vs {votes.stated} known players"
        note = add_note(game.note, f"sides swapped from source: {detail}")
        result = result.model_copy(
            update={"amber_team": sapphire, "sapphire_team": amber, "note": note}
        )
        self._changed(result, Action.SWAPPED, detail)
        return result

    def _infer(self, game: Game, lineup: Lineup, series: Series) -> Game:
        """Fill blank sides from the series' two teams when the roster majority decides."""
        votes = count_votes(lineup, series.team_a, series.team_b, self.history)
        reading = majority(votes)
        absent = absent_teams(lineup, (series.team_a, series.team_b), self.history)
        if reading is Reading.UNDECIDED or absent:
            self.undecided.append(
                Undecided(
                    game.game_key,
                    lineup.match_id,
                    series.team_a,
                    series.team_b,
                    votes,
                    tuple(absent),
                )
            )
            return game
        if reading is Reading.STATED:
            amber, sapphire, counts = series.team_a, series.team_b, (votes.stated, votes.reverse)
        else:
            amber, sapphire, counts = series.team_b, series.team_a, (votes.reverse, votes.stated)
        detail = f"{counts[0]} vs {counts[1]} known players"
        result = game.model_copy(
            update={
                "amber_team": amber,
                "sapphire_team": sapphire,
                "status": GameStatus.ELIGIBLE,
                "note": add_note(game.note, f"sides inferred from rosters: {detail}"),
            }
        )
        self._changed(result, Action.INFERRED, detail)
        return result

    def _changed(self, game: Game, action: Action, detail: str) -> None:
        if game.match_id is None:  # only games with a match are visited
            raise ValueError(f"{game.game_key} has no match_id")
        self.changes.append(
            Change(
                game.game_key,
                game.match_id,
                action,
                game.status,
                game.amber_team,
                game.sapphire_team,
                detail,
            )
        )

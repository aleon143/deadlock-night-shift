"""The ``sync`` job: fetch due matches, archive them, enrich their games (plan §10).

Two modes share one code path:

* ``sync``: every ``pending_api`` game whose retry is due (weekly schedule, manual dispatch);
* ``sync --new-only``: only games never attempted (a merge that adds games to the registry).

A run works in two passes. The first makes sure every due game's match is archived, calling
the API only for matches not archived yet. The second enriches each due game from the archive.
Splitting them makes the side check independent of the order games are processed in, and a
crash between archiving and writing the registry costs no API call on the next run.

Retry rules come from :mod:`dlns.registry.fetch_state`: a game is attempted at most once per
ISO week, so a second run in the same week makes no API calls. Every outcome is recorded per
game, so one bad game never blocks the others. The one exception is a server cooldown the run
cannot wait out: the client then stops, and the games it did not fetch are *deferred*, with no
attempt recorded, so they stay due for the next run.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from dlns.api import MatchInfo, parse_match
from dlns.api.client import (
    Deferred,
    FetchResult,
    NotFound,
    PermanentError,
    Served,
    TransientFailure,
)
from dlns.ingest.archive import Archive
from dlns.ingest.enrich import (
    ArchivedRosterHistory,
    LineupLoader,
    SideFlag,
    add_note,
    enrich,
    rejection_reason,
)
from dlns.ingest.sides import Lineup
from dlns.registry import errors_only, load_registry, validate_registry
from dlns.registry.csvio import write_table
from dlns.registry.enums import GameStatus
from dlns.registry.fetch_state import (
    Fetched,
    FetchFailed,
    Outcome,
    due_games,
    iso_week,
    manual_reset,
    record_attempt,
)
from dlns.registry.issues import Issue
from dlns.registry.loader import FETCH_STATE, GAMES, Registry
from dlns.registry.models import FetchState, Game, default_fetch_state

EXCLUDED_FROM_HISTORY = frozenset({GameStatus.REJECTED, GameStatus.UNAVAILABLE})
"""Games whose lineups never count as a team's roster, even if their match is archived."""


class Fetcher(Protocol):
    """Anything that fetches a match payload; :class:`dlns.api.client.MatchClient` in production."""

    def fetch_metadata(self, match_id: int) -> FetchResult:
        """Fetch one match's metadata."""
        ...


class Mode(StrEnum):
    """Which games a run considers."""

    SYNC = "sync"
    NEW_ONLY = "sync --new-only"


class InvalidRegistryError(Exception):
    """The registry has structural errors; sync refuses to rewrite it."""

    def __init__(self, issues: list[Issue]) -> None:
        super().__init__(f"the registry has {len(issues)} structural error(s)")
        self.issues = issues


class ResetRefusedError(Exception):
    """A reset named a game that is unknown or not ``unavailable``; nothing was written."""


class Result(StrEnum):
    """How one attempted game ended."""

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class GameReport:
    """One attempted game: its outcome, new status and the reason or error, if any."""

    game_key: str
    match_id: int
    result: Result
    status: GameStatus
    detail: str | None
    from_api: bool


@dataclass(frozen=True, slots=True)
class DeferredGame:
    """A due game left untouched because the API asked the run to wait longer than it may."""

    game_key: str
    match_id: int
    reason: str


@dataclass(frozen=True, slots=True)
class SyncReport:
    """Everything a run did, for the logs and the GitHub Actions job summary.

    ``games`` are the attempted games; ``deferred`` ones were due but not attempted.
    """

    mode: Mode
    iso_week: str
    api_fetches: int
    games: tuple[GameReport, ...]
    side_flags: tuple[SideFlag, ...] = field(default=())
    deferred: tuple[DeferredGame, ...] = field(default=())

    def of(self, result: Result) -> list[GameReport]:
        """The games that ended with ``result``."""
        return [game for game in self.games if game.result is result]

    def to_json(self) -> dict[str, Any]:
        """A JSON-ready summary: counts, then the games behind each count."""

        def entry(game: GameReport, detail_key: str) -> dict[str, Any]:
            row: dict[str, Any] = {
                "game_key": game.game_key,
                "match_id": game.match_id,
                "status": game.status.value,
                "from_api": game.from_api,
            }
            if game.detail is not None:
                row[detail_key] = game.detail
            return row

        return {
            "mode": self.mode.value,
            "iso_week": self.iso_week,
            "attempted": len(self.games),
            "api_fetches": self.api_fetches,
            "accepted": [entry(g, "detail") for g in self.of(Result.ACCEPTED)],
            "rejected": [entry(g, "reason") for g in self.of(Result.REJECTED)],
            "failed": [entry(g, "error") for g in self.of(Result.FAILED)],
            "deferred": [
                {"game_key": d.game_key, "match_id": d.match_id, "reason": d.reason}
                for d in self.deferred
            ],
            "side_flags": [
                {"game_key": f.game_key, "match_id": f.match_id, "message": f.message}
                for f in self.side_flags
            ],
        }

    def to_markdown(self) -> str:
        """A Markdown summary suitable for ``$GITHUB_STEP_SUMMARY``."""
        accepted, rejected, failed = (self.of(r) for r in Result)
        lines = [
            f"## Ingest `{self.mode.value}` ({self.iso_week})",
            "",
            "| Attempted | API fetches | Accepted | Rejected | Failed | Deferred | Side flags |",
            "|---:|---:|---:|---:|---:|---:|---:|",
            f"| {len(self.games)} | {self.api_fetches} | {len(accepted)} | {len(rejected)} "
            f"| {len(failed)} | {len(self.deferred)} | {len(self.side_flags)} |",
        ]
        sections: list[tuple[str, list[tuple[str, int, str | None]]]] = [
            ("Rejected", [(g.game_key, g.match_id, g.detail) for g in rejected]),
            ("Failed", [(g.game_key, g.match_id, _failure_text(g)) for g in failed]),
            (
                "Deferred (no attempt recorded; due again next run)",
                [(d.game_key, d.match_id, d.reason) for d in self.deferred],
            ),
            (
                "Side flags (review the registry)",
                [(f.game_key, f.match_id, f.message) for f in self.side_flags],
            ),
        ]
        for title, rows in sections:
            if rows:
                lines += ["", f"### {title}", "", "| Game | Match | Reason |", "|---|---:|---|"]
                lines += [f"| `{key}` | {mid} | {_cell(text)} |" for key, mid, text in rows]
        if not self.games and not self.deferred:
            lines += ["", "Nothing was due."]
        return "\n".join(lines) + "\n"


def _failure_text(game: GameReport) -> str:
    gave_up = " (now unavailable)" if game.status is GameStatus.UNAVAILABLE else ""
    return f"{game.detail}{gave_up}"


def _cell(text: str | None) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ")


def run_sync(
    registry_dir: Path, archive: Archive, fetcher: Fetcher, now: datetime, mode: Mode
) -> SyncReport:
    """Run one sync over the registry in ``registry_dir`` and write the results back.

    Raises :class:`InvalidRegistryError` before touching anything if the registry has
    structural errors: rows that fail to parse would otherwise be dropped on rewrite.
    """
    registry = load_valid_registry(registry_dir)
    games = [row.value for row in registry.games]
    states = {row.value.game_key: row.value for row in registry.fetch_state}
    due_keys = set(due_games(games, states, now))
    due = [game for game in games if game.game_key in due_keys]
    if mode is Mode.NEW_ONLY:
        due = [game for game in due if _never_attempted(states.get(game.game_key))]

    fetched, deferred = _archive_due(due, archive, fetcher)
    due = [game for game in due if game.game_key not in deferred]  # no attempt: still due
    history = ArchivedRosterHistory(games, _lineup_loader(games, archive))
    updated: dict[str, Game] = {}
    reports: list[GameReport] = []
    flags: list[SideFlag] = []
    for game in due:
        outcome, result, detail, flag = _enrich_one(game, archive, history, fetched)
        state = states.get(game.game_key) or default_fetch_state(game.game_key)
        attempt = record_attempt(state, outcome, now)
        states[game.game_key] = attempt.state
        updated[game.game_key] = _with_status(game, attempt.status, detail)
        reports.append(
            GameReport(
                game.game_key,
                _match_id(game),
                result,
                attempt.status,
                detail,
                from_api=game.game_key in fetched,
            )
        )
        if flag is not None:
            flags.append(flag)

    if due:
        _write_back(registry_dir, games, updated, states)
    return SyncReport(
        mode,
        iso_week(now),
        len(fetched),
        tuple(reports),
        tuple(flags),
        deferred=tuple(deferred.values()),
    )


def reset_games(registry_dir: Path, game_keys: Iterable[str]) -> list[str]:
    """Put ``unavailable`` games back to ``pending_api`` so the next ``sync`` retries them.

    Uses :func:`dlns.registry.fetch_state.manual_reset`: the failure streak is cleared and the
    attempt history kept. Refuses (writing nothing) if any key is unknown, is not
    ``unavailable``, or has no match_id to fetch. Returns the keys reset.
    """
    registry = load_valid_registry(registry_dir)
    games = [row.value for row in registry.games]
    states = {row.value.game_key: row.value for row in registry.fetch_state}
    by_key = {game.game_key: game for game in games}
    keys = list(dict.fromkeys(game_keys))
    for key in keys:
        game = by_key.get(key)
        if game is None:
            raise ResetRefusedError(f"{key} is not in games.csv")
        if game.status is not GameStatus.UNAVAILABLE or game.match_id is None:
            raise ResetRefusedError(
                f"{key} is {game.status}; only unavailable games with a match_id can be reset"
            )
    for key in keys:
        attempt = manual_reset(states.get(key) or default_fetch_state(key))
        states[key] = attempt.state
        by_key[key] = by_key[key].model_copy(update={"status": attempt.status})
    _write_back(registry_dir, games, by_key, states)
    return keys


def load_valid_registry(registry_dir: Path) -> Registry:
    """Load the registry, refusing one with structural errors.

    Rows that fail to parse are left out of a loaded registry, so rewriting an invalid one
    would silently drop them.
    """
    registry = load_registry(registry_dir)
    issues = errors_only(validate_registry(registry))
    if issues:
        raise InvalidRegistryError(issues)
    return registry


def _write_back(
    registry_dir: Path,
    games: list[Game],
    updated: dict[str, Game],
    states: dict[str, FetchState],
) -> None:
    """Rewrite games.csv and fetch_state.csv atomically, keeping the games' row order."""
    write_table(registry_dir, GAMES, [updated.get(g.game_key, g) for g in games])
    write_table(
        registry_dir, FETCH_STATE, [states[g.game_key] for g in games if g.game_key in states]
    )


def _never_attempted(state: FetchState | None) -> bool:
    return state is None or state.attempts == 0


def _with_status(game: Game, status: GameStatus, detail: str | None) -> Game:
    """``game`` with its new status; a rejection's reason is added to the note (required)."""
    rejected = status is GameStatus.REJECTED
    note = add_note(game.note, f"rejected: {detail}") if rejected else game.note
    return game.model_copy(update={"status": status, "note": note})


def _archive_due(
    due: Iterable[Game], archive: Archive, fetcher: Fetcher
) -> tuple[dict[str, str | None], dict[str, DeferredGame]]:
    """Pass one: archive every due game's match, calling the API only for unarchived ones.

    Returns the games that needed the API, each with its fetch error or ``None`` if served,
    and the games deferred because the client stopped for this run.
    """
    fetched: dict[str, str | None] = {}
    deferred: dict[str, DeferredGame] = {}
    for game in due:
        match_id = _match_id(game)
        if archive.has(match_id):
            continue
        error: str | None = None
        match fetcher.fetch_metadata(match_id):
            case Served(payload=payload) if _is_json(payload):
                archive.write(match_id, payload)
            case Served():
                error = "the API served a body that is not JSON (not archived)"
            case NotFound(detail=detail):
                error = f"not served by the API ({detail})"
            case TransientFailure(error=message, attempts=attempts):
                error = f"{message} after {attempts} attempt(s)"
            case PermanentError(error=message):
                error = message
            case Deferred(reason=reason):
                deferred[game.game_key] = DeferredGame(game.game_key, match_id, reason)
                continue
        fetched[game.game_key] = error
    return fetched, deferred


def _is_json(payload: bytes) -> bool:
    """Whether ``payload`` decodes as JSON.

    A garbage body (an error page served with 200) must not enter the archive: archived matches
    are never fetched again. A JSON body that does not fit the models is archived, because the
    fault is then on our side and the next run can re-read it.
    """
    try:
        json.loads(payload)
    except ValueError:
        return False
    return True


def _enrich_one(
    game: Game, archive: Archive, history: ArchivedRosterHistory, fetched: dict[str, str | None]
) -> tuple[Outcome, Result, str | None, SideFlag | None]:
    """Pass two for one game: its fetch outcome, result, reason or error, and any side flag."""
    error = fetched.get(game.game_key)
    if error is not None:
        return FetchFailed(error), Result.FAILED, error, None
    match = parse_archived(archive, _match_id(game))
    if isinstance(match, str):
        return FetchFailed(match), Result.FAILED, match, None
    enrichment = enrich(game, match, history)
    result = Result.REJECTED if enrichment.status is GameStatus.REJECTED else Result.ACCEPTED
    return Fetched(enrichment.status), result, enrichment.reason, enrichment.side_flag


def parse_archived(archive: Archive, match_id: int) -> MatchInfo | str:
    """The archived match, or why it cannot be used (an error, recorded as a failed attempt).

    The bytes stay archived either way: once the parser is fixed, the next due run enriches
    the game without calling the API.
    """
    try:
        return parse_match(archive.read(match_id)).match_info
    except ValidationError as exc:
        first = exc.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        return f"archived payload does not match the model ({exc.error_count()} errors; " + (
            f"first at {location}: {first['msg']})" if location else f"{first['msg']})"
        )
    except (OSError, EOFError) as exc:
        return f"archived payload is unreadable: {exc}"


def _lineup_loader(games: Iterable[Game], archive: Archive) -> LineupLoader:
    """Load lineups of archived matches that pass the match checks, for the side check."""
    by_match = {game.match_id: game for game in games if game.match_id is not None}

    def load(match_id: int) -> Lineup | None:
        game = by_match.get(match_id)
        if game is None or game.status in EXCLUDED_FROM_HISTORY or not archive.has(match_id):
            return None
        match = parse_archived(archive, match_id)
        if isinstance(match, str) or rejection_reason(game, match) is not None:
            return None
        return Lineup.of(match)

    return load


def _match_id(game: Game) -> int:
    if game.match_id is None:  # structural validation guarantees a match_id for pending_api
        raise ValueError(f"{game.game_key} has no match_id")
    return game.match_id

"""Adapter for the dlns-stats repository feed, read at a pinned commit.

Source: https://github.com/Jonesyboy07/dlns-stats-site (MIT licence), two files:

* ``data/matches.json``: the games. A ``games[]`` entry has one of two shapes: *nested*
  (``team_a``, ``team_b`` and ``matches[]``, each with ``team_a_side``) or *flat* (the entry
  itself carries ``match_id`` and nothing about teams).
* ``data/brackets.json``: the weekly brackets. Only three facts are taken from it, looked up
  by match id: the round's stated ``best_of`` (the sole evidence for a series format), and
  the region and round name where ``matches.json`` leaves them out. It also flags some
  placeholder games as forfeited or unavailable.

The commit is pinned so that a change upstream reaches the registry only through a reviewed
pull request that advances :data:`PINNED_COMMIT` (see ``docs/registry.md``).
"""

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from dlns.discover.candidate import Candidate, EventRef, SeriesRef, week_event
from dlns.discover.normalize import (
    clean_url,
    parse_best_of,
    parse_game_number,
    parse_region,
    parse_stage,
    slugify,
)
from dlns.domain.sides import Side, side_of_team
from dlns.registry.enums import (
    EventKind,
    GameStatus,
    Region,
    SeriesFormat,
    SeriesStatus,
    Source,
    Stage,
)

REPOSITORY = "Jonesyboy07/dlns-stats-site"
#: Upstream commit the registry was last reconciled with (2026-12-13). Advance it only in a
#: pull request that also shows the resulting registry diff.
PINNED_COMMIT = "bf667cf2e7cf6c75684f602ae98a99ccbb04b42d"
MATCHES_FILE = "matches.json"
BRACKETS_FILE = "brackets.json"
USER_AGENT = "dlns-dashboard-discovery/0.1 (Night Shift analytics registry; pinned feed read)"

WEEKLY_TITLE = "Night Shift"
_TITLE_PREFIX = "Night Shift "


class FeedError(ValueError):
    """The feed has a record this adapter cannot read; the message names its path."""


@dataclass(frozen=True, slots=True)
class Feed:
    """The parsed upstream files; ``brackets`` is optional because it only annotates."""

    matches: Mapping[str, Any]
    brackets: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class _BracketNote:
    """What ``brackets.json`` says about one game."""

    region: Region | None
    stage: Stage | None
    format: SeriesFormat
    forfeit: bool
    unavailable: bool


def raw_url(filename: str, commit: str = PINNED_COMMIT) -> str:
    """Address of ``data/<filename>`` at ``commit``."""
    return f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}/data/{filename}"


def fetch_feed(commit: str = PINNED_COMMIT, client: httpx.Client | None = None) -> Feed:
    """Download both feed files at ``commit`` (two requests)."""
    owned = client is None
    http = client or httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0)
    try:
        documents = []
        for filename in (MATCHES_FILE, BRACKETS_FILE):
            response = http.get(raw_url(filename, commit))
            response.raise_for_status()
            documents.append(response.json())
    finally:
        if owned:
            http.close()
    return Feed(matches=documents[0], brackets=documents[1])


def load_feed(directory: Path) -> Feed:
    """Read saved copies of the feed files; ``brackets.json`` may be absent."""
    matches = json.loads((directory / MATCHES_FILE).read_text(encoding="utf-8"))
    brackets_path = directory / BRACKETS_FILE
    brackets = (
        json.loads(brackets_path.read_text(encoding="utf-8")) if brackets_path.is_file() else None
    )
    return Feed(matches=matches, brackets=brackets)


def candidates_from_feed(feed: Feed) -> list[Candidate]:
    """Every game in the feed, in feed order (flat and nested records alike).

    A match listed in both shapes yields two candidates with the same ``match_id``; the
    merge step collapses them into one game.
    """
    notes = _bracket_notes(feed.brackets)
    candidates: list[Candidate] = []
    for series_index, series in enumerate(_list(feed.matches, "series", "matches.json#")):
        title = str(series.get("title", "")).strip()
        base = f"{MATCHES_FILE}#/series/{series_index}"
        weeks = _list(series, "weeks", base)
        for week_index, week in enumerate(weeks):
            event = _event_ref(title, week.get("week"), len(weeks), f"{base}/weeks/{week_index}")
            for game_index, entry in enumerate(_list(week, "games", base)):
                ref = f"{base}/weeks/{week_index}/games/{game_index}"
                if "matches" in entry:
                    candidates.extend(_nested(entry, event, ref, notes))
                else:
                    candidates.append(_flat(entry, event, ref))
    return candidates


def _event_ref(title: str, week: object, week_count: int, ref: str) -> EventRef:
    if not title:
        raise FeedError(f"{ref}: series has no title")
    if not isinstance(week, int) or isinstance(week, bool) or week < 1:
        raise FeedError(f"{ref}: week {week!r} is not a positive number")
    if title == WEEKLY_TITLE:
        return week_event(week)
    slug = slugify(title.removeprefix(_TITLE_PREFIX))
    if not slug:
        raise FeedError(f"{ref}: cannot build an event id from title {title!r}")
    kind = EventKind.OPEN if "open" in title.casefold() else EventKind.OTHER
    if week_count > 1:
        return EventRef(f"{slug}-week-{week:02d}", f"{title} Week {week}", kind)
    return EventRef(slug, title, kind)


def _flat(entry: Mapping[str, Any], event: EventRef, ref: str) -> Candidate:
    match_id = entry.get("match_id")
    if not _is_match_id(match_id):
        raise FeedError(f"{ref}: flat record without a usable match_id ({match_id!r})")
    label = str(entry.get("game", "")).strip()
    return Candidate(
        source=Source.DLNS_REPO,
        source_ref=ref,
        event=event,
        match_id=match_id,
        vod=clean_url(entry.get("match_vod")),
        note=f"flat record: {label}" if label else "flat record",
    )


def _nested(
    entry: Mapping[str, Any], event: EventRef, ref: str, notes: Mapping[int, _BracketNote]
) -> Iterator[Candidate]:
    team_a, team_b = entry.get("team_a"), entry.get("team_b")
    if not isinstance(team_a, str) or not isinstance(team_b, str):
        raise FeedError(f"{ref}: nested record needs team_a and team_b")
    matches = _list(entry, "matches", ref)
    found = [note for match in matches if (note := notes.get(_raw_id(match, ref))) is not None]
    games = [_game_facts(match, f"{ref}/matches/{i}", notes) for i, match in enumerate(matches)]
    # Unflagged placeholders leave the result open, unless numbered past the series' format
    # (a stray row): ``SeriesRef.status_for`` decides once the format is known (events-regions r4).
    unexplained = tuple(
        game.number for game in games if game.status is GameStatus.UNAVAILABLE and game.review
    )
    series = SeriesRef(
        team_a=team_a,
        team_b=team_b,
        region=parse_region(entry.get("region")) or _unanimous(note.region for note in found),
        stage=parse_stage(entry.get("title")) or _unanimous(note.stage for note in found),
        format=_unanimous(note.format for note in found) or SeriesFormat.UNKNOWN,
        status=SeriesStatus.COMPLETED,
        placeholder_games=unexplained,
        vod=clean_url(entry.get("match_vod")),
    )
    for game in games:
        yield Candidate(
            source=Source.DLNS_REPO,
            source_ref=game.ref,
            event=event,
            match_id=game.match_id,
            status=game.status,
            series=series,
            game_number=game.number,
            team_a_side=game.team_a_side,
            vod=game.vod,
            note=game.note,
        )


@dataclass(frozen=True, slots=True)
class _GameFacts:
    ref: str
    match_id: int | None
    number: int
    team_a_side: Side | None
    status: GameStatus
    vod: str | None
    note: str | None
    review: bool


def _game_facts(
    match: Mapping[str, Any], ref: str, notes: Mapping[int, _BracketNote]
) -> _GameFacts:
    raw_id = _raw_id(match, ref)
    number = parse_game_number(match.get("game"))
    if number is None:
        raise FeedError(f"{ref}: cannot read a game number from {match.get('game')!r}")
    note = notes.get(raw_id)
    forfeit = bool(match.get("forfeit")) or (note is not None and note.forfeit)
    unavailable = bool(match.get("unavailable")) or (note is not None and note.unavailable)
    review = False
    if raw_id > 0:
        match_id: int | None = raw_id
        status = GameStatus.PENDING_API
        text = "source flags this match unavailable" if unavailable else None
    else:
        match_id = None
        if forfeit:
            status, text = GameStatus.FORFEIT, f"source placeholder id {raw_id} flagged forfeit"
        elif unavailable:
            status = GameStatus.UNAVAILABLE
            text = f"source placeholder id {raw_id} flagged unavailable"
        else:
            # No flag says whether the game was played: unavailable is the only status that
            # claims nothing about a result, and a person has to look.
            status, review = GameStatus.UNAVAILABLE, True
            text = f"REVIEW: unflagged source placeholder id {raw_id}"
    return _GameFacts(
        ref=ref,
        match_id=match_id,
        number=number,
        team_a_side=_side(match.get("team_a_side"), ref),
        status=status,
        vod=clean_url(match.get("match_vod")),
        note=text,
        review=review,
    )


def _side(value: object, ref: str) -> Side | None:
    """``team_a_side`` 0/1 is the API team number (Team0 = amber); absent means unknown."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise FeedError(f"{ref}: team_a_side {value!r} is not 0 or 1")
    try:
        return side_of_team(value)
    except ValueError as exc:
        raise FeedError(f"{ref}: team_a_side: {exc}") from exc


def _bracket_notes(brackets: Mapping[str, Any] | None) -> dict[int, _BracketNote]:
    """Index bracket games by match id and by placeholder id."""
    notes: dict[int, _BracketNote] = {}
    if brackets is None:
        return notes
    for event in brackets.get("events", []):
        rounds = {r.get("round"): r for r in event.get("rounds", [])}
        region = parse_region(event.get("region"))
        for series in event.get("series", []):
            round_info = rounds.get(series.get("round"), {})
            for game in series.get("games", []):
                note = _BracketNote(
                    region=region,
                    stage=parse_stage(round_info.get("name")),
                    format=parse_best_of(round_info.get("best_of")),
                    forfeit=bool(game.get("forfeit")),
                    unavailable=bool(game.get("unavailable")),
                )
                for key in (game.get("match_id"), game.get("placeholder_id")):
                    if isinstance(key, int) and not isinstance(key, bool):
                        notes[key] = note
    return notes


def _unanimous[T](values: Iterator[T | None]) -> T | None:
    """The single value all games agree on; ``None`` if they are silent or disagree."""
    distinct = {value for value in values if value is not None}
    return distinct.pop() if len(distinct) == 1 else None


def _raw_id(match: Mapping[str, Any], ref: str) -> int:
    raw = match.get("match_id")
    if isinstance(raw, bool) or not isinstance(raw, int) or raw == 0:
        raise FeedError(f"{ref}: match_id {raw!r} is not a match id or a placeholder")
    return raw


def _is_match_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _list(container: Mapping[str, Any], key: str, ref: str) -> Sequence[Mapping[str, Any]]:
    value = container.get(key)
    if not isinstance(value, list):
        raise FeedError(f"{ref}: '{key}' is missing or not a list")
    return value

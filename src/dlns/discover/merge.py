"""Merge candidates into the registry: add what is new, fill blanks, report contradictions.

The registry is the reviewed record, so a candidate can only

* **add** an event, series, game, team or alias that is not there yet;
* **fill** a cell that is blank or ``unknown`` (sides, region, format, a link), attach an
  ungrouped game to its series, extend an event's last day, or move a series on from
  ``scheduled`` / ``in_progress``;
* be **skipped** when the registry already says the same.

Anything else, such as different teams, a different side or another match in the same
game slot, is a :class:`Conflict`: listed for a person, never applied. Keys are permanent:
a game found again under another shape keeps the ``game_key`` it was first given.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from dlns.discover.candidate import Candidate, SeriesRef
from dlns.discover.teambook import TeamBook, TeamMatch, TeamProblem
from dlns.domain.sides import Side
from dlns.registry.enums import Region, SeriesFormat, SeriesStatus, Stage
from dlns.registry.loader import Registry
from dlns.registry.models import Event, Game, Series, Team, TeamAlias

#: Statuses a series may be moved on from without a person (it had not finished yet).
_OPEN_STATUSES = frozenset({SeriesStatus.SCHEDULED, SeriesStatus.IN_PROGRESS})


def _known_format(series: Series | None, ref: SeriesRef) -> SeriesFormat:
    """The registry's format when it states one, else what the source states (maybe unknown)."""
    if series is not None and series.format is not SeriesFormat.UNKNOWN:
        return series.format
    return ref.format


@dataclass
class RegistryDraft:
    """The tables discovery may write, as plain lists in file order."""

    events: list[Event]
    series: list[Series]
    games: list[Game]
    teams: list[Team]
    team_aliases: list[TeamAlias]

    @classmethod
    def from_registry(cls, registry: Registry) -> "RegistryDraft":
        """Copy the rows of a loaded registry."""
        return cls(
            events=[row.value for row in registry.events],
            series=[row.value for row in registry.series],
            games=[row.value for row in registry.games],
            teams=[row.value for row in registry.teams],
            team_aliases=[row.value for row in registry.team_aliases],
        )


@dataclass(frozen=True, slots=True)
class Change:
    """A blank filled or a lifecycle step taken on an existing row."""

    table: str
    key: str
    column: str
    old: str
    new: str
    source_ref: str


@dataclass(frozen=True, slots=True)
class Conflict:
    """The registry and a candidate disagree; nothing was changed."""

    table: str
    key: str
    column: str
    registry: str
    candidate: str
    source_ref: str


@dataclass(frozen=True, slots=True)
class Held:
    """A candidate that could not be placed, with what a person has to do about it."""

    source_ref: str
    subject: str
    reason: str


@dataclass
class MergeReport:
    """Everything one merge did and declined to do."""

    new_events: list[Event] = field(default_factory=list)
    new_series: list[Series] = field(default_factory=list)
    new_games: list[Game] = field(default_factory=list)
    new_teams: list[Team] = field(default_factory=list)
    new_aliases: list[TeamAlias] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    held: list[Held] = field(default_factory=list)
    superseded: list[Held] = field(default_factory=list)
    identical: int = 0

    @property
    def modifies_registry(self) -> bool:
        """True if the draft now differs from the registry it was built from."""
        return bool(
            self.new_events
            or self.new_series
            or self.new_games
            or self.new_teams
            or self.new_aliases
            or self.changes
        )


def merge(draft: RegistryDraft, candidates: Sequence[Candidate]) -> MergeReport:
    """Apply ``candidates`` to ``draft`` in order and say what happened.

    Order matters only for provenance: the first candidate to describe a game supplies its
    key, ``source`` and ``source_ref``.
    """
    merger = _Merger(draft, candidates)
    for candidate in candidates:
        merger.apply(candidate)
    merger.report.new_teams.extend(merger.book.added_teams)
    merger.report.new_aliases.extend(merger.book.added_aliases)
    return merger.report


@dataclass(frozen=True, slots=True)
class _Teams:
    """Both teams of a candidate's series, resolved."""

    a: TeamMatch
    b: TeamMatch

    @property
    def pair(self) -> frozenset[str]:
        return frozenset({self.a.team_id, self.b.team_id})

    def on_sides(self, team_a_side: Side | None) -> tuple[str | None, str | None]:
        """``(amber, sapphire)`` team ids, or two ``None`` when the side is unknown."""
        if team_a_side is None:
            return None, None
        if team_a_side is Side.AMBER:
            return self.a.team_id, self.b.team_id
        return self.b.team_id, self.a.team_id


class _Merger:
    def __init__(self, draft: RegistryDraft, candidates: Sequence[Candidate]) -> None:
        self.draft = draft
        self.report = MergeReport()
        self.book = TeamBook(draft.teams, draft.team_aliases)
        self._seen_conflicts: set[Conflict] = set()
        self._event_index = {event.event_id: i for i, event in enumerate(draft.events)}
        self._series_index = {series.series_id: i for i, series in enumerate(draft.series)}
        self._game_by_key = {game.game_key: i for i, game in enumerate(draft.games)}
        self._game_by_match = {
            game.match_id: i for i, game in enumerate(draft.games) if game.match_id is not None
        }
        self._game_by_slot: dict[tuple[str, int | None], int] = {
            (game.series_id, game.game_number): i
            for i, game in enumerate(draft.games)
            if game.series_id is not None and game.game_number is not None
        }
        self._dates = _date_ranges(candidates)
        self._regions = _event_regions(candidates)
        self._crowded = self._crowded_slots(candidates)

    # -- one candidate ---------------------------------------------------------------

    def apply(self, candidate: Candidate) -> None:
        event = self._ensure_event(candidate)
        if event is None:
            return
        teams = None
        if candidate.series is not None:
            teams = self._resolve_teams(candidate, candidate.series, event.start_date)
            if teams is None:
                return
        known = (
            self._game_by_match.get(candidate.match_id) if candidate.match_id is not None else None
        )
        if known is not None:
            self._reconcile_known(candidate, teams, known)
        elif candidate.series is not None and teams is not None:
            self._place_in_series(candidate, candidate.series, teams)
        else:
            self._add_game(candidate, series_id=None, teams=None)

    def _reconcile_known(self, candidate: Candidate, teams: _Teams | None, index: int) -> None:
        """The match is already registered: compare, fill blanks, or attach it to a series."""
        game = self.draft.games[index]
        if game.event_id != candidate.event.event_id:
            self._conflict("games", game.game_key, "event_id", game.event_id, candidate)
            return
        if candidate.series is None or teams is None:
            self._fill_game(index, candidate, teams)
            return
        if game.series_id is None:
            self._attach(index, candidate, candidate.series, teams)
            return
        series = self.draft.series[self._series_index[game.series_id]]
        if frozenset({series.team_a, series.team_b}) != teams.pair:
            registry = f"{series.team_a} vs {series.team_b}"
            found = f"{teams.a.team_id} vs {teams.b.team_id}"
            self._conflict("games", game.game_key, "teams", registry, candidate, found)
            return
        before = len(self.report.conflicts) + len(self.report.changes)
        if game.game_number != candidate.game_number:
            self._conflict("games", game.game_key, "game_number", str(game.game_number), candidate)
        self._reconcile_series(series, candidate.series, candidate)
        self._fill_game(index, candidate, teams, count_identical=False)
        if len(self.report.conflicts) + len(self.report.changes) == before:
            self.report.identical += 1

    def _place_in_series(self, candidate: Candidate, ref: SeriesRef, teams: _Teams) -> None:
        """A game the registry does not know by match id: find its slot or add it."""
        found = self._find_series(candidate, ref, teams)
        if isinstance(found, Held):
            self.report.held.append(found)
            return
        if found is not None:
            slot = self._game_by_slot.get((found.series_id, candidate.game_number))
            if slot is not None:
                self._slot_taken(candidate, self.draft.games[slot])
                return
        series_format = _known_format(found, ref)
        limit = series_format.max_games
        number = candidate.game_number
        if (
            candidate.match_id is None
            and limit is not None
            and number is not None
            and number > limit
        ):
            # A placeholder past the series' known format (a stray row on a week page) would
            # only add a phantom game; a person decides (events-regions r2, r3: before the
            # series is created or changed, so the order of candidates does not matter).
            subject = found.series_id if found is not None else f"{ref.team_a} vs {ref.team_b}"
            reason = f"placeholder for game {number} of a {series_format} series"
            self.report.held.append(Held(candidate.source_ref, subject, reason))
            return
        if found is not None:
            self._reconcile_series(found, ref, candidate)
        series = found or self._add_series(candidate, ref, teams)
        self._add_game(candidate, series_id=series.series_id, teams=teams)

    def _slot_taken(self, candidate: Candidate, holder: Game) -> None:
        """Another row already is this game of the series."""
        if candidate.match_id is None:
            if holder.match_id is not None:
                # A placeholder says "no data"; the registry has the match, so it knows more.
                reason = f"placeholder for a game the registry has as match {holder.match_id}"
                self.report.superseded.append(Held(candidate.source_ref, holder.game_key, reason))
            elif holder.status is not candidate.status:
                self._conflict("games", holder.game_key, "status", holder.status, candidate)
            else:
                self.report.identical += 1
            return
        registry = (
            str(holder.match_id) if holder.match_id is not None else f"none ({holder.status})"
        )
        self._conflict("games", holder.game_key, "match_id", registry, candidate)

    # -- events ----------------------------------------------------------------------

    def _ensure_event(self, candidate: Candidate) -> Event | None:
        ref = candidate.event
        index = self._event_index.get(ref.event_id)
        dates = self._dates.get(ref.event_id)
        if index is None:
            if dates is None:
                reason = (
                    f"event '{ref.event_id}' is not in events.csv and no source dates it: "
                    "add the event row by hand, then run discovery again"
                )
                self.report.held.append(Held(candidate.source_ref, _subject(candidate), reason))
                return None
            event = Event(
                event_id=ref.event_id,
                name=ref.name,
                kind=ref.kind,
                regions=tuple(sorted(self._regions.get(ref.event_id, ()))),
                start_date=dates[0],
                end_date=dates[1],
            )
            self._event_index[ref.event_id] = len(self.draft.events)
            self.draft.events.append(event)
            self.report.new_events.append(event)
            return event
        event = self.draft.events[index]
        last_day = event.end_date or event.start_date
        if dates is not None and dates[1] > last_day:
            self._update_event(index, "end_date", dates[1], candidate)
        return self.draft.events[index]

    def _update_event(self, index: int, column: str, value: Any, candidate: Candidate) -> None:
        event = self.draft.events[index]
        old = getattr(event, column)
        self.draft.events[index] = event.model_copy(update={column: value})
        self._change("events", event.event_id, column, old, value, candidate)

    # -- teams and series ------------------------------------------------------------

    def _resolve_teams(self, candidate: Candidate, ref: SeriesRef, day: date) -> _Teams | None:
        matches = []
        for name in (ref.team_a, ref.team_b):
            match = self.book.lookup(name, day)
            if isinstance(match, TeamProblem):
                self.report.held.append(
                    Held(candidate.source_ref, _subject(candidate), match.reason)
                )
                return None
            matches.append(match)
        if matches[0].team_id == matches[1].team_id:
            reason = f"'{ref.team_a}' and '{ref.team_b}' are the same team ({matches[0].team_id})"
            self.report.held.append(Held(candidate.source_ref, _subject(candidate), reason))
            return None
        return _Teams(matches[0], matches[1])

    def _find_series(
        self, candidate: Candidate, ref: SeriesRef, teams: _Teams
    ) -> Series | Held | None:
        """The registered series this candidate describes, if there is exactly one.

        A side the candidate or the registry leaves open (no region; no stage, or the
        catch-all ``other``) matches anything, so a page that knows only the teams still
        finds the series the feed described in full.
        """
        same_teams = [
            series
            for series in self.draft.series
            if series.event_id == candidate.event.event_id
            and frozenset({series.team_a, series.team_b}) == teams.pair
        ]
        compatible = [
            series
            for series in same_teams
            if (ref.region is None or series.region is None or series.region is ref.region)
            and (ref.stage is None or series.stage in (Stage.OTHER, ref.stage))
        ]
        if len(compatible) <= 1:
            return compatible[0] if compatible else None
        # The same teams met more than once in this event: only the match id could tell
        # which series this game belongs to, and the registry does not have it.
        listed = ", ".join(series.series_id for series in compatible)
        reason = f"cannot tell which series this game belongs to ({listed})"
        return Held(candidate.source_ref, _subject(candidate), reason)

    def _add_series(self, candidate: Candidate, ref: SeriesRef, teams: _Teams) -> Series:
        if ref.region is not None:
            self._allow_region(candidate, ref.region)
        series = Series(
            series_id=self._new_series_id(candidate, ref, teams),
            event_id=candidate.event.event_id,
            region=ref.region,
            # The registry has no "unknown" stage; ``other`` is its catch-all.
            stage=ref.stage or Stage.OTHER,
            team_a=teams.a.team_id,
            team_b=teams.b.team_id,
            format=ref.format,
            status=ref.status_for(ref.format),
            vod=ref.vod,
        )
        self._series_index[series.series_id] = len(self.draft.series)
        self.draft.series.append(series)
        self.report.new_series.append(series)
        return series

    def _new_series_id(self, candidate: Candidate, ref: SeriesRef, teams: _Teams) -> str:
        """``<event>[-<region>][-<stage>]``, plus the teams when that alone is not unique.

        ``ns-week-01-na-finals`` for a week's only NA final; ``open-1-on-stream-a-b`` when
        the event has several series of that stage. A numeric suffix settles what is left
        (the same teams meeting twice in one stage).
        """
        parts = [candidate.event.event_id]
        if ref.region is not None:
            parts.append(ref.region.lower())
        if ref.stage is not None:
            parts.append(ref.stage.replace("_", "-"))
        slot = (candidate.event.event_id, ref.region, ref.stage)
        if len(parts) == 1 or len(self._crowded[slot]) > 1:
            parts += [teams.a.team_id, teams.b.team_id]
        base = "-".join(parts)
        series_id, suffix = base, 1
        while series_id in self._series_index:
            suffix += 1
            series_id = f"{base}-{suffix}"
        return series_id

    def _crowded_slots(
        self, candidates: Sequence[Candidate]
    ) -> dict[tuple[str, Region | None, Stage | None], set[frozenset[str]]]:
        """Team pairs per (event, region, stage), from the registry and this run.

        Lookups here are read-only, so a name that will be held later costs nothing.
        """
        slots: dict[tuple[str, Region | None, Stage | None], set[frozenset[str]]] = defaultdict(set)
        for series in self.draft.series:
            slots[(series.event_id, series.region, series.stage)].add(
                frozenset({series.team_a, series.team_b})
            )
        starts = {event.event_id: event.start_date for event in self.draft.events}
        for candidate in candidates:
            ref = candidate.series
            dates = self._dates.get(candidate.event.event_id)
            day = starts.get(candidate.event.event_id) or (dates[0] if dates else None)
            if ref is None or day is None:
                continue
            found = [self.book.lookup(name, day) for name in (ref.team_a, ref.team_b)]
            pair = frozenset(m.team_id for m in found if isinstance(m, TeamMatch))
            if len(pair) == 2:
                slots[(candidate.event.event_id, ref.region, ref.stage)].add(pair)
        return slots

    def _reconcile_series(self, series: Series, ref: SeriesRef, candidate: Candidate) -> None:
        """Fill what the registered series leaves open; report what it contradicts."""
        index = self._series_index[series.series_id]
        updates: dict[str, Any] = {}
        if ref.region is not None and series.region is None:
            self._allow_region(candidate, ref.region)
            updates["region"] = ref.region
        elif ref.region is not None and series.region is not ref.region:
            self._conflict("series", series.series_id, "region", series.region or "", candidate)
        if ref.stage is not None and series.stage is not ref.stage:
            self._conflict("series", series.series_id, "stage", series.stage, candidate, ref.stage)
        if ref.format is not SeriesFormat.UNKNOWN:
            if series.format is SeriesFormat.UNKNOWN:
                updates["format"] = ref.format
            elif series.format is not ref.format:
                self._conflict(
                    "series", series.series_id, "format", series.format, candidate, ref.format
                )
        if ref.vod is not None and series.vod is None:
            updates["vod"] = ref.vod
        status = ref.status_for(_known_format(series, ref))
        if (
            series.status in _OPEN_STATUSES
            and status is not series.status
            and status is not SeriesStatus.SCHEDULED
        ):
            updates["status"] = status
        for column, value in updates.items():
            self._change(
                "series", series.series_id, column, getattr(series, column), value, candidate
            )
        if updates:
            self.draft.series[index] = series.model_copy(update=updates)

    def _allow_region(self, candidate: Candidate, region: Region) -> None:
        """Keep the event's region list a superset of its series' regions, if it has one."""
        index = self._event_index[candidate.event.event_id]
        event = self.draft.events[index]
        if event.regions and region not in event.regions:
            self._update_event(index, "regions", tuple(sorted({*event.regions, region})), candidate)

    # -- games -----------------------------------------------------------------------

    def _add_game(self, candidate: Candidate, series_id: str | None, teams: _Teams | None) -> None:
        if series_id is not None:
            key = f"{series_id}-g{candidate.game_number}"
        else:
            key = f"{candidate.event.event_id}-m{candidate.match_id}"
        if key in self._game_by_key:
            holder = self.draft.games[self._game_by_key[key]]
            registry = f"game {holder.game_number} of {holder.series_id}"
            self._conflict("games", key, "game_key", registry, candidate, "a new game")
            return
        amber, sapphire = (None, None)
        if teams is not None:
            # A known team may still gain an alias here (a spelling matched by its slug).
            self.book.commit(teams.a)
            self.book.commit(teams.b)
            amber, sapphire = teams.on_sides(candidate.team_a_side)
        game = Game(
            game_key=key,
            event_id=candidate.event.event_id,
            series_id=series_id,
            game_number=candidate.game_number,
            match_id=candidate.match_id,
            amber_team=amber,
            sapphire_team=sapphire,
            status=candidate.status,
            source=candidate.source,
            source_ref=candidate.source_ref,
            vod=candidate.vod,
            note=candidate.note,
        )
        self._index_game(len(self.draft.games), game)
        self.draft.games.append(game)
        self.report.new_games.append(game)

    def _attach(self, index: int, candidate: Candidate, ref: SeriesRef, teams: _Teams) -> None:
        """Give an ungrouped game its series, number and teams; the key stays."""
        game = self.draft.games[index]
        found = self._find_series(candidate, ref, teams)
        if isinstance(found, Held):
            self.report.held.append(found)
            return
        if found is not None:
            holder = self._game_by_slot.get((found.series_id, candidate.game_number))
            if holder is not None:
                registry = str(self.draft.games[holder].match_id)
                key = self.draft.games[holder].game_key
                self._conflict("games", key, "match_id", registry, candidate)
                return
            self._reconcile_series(found, ref, candidate)
        series = found or self._add_series(candidate, ref, teams)
        amber, sapphire = teams.on_sides(candidate.team_a_side)
        self.book.commit(teams.a)
        self.book.commit(teams.b)
        updates: dict[str, Any] = {
            "series_id": series.series_id,
            "game_number": candidate.game_number,
            "amber_team": amber,
            "sapphire_team": sapphire,
        }
        if game.vod is None and candidate.vod is not None:
            updates["vod"] = candidate.vod
        self._update_game(index, updates, candidate)

    def _fill_game(
        self,
        index: int,
        candidate: Candidate,
        teams: _Teams | None,
        *,
        count_identical: bool = True,
    ) -> None:
        """Fill a registered game's blank sides and link; contradicting sides are a conflict."""
        game = self.draft.games[index]
        updates: dict[str, Any] = {}
        amber, sapphire = teams.on_sides(candidate.team_a_side) if teams else (None, None)
        if amber is not None and sapphire is not None:
            if game.amber_team is None and game.sapphire_team is None:
                updates.update(amber_team=amber, sapphire_team=sapphire)
            elif game.amber_team != amber:
                registry = f"amber {game.amber_team}, sapphire {game.sapphire_team}"
                found = f"amber {amber}, sapphire {sapphire}"
                self._conflict("games", game.game_key, "sides", registry, candidate, found)
        if game.vod is None and candidate.vod is not None:
            updates["vod"] = candidate.vod
        if updates:
            self._update_game(index, updates, candidate)
        elif count_identical:
            self.report.identical += 1

    def _update_game(self, index: int, updates: dict[str, Any], candidate: Candidate) -> None:
        game = self.draft.games[index]
        for column, value in updates.items():
            if getattr(game, column) != value:
                self._change(
                    "games", game.game_key, column, getattr(game, column), value, candidate
                )
        updated = game.model_copy(update=updates)
        self.draft.games[index] = updated
        self._index_game(index, updated)

    def _index_game(self, index: int, game: Game) -> None:
        self._game_by_key[game.game_key] = index
        if game.match_id is not None:
            self._game_by_match[game.match_id] = index
        if game.series_id is not None and game.game_number is not None:
            self._game_by_slot[(game.series_id, game.game_number)] = index

    # -- reporting -------------------------------------------------------------------

    def _change(
        self, table: str, key: str, column: str, old: Any, new: Any, candidate: Candidate
    ) -> None:
        self.report.changes.append(
            Change(table, key, column, _cell(old), _cell(new), candidate.source_ref)
        )

    def _conflict(
        self,
        table: str,
        key: str,
        column: str,
        registry: str,
        candidate: Candidate,
        found: str | None = None,
    ) -> None:
        value = found if found is not None else _candidate_value(candidate, column)
        conflict = Conflict(table, key, column, registry, value, candidate.source_ref)
        if conflict not in self._seen_conflicts:
            self._seen_conflicts.add(conflict)
            self.report.conflicts.append(conflict)


def _candidate_value(candidate: Candidate, column: str) -> str:
    if column == "event_id":
        return candidate.event.event_id
    if column == "region" and candidate.series is not None:
        return _cell(candidate.series.region)
    return _cell(getattr(candidate, column))


def _cell(value: Any) -> str:
    """A value as it would read in the CSV."""
    if value is None:
        return ""
    if isinstance(value, tuple):
        return ";".join(str(item) for item in value)
    return str(value)


def _subject(candidate: Candidate) -> str:
    """Short description of a candidate for messages about games that have no key yet."""
    what = f"match {candidate.match_id}" if candidate.match_id is not None else "placeholder"
    if candidate.series is None:
        return f"{candidate.event.event_id}: {what}"
    teams = f"{candidate.series.team_a} vs {candidate.series.team_b}"
    return f"{candidate.event.event_id}: {teams}, game {candidate.game_number} ({what})"


def _date_ranges(candidates: Iterable[Candidate]) -> dict[str, tuple[date, date]]:
    """First and last dated game per event, over the whole run."""
    ranges: dict[str, tuple[date, date]] = {}
    for candidate in candidates:
        day = candidate.played_on
        if day is None:
            continue
        first, last = ranges.get(candidate.event.event_id, (day, day))
        ranges[candidate.event.event_id] = (min(first, day), max(last, day))
    return ranges


def _event_regions(candidates: Iterable[Candidate]) -> dict[str, set[Region]]:
    regions: dict[str, set[Region]] = defaultdict(set)
    for candidate in candidates:
        if candidate.series is not None and candidate.series.region is not None:
            regions[candidate.event.event_id].add(candidate.series.region)
    return regions

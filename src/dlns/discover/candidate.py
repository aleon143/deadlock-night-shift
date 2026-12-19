"""The record every discovery adapter produces: one game as a source describes it.

A candidate carries source spellings (team names, labels), not registry ids. Turning names
into ``team_id``s and deciding keys happens once, in :mod:`dlns.discover.merge`, so every
adapter is held to the same rules.
"""

from dataclasses import dataclass
from datetime import date

from dlns.domain.sides import Side
from dlns.registry.enums import (
    EventKind,
    GameStatus,
    Region,
    SeriesFormat,
    SeriesStatus,
    Source,
    Stage,
)


def week_event(week: int) -> "EventRef":
    """The weekly event: each week is one Night Shift, "Night Shift #NN" (owner, 2026-12-18)."""
    return EventRef(f"ns-week-{week:02d}", f"Night Shift #{week:02d}", EventKind.WEEK)


@dataclass(frozen=True, slots=True)
class EventRef:
    """The event a game belongs to. Dates are not here: most sources do not state them."""

    event_id: str
    name: str
    kind: EventKind


@dataclass(frozen=True, slots=True)
class SeriesRef:
    """A series as the source describes it; ``None`` means the source does not say.

    ``format`` is set only from explicit evidence (a stated best-of), never from the number
    of games listed.
    """

    team_a: str
    team_b: str
    region: Region | None = None
    stage: Stage | None = None
    format: SeriesFormat = SeriesFormat.UNKNOWN
    status: SeriesStatus = SeriesStatus.COMPLETED
    vod: str | None = None
    # Game numbers the source lists only as placeholders (no match id). ``status`` leaves them
    # out; :meth:`status_for` weighs them once the series' format is known.
    placeholder_games: tuple[int, ...] = ()

    def status_for(self, series_format: SeriesFormat) -> SeriesStatus:
        """The status once placeholders are weighed against the series' format.

        A placeholder within the format (or any, for an unknown format) is a game without data,
        so the result can't be settled. One numbered past the format is a stray row and changes
        nothing (events-regions r3).
        """
        limit = series_format.max_games
        if any(limit is None or number <= limit for number in self.placeholder_games):
            return SeriesStatus.UNRESOLVED
        return self.status


@dataclass(frozen=True, slots=True)
class Candidate:
    """One game found by an adapter.

    ``match_id`` is ``None`` for a source placeholder (a forfeit or a game without data);
    such a candidate must name its series and game number, the only way left to identify
    it. ``team_a_side`` is the side ``series.team_a`` played, when the source records it.
    ``played_on`` is the UTC day of the game when the source gives one; it dates new events.
    """

    source: Source
    source_ref: str
    event: EventRef
    match_id: int | None
    status: GameStatus = GameStatus.PENDING_API
    series: SeriesRef | None = None
    game_number: int | None = None
    team_a_side: Side | None = None
    played_on: date | None = None
    vod: str | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if self.match_id is not None and self.match_id <= 0:
            raise ValueError(
                f"{self.source_ref}: match_id {self.match_id} is a source placeholder; "
                "pass match_id=None and say so in the note"
            )
        if self.match_id is None and (self.series is None or self.game_number is None):
            raise ValueError(
                f"{self.source_ref}: a game without match_id needs a series and a game number"
            )
        if self.series is None and (self.game_number is not None or self.team_a_side is not None):
            raise ValueError(f"{self.source_ref}: game number and side need a series")

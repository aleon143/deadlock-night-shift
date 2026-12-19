"""One pydantic model per registry CSV file; field order is the CSV column order.

Models check types and single-value formats only. Rules that combine columns or rows
(required fields per status, references, uniqueness) live in :mod:`dlns.registry.validation`,
so every broken rule of a row is reported, not just the first. Team columns are plain text
for the same reason: the validator explains an unknown team and suggests the id an alias
points to.
"""

import re
from datetime import date, datetime, timedelta
from typing import Annotated, Any, ClassVar

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    model_validator,
)

from dlns.domain.sides import Side
from dlns.registry.enums import (
    DraftKind,
    EventKind,
    GameStatus,
    NoteSource,
    Region,
    SeriesFormat,
    SeriesStatus,
    Source,
    Stage,
)

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
GAME_KEY_RE = re.compile(r"^(?P<prefix>[a-z0-9]+(?:-[a-z0-9]+)*)-(?P<kind>[gm])(?P<number>[0-9]+)$")
ISO_WEEK_PATTERN = r"^[0-9]{4}-W(0[1-9]|[1-4][0-9]|5[0-3])$"

Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
Text = Annotated[str, StringConstraints(min_length=1)]
Url = Annotated[str, StringConstraints(pattern=r"^https?://\S+$")]
IsoWeek = Annotated[str, StringConstraints(pattern=ISO_WEEK_PATTERN)]
GameKey = Annotated[str, StringConstraints(pattern=GAME_KEY_RE.pattern)]


def _positive_match_id(value: int) -> int:
    if value <= 0:
        raise ValueError(
            "match ids are positive; a negative or zero id is a source placeholder: "
            "leave match_id blank and use status forfeit or unavailable"
        )
    return value


def _require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("must be in UTC (end with Z or +00:00)")
    return value


def _split_list(value: object) -> object:
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(";") if part.strip())
    return () if value is None else value


#: Highest game number accepted; far above any series, low enough to catch a pasted match id.
MAX_GAME_NUMBER = 99

GameNumber = Annotated[int, Field(ge=1, le=MAX_GAME_NUMBER)]
MatchId = Annotated[int, AfterValidator(_positive_match_id)]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_require_utc)]
RegionList = Annotated[tuple[Region, ...], BeforeValidator(_split_list)]


class CsvModel(BaseModel):
    """Base for registry rows: blank cells mean "no value", whitespace is trimmed."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    list_separator: ClassVar[str] = ";"

    @model_validator(mode="before")
    @classmethod
    def _blank_cells_to_none(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return {
                key: None if isinstance(value, str) and not value.strip() else value
                for key, value in data.items()
            }
        return data

    @classmethod
    def columns(cls) -> tuple[str, ...]:
        """CSV header of this table, in order."""
        return tuple(cls.model_fields)

    def to_csv_row(self) -> dict[str, str]:
        """Serialize to CSV cells (blank for ``None``, ``;`` between list items)."""
        cells: dict[str, str] = {}
        for key, value in self.model_dump(mode="json").items():
            if value is None:
                cells[key] = ""
            elif isinstance(value, bool):
                cells[key] = "true" if value else "false"
            elif isinstance(value, list):
                cells[key] = self.list_separator.join(str(item) for item in value)
            else:
                cells[key] = str(value)
        return cells


class Event(CsvModel):
    """A Night Shift week, shift or open tournament (``events.csv``)."""

    event_id: Slug
    name: Text
    kind: EventKind
    regions: RegionList = ()
    start_date: date
    end_date: date | None = None

    @model_validator(mode="after")
    def _end_not_before_start(self) -> "Event":
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        return self


class Series(CsvModel):
    """A best-of series between two teams (``series.csv``)."""

    series_id: Slug
    event_id: Slug
    region: Region | None = None
    stage: Stage
    team_a: Text
    team_b: Text
    format: SeriesFormat
    status: SeriesStatus
    awarded_winner: Text | None = None
    vod: Url | None = None


class Game(CsvModel):
    """One game: grouped in a series, or ungrouped within an event (``games.csv``)."""

    game_key: GameKey
    event_id: Slug
    series_id: Slug | None = None
    game_number: GameNumber | None = None
    match_id: MatchId | None = None
    amber_team: Text | None = None
    sapphire_team: Text | None = None
    status: GameStatus
    source: Source
    source_ref: Text | None = None
    vod: Url | None = None
    reported_winner: Side | None = None
    note: Text | None = None

    @property
    def is_grouped(self) -> bool:
        """True when the game belongs to a series."""
        return self.series_id is not None

    def team_on(self, side: Side) -> str | None:
        """Team id that played ``side``, if known."""
        return self.amber_team if side is Side.AMBER else self.sapphire_team


class Team(CsvModel):
    """A team identity (``teams.csv``)."""

    team_id: Slug
    display_name: Text


class TeamAlias(CsvModel):
    """A name a team was known by, valid between two dates inclusive (``team_aliases.csv``)."""

    alias: Text
    team_id: Slug
    valid_from: date | None = None
    valid_to: date | None = None

    def is_valid_on(self, day: date) -> bool:
        """True if the alias was in use on ``day`` (blank bounds are open)."""
        after_start = self.valid_from is None or self.valid_from <= day
        before_end = self.valid_to is None or day <= self.valid_to
        return after_start and before_end


class Player(CsvModel):
    """A player identity keyed by Steam account id (``players.csv``)."""

    account_id: PositiveInt
    handle: Text


class Patch(CsvModel):
    """A game patch with the UTC moment it went live (``patches.csv``)."""

    patch_id: Slug
    label: Text
    effective_utc: UtcDatetime
    build_id: PositiveInt | None = None
    notes_url: Url | None = None
    is_gameplay: bool


class FetchState(CsvModel):
    """API fetch bookkeeping for one game (``fetch_state.csv``, written by ``sync``)."""

    game_key: GameKey
    attempts: NonNegativeInt = 0
    consecutive_failed_weeks: NonNegativeInt = 0
    last_attempt_week: IsoWeek | None = None
    next_retry_utc: UtcDatetime | None = None
    last_error: Text | None = None

    @model_validator(mode="after")
    def _failures_within_attempts(self) -> "FetchState":
        if self.consecutive_failed_weeks > self.attempts:
            raise ValueError("consecutive_failed_weeks is larger than attempts")
        return self


class SourceNote(CsvModel):
    """Where an outside source disagrees with the registry about a match (``source_notes.csv``).

    Optional file: a registry without it simply has no notes. The note is shown on the match
    page and listed on the coverage page.
    """

    match_id: MatchId
    source: NoteSource
    note: Text


class Draft(CsvModel):
    """One ban or pick of a game's draft (``drafts.csv``, written by ``tools/fetch_drafts.py``).

    Optional file. ``order`` is the draft step (1..N) or blank when SLMN.GG gave no order; it is
    all numbered or all blank within one match.
    """

    match_id: MatchId
    order: Annotated[int, Field(ge=1)] | None = None
    side: Side
    kind: DraftKind
    hero_id: PositiveInt


def default_fetch_state(game_key: str) -> FetchState:
    """State of a game that has never been attempted."""
    return FetchState(game_key=game_key)

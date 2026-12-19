"""Closed vocabularies used in the registry CSV files."""

from enum import StrEnum


class EventKind(StrEnum):
    """What sort of Night Shift event an event row describes."""

    WEEK = "week"
    SHIFT = "shift"
    OPEN = "open"
    OTHER = "other"


class Region(StrEnum):
    """Region a series is played in."""

    EU = "EU"
    NA = "NA"
    APAC = "APAC"
    SA = "SA"
    GLOBAL = "GLOBAL"


class Stage(StrEnum):
    """Normalized stage of a series within its event."""

    QUALIFIER = "qualifier"
    GROUP_STAGE = "group_stage"
    CHALLENGER = "challenger"
    ON_STREAM = "on_stream"
    PLAYOFFS = "playoffs"
    FINALS = "finals"
    OTHER = "other"


class SeriesFormat(StrEnum):
    """Best-of format of a series; ``unknown`` when no source states it."""

    BO1 = "bo1"
    BO3 = "bo3"
    BO5 = "bo5"
    UNKNOWN = "unknown"

    @property
    def wins_needed(self) -> int | None:
        """Game wins that decide the series, or ``None`` for an unknown format."""
        return _WINS_NEEDED.get(self)

    @property
    def max_games(self) -> int | None:
        """Largest game number the format allows, or ``None`` for an unknown format."""
        wins = self.wins_needed
        return None if wins is None else 2 * wins - 1


_WINS_NEEDED = {SeriesFormat.BO1: 1, SeriesFormat.BO3: 2, SeriesFormat.BO5: 3}


class SeriesStatus(StrEnum):
    """Progress of a series as recorded by a person."""

    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    UNRESOLVED = "unresolved"


class GameStatus(StrEnum):
    """Lifecycle of one game (plan §9, game status table)."""

    PENDING_API = "pending_api"
    ELIGIBLE = "eligible"
    ELIGIBLE_NO_SIDES = "eligible_no_sides"
    FORFEIT = "forfeit"
    UNAVAILABLE = "unavailable"
    REJECTED = "rejected"


class Source(StrEnum):
    """Discovery adapter that produced a game row (plan §10)."""

    DLNS_REPO = "dlns_repo"
    DLNS_WEEK_PAGES = "dlns_week_pages"
    MANUAL = "manual"


class NoteSource(StrEnum):
    """Outside source a ``source_notes.csv`` row compares the registry with."""

    DLNS_STATS = "dlns-stats"


class DraftKind(StrEnum):
    """Whether a ``drafts.csv`` row is a ban or a pick."""

    BAN = "ban"
    PICK = "pick"

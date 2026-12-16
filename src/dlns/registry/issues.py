"""Typed validation findings with a file and line, so a reviewer can jump to the row."""

from dataclasses import dataclass
from enum import StrEnum


class Severity(StrEnum):
    """Errors block a registry change; diagnostics are reported but allowed."""

    ERROR = "error"
    DIAGNOSTIC = "diagnostic"


class IssueCode(StrEnum):
    """Stable machine-readable identifier of each rule."""

    MISSING_FILE = "missing-file"
    BAD_HEADER = "bad-header"
    BAD_VALUE = "bad-value"
    DUPLICATE_KEY = "duplicate-key"
    DUPLICATE_MATCH_ID = "duplicate-match-id"
    DUPLICATE_GAME_NUMBER = "duplicate-game-number"
    UNKNOWN_REFERENCE = "unknown-reference"
    UNKNOWN_TEAM = "unknown-team"
    BAD_GAME_KEY = "bad-game-key"
    GAME_RENUMBERED = "game-renumbered"
    STATUS_FIELDS = "status-fields"
    UNGROUPED_GAME = "ungrouped-game"
    TEAM_NOT_IN_SERIES = "team-not-in-series"
    SAME_TEAM_TWICE = "same-team-twice"
    REGION_NOT_IN_EVENT = "region-not-in-event"
    BAD_DATE_RANGE = "bad-date-range"
    ALIAS_OVERLAP = "alias-overlap"
    ALIAS_SHADOWS_TEAM = "alias-shadows-team"
    BAD_FETCH_STATE = "bad-fetch-state"
    GAME_NUMBER_GAP = "game-number-gap"
    GAME_NUMBER_OVER_FORMAT = "game-number-over-format"
    FORFEIT_WITHOUT_AWARD = "forfeit-without-award"


@dataclass(frozen=True, slots=True)
class Issue:
    """One finding. ``line`` is the 1-based line in the CSV file (header is line 1)."""

    severity: Severity
    code: IssueCode
    file: str
    line: int | None
    message: str

    def __str__(self) -> str:
        where = self.file if self.line is None else f"{self.file}:{self.line}"
        return f"{where}: {self.severity}: {self.message} [{self.code}]"


def error(code: IssueCode, file: str, line: int | None, message: str) -> Issue:
    """Build an error-severity issue."""
    return Issue(Severity.ERROR, code, file, line, message)


def diagnostic(code: IssueCode, file: str, line: int | None, message: str) -> Issue:
    """Build a diagnostic-severity issue."""
    return Issue(Severity.DIAGNOSTIC, code, file, line, message)

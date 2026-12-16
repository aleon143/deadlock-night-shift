"""Lookups shared by the validation rules, built once per run."""

from collections import Counter
from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from dlns.registry.csvio import Row
from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import Registry
from dlns.registry.models import CsvModel, Event, Game, Series
from dlns.registry.teams import TeamResolver


@dataclass(frozen=True)
class Context:
    """Registry plus indexes by key (the first row wins when a key is duplicated)."""

    registry: Registry
    events: dict[str, Event]
    series: dict[str, Series]
    games: dict[str, Game]
    teams: TeamResolver
    incomplete: frozenset[str]

    @classmethod
    def build(cls, registry: Registry) -> "Context":
        """Index ``registry`` for lookups."""
        return cls(
            registry=registry,
            events=_index(registry.events, lambda e: e.event_id),
            series=_index(registry.series, lambda s: s.series_id),
            games=_index(registry.games, lambda g: g.game_key),
            teams=TeamResolver(
                (row.value for row in registry.teams),
                (row.value for row in registry.team_aliases),
            ),
            incomplete=frozenset(issue.file for issue in registry.load_issues),
        )

    def is_missing(self, key: str, index: Mapping[str, object], file: str) -> bool:
        """True if ``key`` is absent from ``index`` and that is worth reporting.

        A file with parse problems is incomplete, so missing keys there are not reported
        again: fixing the parse problem first avoids a cascade of follow-on errors.
        """
        return key not in index and file not in self.incomplete

    def event_date(self, event_id: str) -> date | None:
        """Start date of an event, used as "the day" for alias lookups."""
        event = self.events.get(event_id)
        return None if event is None else event.start_date

    def team_issue(
        self, value: str, event_id: str, file: str, line: int, column: str
    ) -> Issue | None:
        """Explain a team column value that is not a team id, suggesting an alias match."""
        if self.teams.is_team(value) or "teams.csv" in self.incomplete:
            return None
        day = self.event_date(event_id)
        suggestion = None if day is None else self.teams.resolve(value, day)
        message = f"{column}: '{value}' is not a team_id in teams.csv"
        if suggestion is not None:
            message += f"; on {day} this name means '{suggestion}', write that instead"
        return error(IssueCode.UNKNOWN_TEAM, file, line, message)


def _index[K: Hashable, V: CsvModel](rows: Iterable[Row[V]], key: Callable[[V], K]) -> dict[K, V]:
    index: dict[K, V] = {}
    for row in rows:
        index.setdefault(key(row.value), row.value)
    return index


def duplicate_issues[M: CsvModel](
    rows: Iterable[Row[M]],
    key: Callable[[M], Hashable | None],
    *,
    file: str,
    code: IssueCode,
    label: str,
) -> list[Issue]:
    """One error per row whose (non-``None``) key already appeared on an earlier row."""
    materialized = list(rows)
    counts = Counter(k for row in materialized if (k := key(row.value)) is not None)
    first_line: dict[Hashable, int] = {}
    issues = []
    for row in materialized:
        k = key(row.value)
        if k is None or counts[k] < 2:
            continue
        if k in first_line:
            message = f"{label} {k} is already used on line {first_line[k]}"
            issues.append(error(code, file, row.line, message))
        else:
            first_line[k] = row.line
    return issues

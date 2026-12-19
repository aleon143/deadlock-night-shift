"""Load the whole curated registry (``data/nightshift/``) into typed rows."""

from dataclasses import dataclass
from pathlib import Path

from dlns.registry.csvio import Row, TableSpec, read_table
from dlns.registry.issues import Issue
from dlns.registry.models import (
    CsvModel,
    Draft,
    Event,
    FetchState,
    Game,
    Patch,
    Player,
    Series,
    SourceNote,
    Team,
    TeamAlias,
)

EVENTS = TableSpec("events.csv", Event)
SERIES = TableSpec("series.csv", Series)
GAMES = TableSpec("games.csv", Game)
TEAMS = TableSpec("teams.csv", Team)
TEAM_ALIASES = TableSpec("team_aliases.csv", TeamAlias)
PLAYERS = TableSpec("players.csv", Player)
PATCHES = TableSpec("patches.csv", Patch)
FETCH_STATE = TableSpec("fetch_state.csv", FetchState)
SOURCE_NOTES = TableSpec("source_notes.csv", SourceNote)
DRAFTS = TableSpec("drafts.csv", Draft)

#: Tables a registry may leave out; a missing optional file loads as no rows, not an issue.
OPTIONAL_TABLES = frozenset({SOURCE_NOTES.filename, DRAFTS.filename})


@dataclass(frozen=True)
class Registry:
    """Every registry table, plus the issues found while parsing the files.

    Rows that failed to parse are absent from the tables and present in ``load_issues``.
    """

    root: Path
    events: tuple[Row[Event], ...]
    series: tuple[Row[Series], ...]
    games: tuple[Row[Game], ...]
    teams: tuple[Row[Team], ...]
    team_aliases: tuple[Row[TeamAlias], ...]
    players: tuple[Row[Player], ...]
    patches: tuple[Row[Patch], ...]
    fetch_state: tuple[Row[FetchState], ...]
    source_notes: tuple[Row[SourceNote], ...]
    drafts: tuple[Row[Draft], ...]
    load_issues: tuple[Issue, ...]


def load_registry(path: Path | str) -> Registry:
    """Read every registry CSV under ``path``. Never raises on bad content."""
    root = Path(path)
    issues: list[Issue] = []

    def load[M: CsvModel](spec: TableSpec[M]) -> tuple[Row[M], ...]:
        if spec.filename in OPTIONAL_TABLES and not (root / spec.filename).is_file():
            return ()
        rows, found = read_table(root, spec)
        issues.extend(found)
        return tuple(rows)

    return Registry(
        root=root,
        events=load(EVENTS),
        series=load(SERIES),
        games=load(GAMES),
        teams=load(TEAMS),
        team_aliases=load(TEAM_ALIASES),
        players=load(PLAYERS),
        patches=load(PATCHES),
        fetch_state=load(FETCH_STATE),
        source_notes=load(SOURCE_NOTES),
        drafts=load(DRAFTS),
        load_issues=tuple(issues),
    )

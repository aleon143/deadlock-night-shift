"""A temporary registry, raw archive and output path around the three real fixture matches.

* 152324662 and 152343093: Night Shift #06 APAC finals, ``eligible`` (AUSKR amber, Team Focus
  sapphire);
* 38787362: Night Shift week 1, registered as an ungrouped ``eligible_no_sides`` game.
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pytest

from dlns.build import BuildReport, build_database
from dlns.registry.csvio import write_table
from dlns.registry.enums import NoteSource
from dlns.registry.loader import (
    DRAFTS,
    EVENTS,
    FETCH_STATE,
    GAMES,
    PATCHES,
    PLAYERS,
    SERIES,
    SOURCE_NOTES,
    TEAM_ALIASES,
    TEAMS,
)
from dlns.registry.models import Draft, Event, Game, Patch, Series, SourceNote, Team

ROOT = Path(__file__).resolve().parents[2]
MATCH_FIXTURES = ROOT / "tests" / "fixtures" / "matches"
PINNED_HEROES = ROOT / "data" / "assets" / "heroes.json"

M1, M2, WEEK1 = 152324662, 152343093, 38787362
FINALS = "shift06-apac-finals"

Payload = dict[str, Any]


def load_payload(match_id: int) -> Payload:
    """A fresh, mutable copy of a fixture payload."""
    payload: Payload = json.loads((MATCH_FIXTURES / f"{match_id}.json").read_bytes())
    return payload


def finals_game(number: int, match_id: int, amber: str = "auskr", **changes: Any) -> Game:
    """A grouped game of the finals; the other team plays sapphire."""
    sapphire = "team-focus" if amber == "auskr" else "auskr"
    values = {
        "game_key": f"{FINALS}-g{number}",
        "event_id": "shift06-apac",
        "series_id": FINALS,
        "game_number": number,
        "match_id": match_id,
        "amber_team": amber,
        "sapphire_team": sapphire,
        "status": "eligible",
        "source": "manual",
        "source_ref": "broadcast VOD",
    }
    return Game.model_validate(values | changes)


def default_games() -> list[Game]:
    """The two finals games plus the week 1 game without teams."""
    return [
        finals_game(1, M1),
        finals_game(2, M2),
        Game.model_validate(
            {
                "game_key": f"ns-week-01-m{WEEK1}",
                "event_id": "ns-week-01",
                "match_id": WEEK1,
                "status": "eligible_no_sides",
                "source": "dlns_repo",
                "source_ref": "matches.json#/flat/0",
            }
        ),
    ]


@dataclass
class Workspace:
    """Build inputs under a temporary directory, editable before each build."""

    root: Path
    games: list[Game] = field(default_factory=default_games)
    patches: list[Patch] = field(default_factory=list)
    heroes_path: Path = PINNED_HEROES
    drafts: list[Draft] = field(default_factory=list)

    @property
    def registry_dir(self) -> Path:
        return self.root / "registry"

    @property
    def archive_dir(self) -> Path:
        return self.root / "archive"

    @property
    def output(self) -> Path:
        return self.root / "out" / "dlns.duckdb"

    def archive(self, payload: Payload, match_id: int | None = None) -> None:
        """Store ``payload`` the way sync does: gzipped JSON named after the match id."""
        name = match_id if match_id is not None else payload["match_info"]["match_id"]
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        data = gzip.compress(json.dumps(payload).encode("utf-8"), mtime=0)
        (self.archive_dir / f"{name}.json.gz").write_bytes(data)

    def write_registry(self) -> None:
        self.registry_dir.mkdir(parents=True, exist_ok=True)
        events = [
            Event.model_validate(
                {
                    "event_id": "shift06-apac",
                    "name": "Night Shift #06 APAC",
                    "kind": "shift",
                    "regions": "APAC",
                    "start_date": "2026-12-11",
                }
            ),
            Event.model_validate(
                {
                    "event_id": "ns-week-01",
                    "name": "Night Shift Week 1",
                    "kind": "week",
                    "regions": "NA;EU",
                    "start_date": "2025-08-14",
                }
            ),
        ]
        teams = [
            Team(team_id="auskr", display_name="AUSKR"),
            Team(team_id="team-focus", display_name="Team Focus"),
        ]
        series = [
            Series.model_validate(
                {
                    "series_id": FINALS,
                    "event_id": "shift06-apac",
                    "region": "APAC",
                    "stage": "finals",
                    "team_a": "auskr",
                    "team_b": "team-focus",
                    "format": "unknown",
                    "status": "completed",
                }
            )
        ]
        write_table(self.registry_dir, EVENTS, events)
        write_table(self.registry_dir, TEAMS, teams)
        write_table(self.registry_dir, SERIES, series)
        write_table(self.registry_dir, GAMES, self.games)
        write_table(self.registry_dir, PATCHES, self.patches)
        for empty in (TEAM_ALIASES, PLAYERS, FETCH_STATE):
            write_table(self.registry_dir, empty, [])
        # One source note on M1 whenever its game is registered, so builds load the table.
        note = SourceNote(match_id=M1, source=NoteSource.DLNS_STATS, note="test note")
        has_m1 = any(g.match_id == M1 for g in self.games)
        write_table(self.registry_dir, SOURCE_NOTES, [note] if has_m1 else [])
        write_table(self.registry_dir, DRAFTS, self.drafts)

    def build(self) -> BuildReport:
        """Write the registry as currently configured and run the build."""
        self.write_registry()
        return build_database(
            self.output,
            registry_dir=self.registry_dir,
            archive_dir=self.archive_dir,
            heroes_path=self.heroes_path,
        )

    def connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.output), read_only=True)


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """Inputs with the three fixture matches archived; nothing built yet."""
    space = Workspace(tmp_path)
    for match_id in (M1, M2, WEEK1):
        space.archive(load_payload(match_id))
    return space


@pytest.fixture(scope="session")
def built_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The default workspace built once; tests that only read share it."""
    space = Workspace(tmp_path_factory.mktemp("built"))
    for match_id in (M1, M2, WEEK1):
        space.archive(load_payload(match_id))
    space.build()
    return space.output


Query = Callable[..., list[tuple[Any, ...]]]


@pytest.fixture
def query(built_path: Path) -> Query:
    """Run a query against the shared built database and return every row."""

    def run(sql: str, *params: object) -> list[tuple[Any, ...]]:
        with duckdb.connect(str(built_path), read_only=True) as con:
            return con.execute(sql, list(params)).fetchall()

    return run

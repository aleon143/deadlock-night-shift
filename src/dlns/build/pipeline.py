"""The build: registry + raw archive + pinned assets → a fresh DuckDB file.

``build_database`` is a pure function of its inputs (plan §10): it reads files, never the
network, and writes the database under a temporary name that replaces the target only when
every step has succeeded. A failed build therefore leaves the previous database untouched.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from dlns.api import MatchInfo
from dlns.build.archive import read_archived_match
from dlns.build.errors import BuildError
from dlns.build.heroes import PinnedHero, load_pinned_heroes
from dlns.build.insert import insert_rows
from dlns.build.patches import patch_of_match
from dlns.build.roster import insert_roster_spells
from dlns.build.rows import COLUMNS, Row, match_rows, objective_kind_rows
from dlns.db import create_database
from dlns.db.registry_rows import insert_registry
from dlns.registry import Registry, errors_only, load_registry, validate_registry
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game

COUNTED_STATUSES = frozenset({GameStatus.ELIGIBLE, GameStatus.ELIGIBLE_NO_SIDES})
"""Statuses whose match counts in statistics; only these are read from the archive."""

#: Derived tables filled from match payloads, in foreign-key order.
MATCH_TABLES = (
    "match",
    "match_side",
    "player_match",
    "snapshot",
    "objective",
    "mid_boss",
    "death",
    "pause",
)


@dataclass(frozen=True, slots=True)
class BuildReport:
    """What a build produced; ``null_lanes`` checks the observed-lane method (plan §9)."""

    output: Path
    matches: int
    player_rows: int
    null_lanes: int

    @property
    def summary(self) -> str:
        """One line for the console and the job summary."""
        return (
            f"built {self.output}: {self.matches} matches, {self.player_rows} player rows, "
            f"{self.null_lanes} without an observed lane"
        )


def _validated_registry(registry_dir: Path) -> Registry:
    registry = load_registry(registry_dir)
    errors = errors_only(validate_registry(registry))
    if errors:
        listing = "\n".join(f"  {issue}" for issue in errors)
        raise BuildError(f"registry {registry_dir} has {len(errors)} error(s):\n{listing}")
    return registry


def _counted_games(registry: Registry) -> list[tuple[int, Game]]:
    """(match id, game) of every game that counts, by match id so the build is deterministic."""
    games = [row.value for row in registry.games if row.value.status in COUNTED_STATUSES]
    counted = [(game.match_id, game) for game in games if game.match_id is not None]
    if len(counted) != len(games):
        raise BuildError("a counted game has no match_id; run the registry validation")
    return sorted(counted, key=lambda item: item[0])


def _check_heroes_known(
    info: MatchInfo, known: frozenset[int], game: Game, heroes_path: Path
) -> None:
    """Name the missing hero instead of letting the foreign key reject an anonymous row."""
    unknown = sorted({player.hero_id for player in info.players} - known)
    if unknown:
        raise BuildError(
            f"game {game.game_key} (match {info.match_id}): hero id "
            f"{', '.join(map(str, unknown))} is not in {heroes_path}; "
            "refresh it with `python tools/refresh_assets.py heroes`"
        )


def _fill(
    con: duckdb.DuckDBPyConnection,
    registry: Registry,
    archive_dir: Path,
    heroes: tuple[PinnedHero, ...],
    heroes_path: Path,
) -> None:
    insert_registry(con, registry)
    insert_rows(con, "objective_kind", COLUMNS["objective_kind"], objective_kind_rows())
    insert_rows(
        con,
        "hero",
        COLUMNS["hero"],
        # image_small_url stays NULL: the export, not the build, decides which pinned image
        # a document refers to (dlns.export.hero_art), so the database does not depend on
        # which images are on disk.
        [(hero.id, hero.name, hero.class_name, None) for hero in heroes],
    )
    patches = [row.value for row in registry.patches]
    known_heroes = frozenset(hero.id for hero in heroes)
    tables: defaultdict[str, list[Row]] = defaultdict(list)
    for match_id, game in _counted_games(registry):
        info = read_archived_match(archive_dir, match_id, game.game_key)
        start = datetime.fromtimestamp(info.start_time, tz=UTC)
        _check_heroes_known(info, known_heroes, game, heroes_path)
        rows = match_rows(info, game, patch_of_match(start, patches))
        for table, table_rows in rows.items():
            tables[table].extend(table_rows)
    # Whole tables at a time, parents first: rows are final, nothing is updated afterwards.
    for table in MATCH_TABLES:
        insert_rows(con, table, COLUMNS[table], tables[table])
    insert_roster_spells(con)
    _check_drafts_match_heroes(con)
    _check_draft_heroes_known(con)


def _check_draft_heroes_known(con: duckdb.DuckDBPyConnection) -> None:
    """Every hero in a draft (ban or pick) must be a pinned hero, or the export cannot name it."""
    rows = con.execute(
        """
        SELECT match_id, hero_id FROM draft
        WHERE hero_id NOT IN (SELECT hero_id FROM hero)
        ORDER BY match_id, hero_id
        """
    ).fetchall()
    if rows:
        listing = "\n".join(f"  match {m}: hero id {h}" for m, h in rows)
        raise BuildError(f"{len(rows)} draft hero(es) not in the hero table:\n{listing}")


def _check_drafts_match_heroes(con: duckdb.DuckDBPyConnection) -> None:
    """Each counted game's draft picks per side must equal that side's heroes in the match data.

    Drafts of games outside the counted scope are left to registry validation.
    """
    rows = con.execute(
        """
        WITH sides AS (SELECT * FROM (VALUES ('amber'), ('sapphire')) AS t (side)),
        drafted AS (
            SELECT DISTINCT match_id FROM draft
            WHERE match_id IN (SELECT match_id FROM v_match_scope)
        )
        SELECT m.match_id, s.side,
            COALESCE((SELECT list(hero_id ORDER BY hero_id) FROM draft
                      WHERE match_id = m.match_id AND side = s.side AND kind = 'pick'), []),
            COALESCE((SELECT list(hero_id ORDER BY hero_id) FROM player_match
                      WHERE match_id = m.match_id AND side = s.side), [])
        FROM drafted AS m CROSS JOIN sides AS s
        ORDER BY m.match_id, s.side
        """
    ).fetchall()
    problems = [
        f"match {match_id} {side}: draft picks {picks} but the match heroes are {heroes}"
        for match_id, side, picks, heroes in rows
        if picks != heroes
    ]
    if problems:
        listing = "\n".join(f"  {p}" for p in problems)
        raise BuildError(
            f"{len(problems)} draft side(s) disagree with the match data; "
            f"rerun tools/fetch_drafts.py:\n{listing}"
        )


def _report(con: duckdb.DuckDBPyConnection, output: Path) -> BuildReport:
    row = con.execute(
        "SELECT COUNT(DISTINCT match_id), COUNT(*), COUNT(*) - COUNT(lane) FROM player_match"
    ).fetchone()
    assert row is not None  # an aggregate without GROUP BY always returns one row
    return BuildReport(output=output, matches=row[0], player_rows=row[1], null_lanes=row[2])


def build_database(
    output: Path, *, registry_dir: Path, archive_dir: Path, heroes_path: Path
) -> BuildReport:
    """Build the analytics database at ``output``, replacing any previous file atomically.

    Args:
        output: Database file to produce.
        registry_dir: Curated registry CSVs (``data/nightshift``).
        archive_dir: Raw archive holding ``<match_id>.json.gz`` per counted game.
        heroes_path: Pinned hero metadata (``data/assets/heroes.json``).

    Raises:
        BuildError: the registry has errors, an archived payload is missing or unusable, or a
            payload breaks an assumption of the statistics. ``output`` is left as it was.
    """
    registry = _validated_registry(registry_dir)
    heroes = load_pinned_heroes(heroes_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    # create_database refuses an existing file, so each build starts from an empty database
    # next to the target (same filesystem, so the final rename is atomic).
    scratch = output.with_name(f".{output.name}.building")
    _remove(scratch)
    try:
        con = create_database(scratch)
        try:
            _fill(con, registry, archive_dir, heroes, heroes_path)
            report = _report(con, output)
        finally:
            con.close()
        scratch.replace(output)
    except duckdb.Error as exc:
        raise BuildError(f"database rejected the build: {exc}") from exc
    finally:
        _remove(scratch)
    return report


def _remove(database: Path) -> None:
    """Delete a scratch database and its write-ahead log, if present."""
    for path in (database, database.with_name(database.name + ".wal")):
        path.unlink(missing_ok=True)

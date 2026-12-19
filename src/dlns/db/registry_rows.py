"""Load the curated registry into the curated tables of the database."""

from collections.abc import Sequence

import duckdb

from dlns.registry import Registry


def insert_registry(con: duckdb.DuckDBPyConnection, registry: Registry) -> None:
    """Insert every registry row, in foreign-key order.

    The caller validates the registry first; a row that breaks a rule raises
    :class:`duckdb.ConstraintException` here.
    """
    events = [r.value for r in registry.events]
    teams = [r.value for r in registry.teams]
    aliases = [r.value for r in registry.team_aliases]
    players = [r.value for r in registry.players]
    patches = [r.value for r in registry.patches]
    series = [r.value for r in registry.series]
    fetch_errors = {r.value.game_key: r.value.last_error for r in registry.fetch_state}

    _insert(
        con,
        "event (event_id, name, kind, regions, start_date, end_date)",
        [
            (e.event_id, e.name, e.kind, [str(r) for r in e.regions], e.start_date, e.end_date)
            for e in events
        ],
    )
    _insert(con, "team (team_id, display_name)", [(t.team_id, t.display_name) for t in teams])
    _insert(
        con,
        "team_alias (alias, team_id, valid_from, valid_to)",
        [(a.alias, a.team_id, a.valid_from, a.valid_to) for a in aliases],
    )
    _insert(con, "player (account_id, handle)", [(p.account_id, p.handle) for p in players])
    _insert(
        con,
        "patch (patch_id, label, effective_utc, build_id, notes_url, is_gameplay)",
        [
            (p.patch_id, p.label, p.effective_utc, p.build_id, p.notes_url, p.is_gameplay)
            for p in patches
        ],
    )
    _insert(
        con,
        "series (series_id, event_id, region, stage, team_a, team_b, format, status,"
        " awarded_winner, vod_url)",
        [
            (
                s.series_id,
                s.event_id,
                s.region,
                s.stage,
                s.team_a,
                s.team_b,
                s.format,
                s.status,
                s.awarded_winner,
                s.vod,
            )
            for s in series
        ],
    )
    _insert(
        con,
        "game (game_key, event_id, series_id, game_number, match_id, amber_team_id,"
        " sapphire_team_id, status, note, source, source_ref, vod_url, reported_winner,"
        " last_fetch_error)",
        [
            (
                g.game_key,
                g.event_id,
                g.series_id,
                g.game_number,
                g.match_id,
                g.amber_team,
                g.sapphire_team,
                g.status,
                g.note,
                g.source,
                g.source_ref,
                g.vod,
                g.reported_winner,
                fetch_errors.get(g.game_key),
            )
            for g in (r.value for r in registry.games)
        ],
    )
    _insert(
        con,
        "source_note (match_id, source, note)",
        [(n.match_id, n.source, n.note) for n in (r.value for r in registry.source_notes)],
    )
    _insert(
        con,
        "draft (match_id, draft_order, side, kind, hero_id)",
        [
            (d.match_id, d.order, d.side, d.kind, d.hero_id)
            for d in (r.value for r in registry.drafts)
        ],
    )


def _insert(
    con: duckdb.DuckDBPyConnection, target: str, rows: Sequence[tuple[object, ...]]
) -> None:
    """Insert ``rows`` into ``target`` ("table (columns)"); DuckDB rejects an empty batch."""
    if rows:
        marks = ", ".join("?" for _ in rows[0])
        con.executemany(f"INSERT INTO {target} VALUES ({marks})", rows)

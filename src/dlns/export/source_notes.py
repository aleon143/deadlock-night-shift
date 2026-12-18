"""``pages/source_notes.json``: matches where an outside source disagrees with the registry.

The rows come from ``data/nightshift/source_notes.csv`` (table ``source_note``). The owner
decided (2026-12-18, ``docs/research/cross-check-full.md``) to keep the registry's sides and
teams where dlns-stats differs and to say so: the match page shows the note under its header
and the coverage page lists every note. Each entry carries the game it belongs to, so the
coverage list needs no other file, and ``in_stats`` says whether the match page exists.
"""

from __future__ import annotations

import duckdb

from dlns.export.common import SCHEMA_VERSION, JsonObject, fetch_dicts, utc_sql
from dlns.export.refs import Refs
from dlns.registry.enums import NoteSource

#: Page of a match on each outside source.
SOURCE_URLS: dict[str, str] = {
    NoteSource.DLNS_STATS: "https://dlns-stats.co.uk/matches/{match_id}",
}

NOTES_SQL = f"""
SELECT n.match_id, n.source, n.note, g.game_key, g.event_id, g.series_id, g.game_number,
       g.amber_team_id, g.sapphire_team_id,
       {utc_sql("m.start_time")} AS start_time,
       sc.match_id IS NOT NULL AS in_stats
FROM source_note AS n
JOIN game AS g ON g.match_id = n.match_id
LEFT JOIN match AS m ON m.match_id = n.match_id
LEFT JOIN v_match_scope AS sc ON sc.match_id = n.match_id
ORDER BY m.start_time DESC NULLS LAST, n.match_id DESC, n.source
"""


def source_url(source: str, match_id: int) -> str:
    """Link to the match on ``source``."""
    return SOURCE_URLS[source].format(match_id=match_id)


def source_notes_page(con: duckdb.DuckDBPyConnection, generated_at: str, refs: Refs) -> JsonObject:
    """Every source note with its game, newest match first."""
    notes = [
        {
            "match_id": row["match_id"],
            "source": row["source"],
            "source_url": source_url(row["source"], row["match_id"]),
            "note": row["note"],
            "game_key": row["game_key"],
            "event": refs.event(row["event_id"]),
            "series_id": row["series_id"],
            "game_number": row["game_number"],
            "amber_team": refs.team(row["amber_team_id"]),
            "sapphire_team": refs.team(row["sapphire_team_id"]),
            "start_time": row["start_time"],
            "in_stats": bool(row["in_stats"]),
        }
        for row in fetch_dicts(con, NOTES_SQL)
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "kind": "source_notes",
        "notes": notes,
    }

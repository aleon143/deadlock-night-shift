"""The three facts files, copied row for row from the fact views.

The views already hold exactly the contract's columns (counts, sums and scope keys), so the
rows are selected with ``*`` and the contract, which forbids extra columns, catches any drift
between the SQL and the schema at export time. No ratio is computed here: every formula lives
once in ``site/src/lib/metrics.ts`` (plan section 7).
"""

from __future__ import annotations

import duckdb

from dlns.export.common import SCHEMA_VERSION, JsonObject, fetch_dicts, utc_sql
from dlns.registry.enums import Region, Stage

#: Contract name, ``kind`` discriminator, view and row order of each facts file.
FACT_FILES: tuple[tuple[str, str, str, str], ...] = (
    ("facts-player-match", "player_match", "v_player_match_facts", "match_id, account_id"),
    ("facts-team-match", "team_match", "v_team_match_facts", "match_id, side"),
    ("facts-hero-match", "hero_match", "v_hero_match_facts", "match_id, hero_id"),
)

SCOPE_MATCH_COLUMNS = "match_id, status, event_id, region, stage, series_id, patch_id, duration_s"


def scope_dimensions(con: duckdb.DuckDBPyConnection) -> JsonObject:
    """The values a scope filter can take: only those some counted match has.

    Events carry ``order`` (0 = oldest) because "last N events" counts back from the newest;
    regions and stages follow their vocabulary order so the filter lists stay stable.
    """
    events = fetch_dicts(
        con,
        """
        SELECT event_id, name, kind, regions, strftime(start_date, '%Y-%m-%d') AS start_date
        FROM event
        WHERE event_id IN (SELECT event_id FROM v_match_scope)
        ORDER BY start_date, event_id
        """,
    )
    for order, event in enumerate(events):
        event["order"] = order
    regions = {r for (r,) in con.execute("SELECT DISTINCT region FROM v_match_scope").fetchall()}
    stages = {s for (s,) in con.execute("SELECT DISTINCT stage FROM v_match_scope").fetchall()}
    patches = fetch_dicts(
        con,
        f"""
        SELECT patch_id, label, {utc_sql("effective_utc")} AS effective_utc
        FROM patch
        WHERE patch_id IN (SELECT patch_id FROM v_match_scope)
        ORDER BY effective_utc, patch_id
        """,
    )
    return {
        "events": events,
        "regions": [str(r) for r in Region if r in regions],
        "stages": [str(s) for s in Stage if s in stages],
        "patches": patches,
    }


def facts_documents(
    con: duckdb.DuckDBPyConnection, generated_at: str
) -> list[tuple[str, JsonObject]]:
    """``(contract, document)`` for each facts file."""
    dimensions = scope_dimensions(con)
    documents = []
    for contract, kind, view, order in FACT_FILES:
        document: JsonObject = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": generated_at,
            "kind": kind,
            "dimensions": dimensions,
            "rows": fetch_dicts(con, f"SELECT * FROM {view} ORDER BY {order}"),
        }
        if kind == "hero_match":
            # Pick-rate denominators: every counted match, with or without the hero.
            document["scope_matches"] = fetch_dicts(
                con, f"SELECT {SCOPE_MATCH_COLUMNS} FROM v_match_scope ORDER BY match_id"
            )
        documents.append((contract, document))
    return documents

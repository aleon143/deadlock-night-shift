"""The three facts files, copied row for row from the fact views.

The views already hold exactly the contract's columns (counts, sums and scope keys), so the
rows are selected with ``*`` and the contract, which forbids extra columns, catches any drift
between the SQL and the schema at export time. No ratio is computed here: every formula lives
once in ``site/src/lib/metrics.ts`` (plan section 7).
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

from dlns.export.common import SCHEMA_VERSION, JsonObject, fetch_dicts, utc_sql
from dlns.registry.enums import Region, Stage

#: Contract name, ``kind`` discriminator, view and row order of each facts file.
FACT_FILES: tuple[tuple[str, str, str, str], ...] = (
    ("facts-player-match", "player_match", "v_player_match_facts", "match_id, account_id"),
    ("facts-team-match", "team_match", "v_team_match_facts", "match_id, side"),
    ("facts-hero-match", "hero_match", "v_hero_match_facts", "match_id, hero_id"),
)

SCOPE_MATCH_COLUMNS = (
    "match_id, status, event_id, region, stage, series_id, patch_id, duration_s, drafted"
)

#: The contract's ban row: the ban view without ``team_id`` (the banning side's team is for the
#: team and hero pages, not for the facts file), one ban per row.
BAN_ROW_COLUMNS = (
    "match_id, hero_id, side, status, event_id, region, stage, series_id, patch_id, 1 AS bans"
)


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


@dataclass(frozen=True)
class FactRows:
    """The rows of the three facts files and the pick-rate denominators, read once.

    The facts files are written from these rows, and the pages that show default-scope rates
    (:mod:`dlns.export.metrics`) compute them from the very same rows, as the site does.
    """

    player: list[JsonObject]
    team: list[JsonObject]
    hero: list[JsonObject]
    scope_matches: list[JsonObject]
    #: The ``ban_rows`` of the hero facts file.
    ban_rows: list[JsonObject]
    #: Every ban with the banning side's team (``None`` when the game has no team records).
    bans_by_team: list[JsonObject]

    def by_kind(self, kind: str) -> list[JsonObject]:
        """Rows of the facts file with this ``kind``."""
        return {"player_match": self.player, "team_match": self.team, "hero_match": self.hero}[kind]


def load_fact_rows(con: duckdb.DuckDBPyConnection) -> FactRows:
    """Every facts view row, in the facts files' order."""
    rows = {
        kind: fetch_dicts(con, f"SELECT * FROM {view} ORDER BY {order}")
        for _, kind, view, order in FACT_FILES
    }
    return FactRows(
        player=rows["player_match"],
        team=rows["team_match"],
        hero=rows["hero_match"],
        scope_matches=fetch_dicts(
            con, f"SELECT {SCOPE_MATCH_COLUMNS} FROM v_match_scope ORDER BY match_id"
        ),
        ban_rows=fetch_dicts(
            con,
            f"SELECT {BAN_ROW_COLUMNS} FROM v_hero_ban_facts ORDER BY match_id, hero_id",
        ),
        bans_by_team=fetch_dicts(
            con, "SELECT match_id, hero_id, side, status, team_id FROM v_hero_ban_facts"
        ),
    )


def facts_documents(
    facts: FactRows, dimensions: JsonObject, generated_at: str
) -> list[tuple[str, JsonObject]]:
    """``(contract, document)`` for each facts file."""
    documents = []
    for contract, kind, _, _ in FACT_FILES:
        document: JsonObject = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": generated_at,
            "kind": kind,
            "dimensions": dimensions,
            "rows": facts.by_kind(kind),
        }
        if kind == "hero_match":
            # Pick-rate denominators: every counted match, with or without the hero.
            document["scope_matches"] = facts.scope_matches
            document["ban_rows"] = facts.ban_rows
        documents.append((contract, document))
    return documents

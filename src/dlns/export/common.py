"""Small pieces every exported document shares: queries, payload base, maybe-values."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import duckdb

#: A JSON object as built for export.
JsonObject = dict[str, Any]

#: Version of the contracts these documents follow (``defs.schema.json#/$defs/schema_version``).
SCHEMA_VERSION = "1.10.0"

#: Page payloads are computed for the unfiltered scope; other scopes are the browser's job.
DEFAULT_SCOPE: JsonObject = {
    "event_id": None,
    "region": None,
    "stage": None,
    "patch_id": None,
    "side": None,
    "last_n_events": None,
    "label": "All events",
}

#: Statuses whose matches reach the facts (``defs.schema.json#/$defs/fact_status``).
FACT_STATUSES = ("eligible", "eligible_no_sides")


def utc_sql(column: str) -> str:
    """SQL rendering a TIMESTAMPTZ column as RFC 3339 UTC text, whatever the session time zone.

    Formatting in SQL keeps Python free of the session's time zone, which DuckDB applies when it
    hands TIMESTAMPTZ values to Python.
    """
    return f"strftime({column} AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ')"


def fetch_dicts(
    con: duckdb.DuckDBPyConnection, sql: str, params: Sequence[object] = ()
) -> list[JsonObject]:
    """Run ``sql`` and return its rows as dicts keyed by column name."""
    cursor = con.execute(sql, list(params))
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def maybe(value: object, reason: str) -> JsonObject:
    """A maybe-value object: a real value forbids a reason, a missing one requires it."""
    if value is None:
        return {"value": None, "unavailable_reason": reason}
    return {"value": value}


def payload_base(page: str, generated_at: str) -> JsonObject:
    """The fields every page payload starts with (``defs.schema.json#/$defs/payload_base``)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "page": page,
        "scope": dict(DEFAULT_SCOPE),
    }

"""``pages/coverage.json``: how many games each status holds and why games are missing.

The page is the public account of what the statistics leave out, so every registered game
that does not reach the fact views is listed with a reason a reader can act on.
"""

from __future__ import annotations

from collections import defaultdict

import duckdb

from dlns.export.common import JsonObject, fetch_dicts, payload_base
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord
from dlns.registry.enums import GameStatus
from dlns.registry.series_result import ResultBasis

#: Why a game with this status is missing, when the registry row carries no note. Rejected
#: games are absent: the schema requires their note.
DEFAULT_REASONS: dict[str, str] = {
    GameStatus.PENDING_API: "match not yet served by deadlock-api",
    GameStatus.FORFEIT: "forfeit: no match was played",
    GameStatus.UNAVAILABLE: "no source has the match data",
    # A counted status whose match is absent from the build: the archive is behind the registry.
    GameStatus.ELIGIBLE: "match data missing from the build",
    GameStatus.ELIGIBLE_NO_SIDES: "match data missing from the build",
}


def not_in_stats_reason(status: str, note: str | None, last_fetch_error: str | None) -> str:
    """The registry note (or the status's default), plus the last fetch error if any."""
    reason = note or DEFAULT_REASONS[status]
    return f"{reason} (last fetch error: {last_fetch_error})" if last_fetch_error else reason


def _counts(rows: list[tuple[str, int]]) -> dict[str, int]:
    counts = dict.fromkeys((str(s) for s in GameStatus), 0)
    counts.update(rows)
    return counts


def _series_diagnostics(series: dict[str, SeriesRecord]) -> dict[str, list[str]]:
    """Per event, one line per series without a counted result, with the rule's reason."""
    lines: dict[str, list[str]] = defaultdict(list)
    for series_id, record in sorted(series.items()):
        result = record.result()
        if result.basis is ResultBasis.UNRESOLVED:
            lines[record.series.event_id].append(
                f"series {series_id}: unresolved ({result.reason})"
            )
    return lines


def coverage_page(
    con: duckdb.DuckDBPyConnection,
    generated_at: str,
    refs: Refs,
    series: dict[str, SeriesRecord],
) -> JsonObject:
    """Totals, per-event counts with diagnostics, and every game outside the stats.

    ``last_sync_utc`` is ``null``: the database does not record when ``sync`` last ran.
    """
    per_event: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for event_id, status, games in con.execute(
        "SELECT event_id, status, COUNT(*) FROM game GROUP BY ALL"
    ).fetchall():
        per_event[event_id].append((status, games))
    diagnostics = _series_diagnostics(series)
    events = [
        {
            "event": refs.event(event_id),
            "counts": _counts(per_event[event_id]),
            "diagnostics": diagnostics[event_id],
        }
        for (event_id,) in con.execute(
            "SELECT event_id FROM event ORDER BY start_date DESC, event_id"
        ).fetchall()
    ]
    missing = fetch_dicts(
        con,
        """
        SELECT g.game_key, g.event_id, g.match_id, g.status, g.note, g.last_fetch_error
        FROM game AS g
        JOIN event AS e ON e.event_id = g.event_id
        WHERE g.game_key NOT IN (SELECT game_key FROM v_match_scope)
        ORDER BY e.start_date DESC, g.event_id, g.game_key
        """,
    )
    (drafted,) = con.execute("SELECT COALESCE(SUM(drafted), 0) FROM v_match_scope").fetchone() or (
        0,
    )
    return payload_base("coverage", generated_at) | {
        "last_sync_utc": None,
        "totals": _counts(con.execute("SELECT status, COUNT(*) FROM game GROUP BY ALL").fetchall())
        | {"drafted": drafted},
        "events": events,
        "games_not_in_stats": [
            {
                "game_key": game["game_key"],
                "event_id": game["event_id"],
                "match_id": game["match_id"],
                "status": game["status"],
                "reason": not_in_stats_reason(
                    game["status"], game["note"], game["last_fetch_error"]
                ),
            }
            for game in missing
        ],
    }

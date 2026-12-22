"""``pages/event/{event_id}.json`` and ``pages/home.json``."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from datetime import date

import duckdb

from dlns.export.common import JsonObject, fetch_dicts, payload_base
from dlns.export.context import HERO_PICK_LEADERS, PageContext
from dlns.export.leaders import hero_picks, top_performers
from dlns.export.recap import event_recap
from dlns.export.series import ungrouped_games
from dlns.export.standings import standings

#: Series listed as home's latest results.
LATEST_SERIES = 8


def event_pages(
    con: duckdb.DuckDBPyConnection,
    ctx: PageContext,
    generated_at: str,
    comebacks: Iterable[JsonObject] = (),
) -> Iterator[tuple[str, JsonObject]]:
    """One page per registered event, with or without counted matches.

    The page's scope is the event; standings and series come from the registry's series
    results, top performers and hero picks from the event's counted matches. ``comebacks`` are
    :func:`dlns.export.comebacks.match_comebacks`, for the recap.
    """
    comeback_by_match = {c["match_id"]: c for c in comebacks}
    ungrouped = ungrouped_games(con, ctx.refs)
    events = fetch_dicts(
        con,
        """
        SELECT event_id, kind, regions, strftime(start_date, '%Y-%m-%d') AS start_date,
               strftime(end_date, '%Y-%m-%d') AS end_date
        FROM event ORDER BY event_id
        """,
    )
    for event in events:
        event_id = event["event_id"]
        ref = ctx.refs.event(event_id)
        series = ctx.series_of_event(event_id)
        scope_matches = sum(1 for m in ctx.facts.scope_matches if m["event_id"] == event_id)
        player_rows = [r for r in ctx.facts.player if r["event_id"] == event_id]
        page = payload_base("event", generated_at)
        page["scope"] |= {"event_id": event_id, "label": ref["name"]}
        page |= {
            "event": ref,
            "kind": event["kind"],
            "regions": list(event["regions"]),
            "start_date": event["start_date"],
            "end_date": event["end_date"],
            "recap": event_recap(series, player_rows, comeback_by_match, ctx),
            "standings": standings(series, ctx.refs),
            "series": [record.summary(ctx.refs) for record in series],
            "ungrouped_games": ungrouped.get(event_id, []),
            "top_performers": top_performers(ctx, player_rows),
            "hero_picks": hero_picks(
                ctx, [r for r in ctx.facts.hero if r["event_id"] == event_id], scope_matches
            ),
        }
        yield event_id, page


def newest_week(events: Sequence[JsonObject]) -> list[str]:
    """Ids of the events in the newest event's ISO week, newest first.

    ``events`` is the ``dimensions.events`` list (oldest first). An event belongs to the week of
    its ``start_date``; when the newest event has none, only the newest event is returned.
    """
    if not events:
        return []
    newest = events[-1]
    if newest.get("start_date") is None:
        return [newest["event_id"]]
    week = date.fromisoformat(newest["start_date"]).isocalendar()[:2]
    return [
        event["event_id"]
        for event in reversed(events)
        if event.get("start_date") is not None
        and date.fromisoformat(event["start_date"]).isocalendar()[:2] == week
    ]


def home_page(con: duckdb.DuckDBPyConnection, ctx: PageContext, generated_at: str) -> JsonObject:
    """Latest series, the newest week's standings, top performers, pick leaders, coverage.

    The newest event is the last of ``dimensions.events`` (newest with a counted match).
    ``current_events`` holds the standings of every event in its ISO week (``newest_week``),
    newest first; ``current_event`` is the first of them, kept for compatibility. Top performers
    cover the newest event only. Hero pick leaders cover every counted match (the page's
    "All events" scope).
    """
    played = [r for r in ctx.series.values() if r.first_start_time() is not None]
    played.sort(key=lambda r: (r.first_start_time() or "", r.series.series_id), reverse=True)
    order = ctx.event_order()
    current_events: list[JsonObject] = [
        {
            "event": ctx.refs.event(event_id),
            "standings": standings(ctx.series_of_event(event_id), ctx.refs),
        }
        for event_id in newest_week(ctx.dimensions["events"])
    ]
    performers: list[JsonObject] = []
    if order:
        newest = order[-1]
        performers = top_performers(ctx, [r for r in ctx.facts.player if r["event_id"] == newest])
    leaders = hero_picks(ctx, ctx.facts.hero, len(ctx.facts.scope_matches))
    statuses = [m["status"] for m in ctx.facts.scope_matches]
    (pending,) = con.execute(
        "SELECT COUNT(*) FROM game WHERE status = 'pending_api'"
    ).fetchone() or (0,)
    return payload_base("home", generated_at) | {
        "latest_series": [record.summary(ctx.refs) for record in played[:LATEST_SERIES]],
        "current_event": current_events[0] if current_events else None,
        "current_events": current_events,
        "top_performers": performers,
        "hero_pick_leaders": leaders[:HERO_PICK_LEADERS],
        "coverage": {
            "eligible_games": statuses.count("eligible"),
            "eligible_no_sides_games": statuses.count("eligible_no_sides"),
            "events_covered": len(order),
            "pending_games": pending,
        },
    }

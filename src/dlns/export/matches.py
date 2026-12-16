"""``pages/matches.json``: every counted match, newest first; the site sorts and filters."""

from __future__ import annotations

from collections import defaultdict

import duckdb

from dlns.export.common import JsonObject, fetch_dicts, payload_base, utc_sql
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord

# Team columns are read only for eligible games: an eligible_no_sides game has no team identity
# even when the registry guesses one.
MATCHES_SQL = f"""
SELECT
    sc.match_id, sc.game_key, {utc_sql("sc.start_time")} AS start_time, sc.event_id, sc.region,
    sc.stage, sc.series_id, g.game_number, sc.winning_side, sc.duration_s, sc.patch_id, sc.status,
    CASE WHEN sc.status = 'eligible' THEN amber.team_id END AS amber_team_id,
    CASE WHEN sc.status = 'eligible' THEN sapphire.team_id END AS sapphire_team_id
FROM v_match_scope AS sc
JOIN game AS g ON g.game_key = sc.game_key
LEFT JOIN match_side AS amber ON amber.match_id = sc.match_id AND amber.side = 'amber'
LEFT JOIN match_side AS sapphire ON sapphire.match_id = sc.match_id AND sapphire.side = 'sapphire'
ORDER BY sc.start_time DESC, sc.match_id DESC
"""


def match_heroes(con: duckdb.DuckDBPyConnection) -> dict[int, dict[str, list[int]]]:
    """Hero ids per counted match and side, in player-slot order."""
    heroes: dict[int, dict[str, list[int]]] = defaultdict(lambda: {"amber": [], "sapphire": []})
    for match_id, side, hero_id in con.execute(
        """
        SELECT match_id, side, hero_id FROM player_match
        WHERE match_id IN (SELECT match_id FROM v_match_scope)
        ORDER BY match_id, player_slot
        """
    ).fetchall():
        heroes[match_id][side].append(hero_id)
    return heroes


def matches_page(
    con: duckdb.DuckDBPyConnection,
    generated_at: str,
    refs: Refs,
    series: dict[str, SeriesRecord],
    dimensions: JsonObject,
) -> JsonObject:
    """The matches list; ``series.score`` is the whole series' eligible game wins.

    The score follows the registry's ``team_a``/``team_b`` order, which is not the side order:
    in about two games out of five team A plays sapphire. So the series reference names both
    teams next to the score, as ``series_summary`` does, and needs no amber/sapphire lookup,
    which an ``eligible_no_sides`` game could not answer anyway.
    """
    heroes = match_heroes(con)
    rows = []
    for row in fetch_dicts(con, MATCHES_SQL):
        series_ref = None
        if row["series_id"] is not None:
            record = series[row["series_id"]]
            team_a, team_b = record.score()
            series_ref = {
                "series_id": row["series_id"],
                "game_number": row["game_number"],
                "team_a": refs.team(record.series.team_a),
                "team_b": refs.team(record.series.team_b),
                "score": {"team_a": team_a, "team_b": team_b},
            }
        rows.append(
            {
                "match_id": row["match_id"],
                "game_key": row["game_key"],
                "start_time": row["start_time"],
                "event": refs.event(row["event_id"]),
                "region": row["region"],
                "stage": row["stage"],
                "series": series_ref,
                "amber": refs.team(row["amber_team_id"]),
                "sapphire": refs.team(row["sapphire_team_id"]),
                "winning_side": row["winning_side"],
                "duration_s": row["duration_s"],
                "patch": refs.patch(row["patch_id"]),
                "status": row["status"],
                "heroes": heroes[row["match_id"]],
            }
        )
    return payload_base("matches", generated_at) | {"dimensions": dimensions, "rows": rows}

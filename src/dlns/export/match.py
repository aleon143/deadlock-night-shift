"""``pages/match/{match_id}.json``: one page per counted match.

Everything here is a recorded value or a plain sum; per-player rates (KDA, souls per minute)
are left to ``site/src/lib/metrics.ts``, which has the per-player counts and the duration.
Each section is read for all matches in one query and grouped in Python, so the export runs a
fixed number of queries however many matches there are.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator

import duckdb

from dlns.export.common import JsonObject, fetch_dicts, maybe, payload_base, utc_sql
from dlns.export.mvp import Mvps
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord
from dlns.export.winprob import WinProbabilities

SIDES = ("amber", "sapphire")

# The game's own VOD, else the series VOD, which covers every game of the series.
HEADER_SQL = f"""
SELECT
    sc.match_id, sc.game_key, sc.event_id, sc.region, sc.stage, sc.series_id, g.game_number,
    {utc_sql("sc.start_time")} AS start_time, sc.duration_s, sc.patch_id, sc.status,
    sc.winning_side, COALESCE(g.vod_url, s.vod_url) AS vod_url
FROM v_match_scope AS sc
JOIN game AS g ON g.game_key = sc.game_key
LEFT JOIN series AS s ON s.series_id = sc.series_id
ORDER BY sc.match_id
"""

PLAYERS_SQL = """
SELECT pm.*
FROM player_match AS pm
WHERE pm.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY pm.match_id, pm.player_slot
"""

# Team objective damage: damage players dealt to the objectives their side attacked, i.e.
# the objectives the other side owned (same rule as v_team_match_facts.objective_damage).
OBJECTIVE_DAMAGE_SQL = """
SELECT match_id, taken_by_side AS side, SUM(player_damage) AS objective_damage
FROM objective
WHERE match_id IN (SELECT match_id FROM v_match_scope)
GROUP BY ALL
"""

# Only snapshots with all six players of both sides: a partial sum would draw a false swing.
SOULS_SQL = """
SELECT
    sn.match_id,
    sn.t_s,
    SUM(sn.net_worth) FILTER (WHERE pm.side = 'amber') AS amber_net_worth,
    SUM(sn.net_worth) FILTER (WHERE pm.side = 'sapphire') AS sapphire_net_worth
FROM snapshot AS sn
JOIN player_match AS pm ON pm.match_id = sn.match_id AND pm.account_id = sn.account_id
WHERE sn.match_id IN (SELECT match_id FROM v_match_scope)
GROUP BY sn.match_id, sn.t_s
HAVING COUNT(*) FILTER (WHERE pm.side = 'amber') = 6
    AND COUNT(*) FILTER (WHERE pm.side = 'sapphire') = 6
ORDER BY sn.match_id, sn.t_s
"""

# Destroyed first, in destruction order; the rest by first damage, then a stable key.
OBJECTIVES_SQL = """
SELECT o.match_id, k.name, o.kind, o.lane, o.lost_by_side, o.taken_by_side, o.destroyed_s,
    o.first_damage_s, o.player_damage
FROM objective AS o
JOIN objective_kind AS k ON k.raw_objective_id = o.raw_objective_id
WHERE o.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY o.match_id, o.destroyed_s NULLS LAST, o.first_damage_s NULLS LAST, o.raw_team,
    o.raw_objective_id
"""

# The lane is named only when every guardian the first-guardian side took in that second
# shares it.
FIRST_GUARDIAN_SQL = """
SELECT fg.match_id, fg.taken_by_side AS side, fg.t_s,
    CASE WHEN COUNT(DISTINCT o.lane) = 1 THEN MIN(o.lane) END AS lane
FROM v_first_guardian AS fg
JOIN objective AS o ON o.match_id = fg.match_id AND o.kind = 'guardian'
    AND o.destroyed_s = fg.t_s AND o.taken_by_side = fg.taken_by_side
GROUP BY ALL
"""

GUARDIAN_FELL_SQL = """
SELECT DISTINCT match_id FROM objective WHERE kind = 'guardian' AND destroyed_s IS NOT NULL
"""

MID_BOSS_SQL = """
SELECT match_id, t_s, killed_by_side, claimed_by_side FROM mid_boss
WHERE match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY match_id, kill_index
"""

PAUSES_SQL = """
SELECT p.match_id, p.t_s, p.duration_s, p.player_slot, pm.account_id
FROM pause AS p
LEFT JOIN player_match AS pm ON pm.match_id = p.match_id AND pm.player_slot = p.player_slot
WHERE p.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY p.match_id, p.pause_index
"""


# The registry's draft order (drafts.csv): order, then side, kind, hero. Unnumbered drafts sort
# by side, kind and hero, which groups bans and picks per team.
DRAFT_SQL = """
SELECT match_id, draft_order AS "order", side, kind, hero_id
FROM draft
WHERE match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY match_id, draft_order NULLS LAST, side, kind, hero_id
"""


def _grouped(rows: list[JsonObject]) -> dict[int, list[JsonObject]]:
    """Rows per ``match_id``, keeping query order and dropping the key from each row."""
    groups: dict[int, list[JsonObject]] = defaultdict(list)
    for row in rows:
        groups[row.pop("match_id")].append(row)
    return groups


class MatchPages:
    """Reads every section of every match page once, then assembles pages one by one."""

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        refs: Refs,
        series: dict[str, SeriesRecord],
        win: WinProbabilities | None = None,
    ) -> None:
        self._refs = refs
        self._win = win or WinProbabilities(con)
        self._series = series
        self._mvps = Mvps.load(con).by_match
        self._headers = fetch_dicts(con, HEADER_SQL)
        self._players = _grouped(fetch_dicts(con, PLAYERS_SQL))
        self._objective_damage = {
            (match_id, side): damage
            for match_id, side, damage in con.execute(OBJECTIVE_DAMAGE_SQL).fetchall()
        }
        self._souls = _grouped(fetch_dicts(con, SOULS_SQL))
        self._objectives = _grouped(fetch_dicts(con, OBJECTIVES_SQL))
        self._first_guardian = {
            row.pop("match_id"): row for row in fetch_dicts(con, FIRST_GUARDIAN_SQL)
        }
        self._guardian_fell = {
            match_id for (match_id,) in con.execute(GUARDIAN_FELL_SQL).fetchall()
        }
        self._mid_boss = _grouped(fetch_dicts(con, MID_BOSS_SQL))
        self._pauses = _grouped(fetch_dicts(con, PAUSES_SQL))
        self._drafts = _grouped(fetch_dicts(con, DRAFT_SQL))

    def pages(self, generated_at: str) -> Iterator[tuple[int, JsonObject]]:
        """``(match_id, page)`` for every counted match, in match id order."""
        for header in self._headers:
            match_id = header["match_id"]
            page = payload_base("match", generated_at) | {
                "header": self._header(header),
                "draft": self._draft(match_id),
                "series_strip": self._strip(header["series_id"]),
                "mvp": self._mvps[match_id].as_json(self._refs),
                "sides": [self._side(header, side) for side in SIDES],
                "souls_lead": {"points": [_souls_point(p) for p in self._souls[match_id]]},
                "win_probability": self._win.win_probability(match_id),
                "key_moments": self._win.key_moments(match_id, self._refs),
                "objectives": [_objective(o) for o in self._objectives[match_id]],
                "first_guardian": self._first_guardian_of(match_id),
                "mid_boss": self._mid_boss[match_id],
                "pauses": [self._pause(p) for p in self._pauses[match_id]],
            }
            yield match_id, page

    def _header(self, row: JsonObject) -> JsonObject:
        return {
            "match_id": row["match_id"],
            "game_key": row["game_key"],
            "event": self._refs.event(row["event_id"]),
            "region": row["region"],
            "stage": row["stage"],
            "series_id": row["series_id"],
            "game_number": row["game_number"],
            "start_time": row["start_time"],
            "duration_s": row["duration_s"],
            "patch": self._refs.patch(row["patch_id"]),
            "status": row["status"],
            "winning_side": row["winning_side"],
            "vod_url": row["vod_url"],
        }

    def _draft(self, match_id: int) -> JsonObject | None:
        """Bans and picks in registry order; ``ordered`` only when every entry is numbered."""
        rows = self._drafts.get(match_id)
        if not rows:
            return None
        return {
            "ordered": all(row["order"] is not None for row in rows),
            "entries": [
                {
                    "order": row["order"],
                    "side": row["side"],
                    "kind": row["kind"],
                    "hero": self._refs.hero(row["hero_id"]),
                }
                for row in rows
            ],
        }

    def _strip(self, series_id: str | None) -> list[JsonObject]:
        """The series' games; an ungrouped game has no series and so an empty strip."""
        return [] if series_id is None else self._series[series_id].strip(self._refs)

    def _side(self, header: JsonObject, side: str) -> JsonObject:
        match_id = header["match_id"]
        players = [p for p in self._players[match_id] if p["side"] == side]
        # eligible_no_sides games have no team identity, whatever the registry row guesses.
        team_id = players[0]["team_id"] if header["status"] == "eligible" else None
        return {
            "side": side,
            "team": self._refs.team(team_id),
            "won": header["winning_side"] == side,
            "totals": {
                "kills": sum(p["kills"] for p in players),
                "deaths": sum(p["deaths"] for p in players),
                "assists": sum(p["assists"] for p in players),
                "net_worth": sum(p["net_worth"] for p in players),
                "objective_damage": self._objective_damage.get((match_id, side), 0),
            },
            "players": [self._player(p) for p in players],
        }

    def _player(self, row: JsonObject) -> JsonObject:
        return {
            "player": self._refs.player(row["account_id"]),
            "player_slot": row["player_slot"],
            "hero": self._refs.hero(row["hero_id"]),
            "lane": maybe(row["lane"], "lane_unclear"),
            "raw_assigned_lane": row["raw_assigned_lane"],
            "kills": row["kills"],
            "deaths": row["deaths"],
            "assists": row["assists"],
            "net_worth": row["net_worth"],
            # Both come from the last stats sample; a player without one has neither.
            "damage": maybe(row["damage"], "no_snapshot"),
            "healing": maybe(row["healing"], "no_snapshot"),
            "last_hits": row["last_hits"],
            "denies": row["denies"],
            "level": row["level"],
            "abandoned_s": row["abandoned_s"],
        }

    def _first_guardian_of(self, match_id: int) -> JsonObject:
        """The first guardian; none fell (``not_destroyed``) or two fell at once (a tie)."""
        first = self._first_guardian.get(match_id)
        if first is not None:
            return maybe(
                {
                    "side": first["side"],
                    "t_s": first["t_s"],
                    "lane": maybe(first["lane"], "not_applicable"),
                },
                "not_destroyed",
            )
        tied = match_id in self._guardian_fell
        return maybe(None, "not_applicable" if tied else "not_destroyed")

    def _pause(self, row: JsonObject) -> JsonObject:
        account_id = row["account_id"]
        return {
            "t_s": row["t_s"],
            "duration_s": row["duration_s"],
            "player": None if account_id is None else self._refs.player(account_id),
            "player_slot": row["player_slot"],
        }


def _souls_point(row: JsonObject) -> JsonObject:
    amber, sapphire = row["amber_net_worth"], row["sapphire_net_worth"]
    return {
        "t_s": row["t_s"],
        "amber_net_worth": amber,
        "sapphire_net_worth": sapphire,
        "lead": amber - sapphire,
    }


def _objective(row: JsonObject) -> JsonObject:
    return {
        "name": row["name"],
        "kind": row["kind"],
        # Objectives outside the three lanes, such as the patron, have no lane.
        "lane": maybe(row["lane"], "not_applicable"),
        "lost_by_side": row["lost_by_side"],
        "taken_by_side": row["taken_by_side"],
        "destroyed_s": maybe(row["destroyed_s"], "not_destroyed"),
        "first_damage_s": maybe(row["first_damage_s"], "not_damaged"),
        "player_damage": row["player_damage"],
    }

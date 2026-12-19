"""Reference metrics in DuckDB SQL, and the fixture they are written to.

Every formula of plan section 11 is written here a second time, in SQL over the fact views, so
that the Vitest half of the differential test can compare ``metrics.ts`` against an independent
computation. A scope is one row in the ``ref_scope`` table; the ``ref_*`` views read it, so the
same SQL serves every scope.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import duckdb

from dlns.export.common import SCHEMA_VERSION

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "site" / "tests" / "fixtures" / "differential.json"
)

#: ``generated_at`` of the exported facts documents; fixed so the fixture is reproducible.
GENERATED_AT = "2026-12-19T06:00:00Z"


@dataclass(frozen=True)
class Scope:
    """One finite scope (None = not filtered) and the thresholds its metrics use."""

    name: str
    event_id: str | None = None
    region: str | None = None
    stage: str | None = None
    patch_id: str | None = None
    side: str | None = None
    last_n_events: int | None = None
    #: Games needed to enter the percentile pool. The toy players have at most six games, so
    #: the default of 10 would leave every pool empty; one scope uses it to test exactly that.
    percentile_min_games: int = 2
    #: Denominator below which a rate is flagged low sample (10 in production).
    low_sample_threshold: int = 3


SCOPES: tuple[Scope, ...] = (
    Scope("unfiltered"),
    Scope("unfiltered, production thresholds", percentile_min_games=10, low_sample_threshold=10),
    Scope("event: two eligible games, with an abandon and a missing damage", event_id="shift06"),
    Scope("event: only an eligible_no_sides game (no team rows)", event_id="open1"),
    Scope("event: latest", event_id="shift07"),
    Scope("region APAC", region="APAC"),
    Scope("region EU", region="EU"),
    Scope("region without games (every denominator is zero)", region="SA"),
    Scope("stage finals", stage="finals"),
    Scope("stage group_stage: tied first guardian, no 12:00 snapshot", stage="group_stage"),
    Scope("patch", patch_id="2026-12-15"),
    Scope("side amber (eligible_no_sides games leave both terms)", side="amber"),
    Scope("side sapphire", side="sapphire"),
    Scope("last 1 event", last_n_events=1),
    Scope("last 2 events", last_n_events=2),
    Scope("last 5 events (more than exist)", last_n_events=5),
    Scope("event + side: comeback undecided for the winner", event_id="shift06", side="sapphire"),
    Scope(
        "event + side: only eligible_no_sides games, all dropped", event_id="open1", side="amber"
    ),
    Scope("region + stage: no guardian fell, no snapshots", region="NA", stage="playoffs"),
    Scope("patch + side", patch_id="2026-12-15", side="amber"),
    Scope("last 2 events + region", last_n_events=2, region="EU"),
    Scope("event outside the last 1 event (empty)", event_id="shift06", last_n_events=1),
)

_Z_95 = 1.959963984540054

# The scope filter. A NULL key on a row never equals a filter value, and a side filter keeps
# only rows of that side from eligible games.
_ROW_FILTER = """
    (s.event_id IS NULL OR f.event_id = s.event_id)
    AND (s.region IS NULL OR f.region = s.region)
    AND (s.stage IS NULL OR f.stage = s.stage)
    AND (s.patch_id IS NULL OR f.patch_id = s.patch_id)
    AND (s.last_n_events IS NULL OR f.event_id IN (SELECT event_id FROM ref_last_events))
"""
_SIDE_FILTER = "(s.side IS NULL OR (f.side = s.side AND f.status = 'eligible'))"

_SETUP = f"""
CREATE TABLE ref_scope (
    event_id VARCHAR, region VARCHAR, stage VARCHAR, patch_id VARCHAR, side VARCHAR,
    last_n_events INTEGER, percentile_min_games INTEGER, low_sample_threshold INTEGER
);

-- Events oldest first; "order" is the position the facts dimensions block publishes.
CREATE VIEW ref_events AS
SELECT *, ROW_NUMBER() OVER (ORDER BY start_date, event_id) - 1 AS "order" FROM event;

CREATE VIEW ref_last_events AS
SELECT e.event_id
FROM ref_events AS e CROSS JOIN ref_scope AS s
WHERE e."order" >= (SELECT COUNT(*) FROM event) - s.last_n_events;

CREATE VIEW ref_player_rows AS
SELECT f.* FROM v_player_match_facts AS f CROSS JOIN ref_scope AS s
WHERE {_ROW_FILTER} AND {_SIDE_FILTER};

CREATE VIEW ref_hero_rows AS
SELECT f.* FROM v_hero_match_facts AS f CROSS JOIN ref_scope AS s
WHERE {_ROW_FILTER} AND {_SIDE_FILTER};

-- Bans follow the same row and side rules: a ban counts for the side that made it, and a side
-- filter drops eligible_no_sides games.
CREATE VIEW ref_ban_rows AS
SELECT f.* FROM v_hero_ban_facts AS f CROSS JOIN ref_scope AS s
WHERE {_ROW_FILTER} AND {_SIDE_FILTER};

-- Team rows exist for eligible games only, so the status half of the side rule is implied.
CREATE VIEW ref_team_rows AS
SELECT f.* FROM v_team_match_facts AS f CROSS JOIN ref_scope AS s
WHERE {_ROW_FILTER} AND (s.side IS NULL OR f.side = s.side);

-- Pick-rate denominator: a match has no side, so a side filter only removes no-sides games.
CREATE VIEW ref_scope_matches AS
SELECT f.* FROM v_match_scope AS f CROSS JOIN ref_scope AS s
WHERE {_ROW_FILTER} AND (s.side IS NULL OR f.status = 'eligible');

CREATE MACRO ref_wilson(k, n, sign) AS
    CASE WHEN n > 0 THEN
        LEAST(1.0, GREATEST(0.0,
            (k / n + {_Z_95} * {_Z_95} / (2 * n)
             + sign * {_Z_95} * sqrt((k / n) * (1 - k / n) / n + {_Z_95} * {_Z_95} / (4 * n * n)))
            / (1 + {_Z_95} * {_Z_95} / n)))
    END;

-- A proportion as the contracts' rate object. threshold NULL = the metric has no low-sample rule.
CREATE MACRO ref_rate(k, n, threshold) AS {{
    'numerator': COALESCE(k, 0),
    'denominator': COALESCE(n, 0),
    'value': k / NULLIF(n, 0),
    'low': ref_wilson(k, n, -1),
    'high': ref_wilson(k, n, 1),
    'low_sample': COALESCE(COALESCE(n, 0) < threshold, FALSE)
}};

-- A proportion shown without an interval (its denominator does not count independent trials).
CREATE MACRO ref_share(k, n, threshold) AS {{
    'numerator': COALESCE(k, 0),
    'denominator': COALESCE(n, 0),
    'value': k / NULLIF(n, 0),
    'low': NULL,
    'high': NULL,
    'low_sample': COALESCE(n, 0) < threshold
}};

CREATE MACRO ref_stat(total, divisor, n) AS {{'value': total / NULLIF(divisor, 0), 'n': n}};
"""

_LOW = "(SELECT low_sample_threshold FROM ref_scope)"

# Player and hero rows share these columns. A per-minute rate drops abandoned rows and rows
# without the stat from both sums.
_PERFORMANCE = """
    ref_stat(SUM(kills) + SUM(assists), GREATEST(1, SUM(deaths)), COUNT(*)) AS kda,
    ref_stat(SUM(net_worth) FILTER (abandoned = 0),
             SUM(duration_s) FILTER (abandoned = 0) / 60.0,
             COUNT(*) FILTER (abandoned = 0)) AS souls_per_min,
    ref_stat(SUM(damage) FILTER (abandoned = 0),
             SUM(duration_s) FILTER (abandoned = 0 AND damage IS NOT NULL) / 60.0,
             COUNT(damage) FILTER (abandoned = 0)) AS damage_per_min,
    ref_stat(SUM(healing) FILTER (abandoned = 0),
             SUM(duration_s) FILTER (abandoned = 0 AND healing IS NOT NULL) / 60.0,
             COUNT(healing) FILTER (abandoned = 0)) AS healing_per_min
"""

_PLAYER_COLUMNS = f"""
    COALESCE(SUM(games), 0) AS games,
    COALESCE(SUM(wins), 0) AS wins,
    COALESCE(SUM(games) - SUM(wins), 0) AS losses,
    ref_rate(SUM(wins), SUM(games), {_LOW}) AS win_rate,
    {_PERFORMANCE},
    ref_stat(SUM(kills), COUNT(*), COUNT(*)) AS kills_per_game,
    ref_stat(SUM(deaths), COUNT(*), COUNT(*)) AS deaths_per_game,
    ref_stat(SUM(assists), COUNT(*), COUNT(*)) AS assists_per_game,
    ref_stat(SUM(last_hits) FILTER (abandoned = 0),
             SUM(duration_s) FILTER (abandoned = 0) / 60.0,
             COUNT(*) FILTER (abandoned = 0)) AS last_hits_per_min,
    ref_stat(SUM(denies) FILTER (abandoned = 0),
             SUM(duration_s) FILTER (abandoned = 0) / 60.0,
             COUNT(*) FILTER (abandoned = 0)) AS denies_per_min,
    COALESCE(SUM(games), 0) < {_LOW} AS low_sample
"""

_PLAYERS_OVERALL = f"SELECT {_PLAYER_COLUMNS} FROM ref_player_rows"

# Percentile of souls per minute among players with enough games: 100 x rank / pool, the rank
# counted from the bottom with ties sharing the lower one (RANK() is 1 + rows strictly below).
_PLAYERS = f"""
WITH summary AS (
    SELECT account_id, {_PLAYER_COLUMNS} FROM ref_player_rows GROUP BY account_id
),
pool AS (
    SELECT account_id, souls_per_min.value AS v
    FROM summary
    WHERE games >= (SELECT percentile_min_games FROM ref_scope) AND souls_per_min.value IS NOT NULL
),
ranked AS (
    SELECT
        account_id,
        100.0 * RANK() OVER (ORDER BY v) / COUNT(*) OVER () AS value,
        RANK() OVER (ORDER BY v DESC) AS rank
    FROM pool
)
SELECT
    summary.*,
    {{'value': ranked.value, 'rank': ranked.rank, 'pool': (SELECT COUNT(*) FROM pool)}}
        AS souls_per_min_percentile
FROM summary LEFT JOIN ranked USING (account_id)
ORDER BY account_id
"""

_HEROES = f"""
WITH picked AS (
    SELECT
        hero_id,
        SUM(picks) AS picks,
        SUM(wins) AS wins,
        {_PERFORMANCE}
    FROM ref_hero_rows
    GROUP BY hero_id
),
banned AS (SELECT hero_id, COUNT(*) AS bans FROM ref_ban_rows GROUP BY hero_id),
counts AS (
    SELECT
        (SELECT COUNT(*) FROM ref_scope_matches) AS matches,
        (SELECT COUNT(*) FROM ref_scope_matches WHERE drafted = 1) AS drafted
)
SELECT
    hero_id,
    COALESCE(p.picks, 0) AS picks,
    COALESCE(p.wins, 0) AS wins,
    COALESCE(b.bans, 0) AS bans,
    ref_rate(COALESCE(p.picks, 0), c.matches, NULL) AS pick_rate,
    ref_rate(COALESCE(b.bans, 0), c.drafted, NULL) AS ban_rate,
    ref_rate(COALESCE(p.wins, 0), COALESCE(p.picks, 0), {_LOW}) AS win_rate,
    COALESCE(p.kda, ref_stat(NULL::DOUBLE, NULL::DOUBLE, 0::BIGINT)) AS kda,
    COALESCE(p.souls_per_min, ref_stat(NULL::DOUBLE, NULL::DOUBLE, 0::BIGINT)) AS souls_per_min,
    COALESCE(p.damage_per_min, ref_stat(NULL::DOUBLE, NULL::DOUBLE, 0::BIGINT)) AS damage_per_min,
    COALESCE(p.healing_per_min, ref_stat(NULL::DOUBLE, NULL::DOUBLE, 0::BIGINT)) AS healing_per_min,
    COALESCE(p.picks, 0) < {_LOW} AS low_sample
FROM picked AS p FULL JOIN banned AS b USING (hero_id) CROSS JOIN counts AS c
ORDER BY hero_id
"""

# Team rows have no abandoned flag; a NULL team damage (a player without damage) leaves both
# terms of damage per minute.
_TEAM_COLUMNS = f"""
    COALESCE(SUM(games), 0) AS games,
    COALESCE(SUM(wins), 0) AS wins,
    COALESCE(SUM(games) - SUM(wins), 0) AS losses,
    ref_rate(SUM(wins), SUM(games), {_LOW}) AS win_rate,
    ref_stat(SUM(kills) + SUM(assists), GREATEST(1, SUM(deaths)), COUNT(*)) AS kda,
    ref_stat(SUM(net_worth), SUM(duration_s) / 60.0, COUNT(*)) AS souls_per_min,
    ref_stat(SUM(damage), SUM(duration_s) FILTER (damage IS NOT NULL) / 60.0, COUNT(damage))
        AS damage_per_min,
    ref_stat(SUM(healing), SUM(duration_s) FILTER (healing IS NOT NULL) / 60.0, COUNT(healing))
        AS healing_per_min,
    ref_stat(SUM(objective_damage), COUNT(*), COUNT(*)) AS objective_damage_per_game,
    ref_rate(SUM(first_guardian), SUM(first_guardian_decided), {_LOW}) AS first_guardian_rate,
    ref_share(SUM(mid_boss_claims), SUM(match_mid_boss_claims), {_LOW}) AS mid_boss_control,
    ref_stat(SUM(soul_lead_720), COUNT(soul_lead_720), COUNT(soul_lead_720)) AS soul_lead_720,
    ref_rate(SUM(comeback_wins), SUM(comeback_decided_wins), {_LOW}) AS comeback_rate,
    {{
        'amber': ref_rate(
            SUM(wins) FILTER (side = 'amber'), SUM(games) FILTER (side = 'amber'), {_LOW}),
        'sapphire': ref_rate(
            SUM(wins) FILTER (side = 'sapphire'), SUM(games) FILTER (side = 'sapphire'), {_LOW})
    }} AS side_split,
    COALESCE(SUM(games), 0) < {_LOW} AS low_sample
"""

_TEAMS_OVERALL = f"SELECT {_TEAM_COLUMNS} FROM ref_team_rows"
_TEAMS = f"SELECT team_id, {_TEAM_COLUMNS} FROM ref_team_rows GROUP BY team_id ORDER BY team_id"


def _records(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    """Query rows as dicts; DuckDB structs arrive as nested dicts."""
    cursor = con.execute(sql)
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def install_reference(con: duckdb.DuckDBPyConnection) -> None:
    """Create the scope table and the ``ref_*`` views and macros."""
    con.execute(_SETUP)


def compute_scope(con: duckdb.DuckDBPyConnection, scope: Scope) -> dict[str, Any]:
    """Every reference metric for one scope."""
    con.execute("DELETE FROM ref_scope")
    con.execute(
        "INSERT INTO ref_scope VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            scope.event_id,
            scope.region,
            scope.stage,
            scope.patch_id,
            scope.side,
            scope.last_n_events,
            scope.percentile_min_games,
            scope.low_sample_threshold,
        ],
    )
    (scope_matches,) = _records(con, "SELECT COUNT(*) AS n FROM ref_scope_matches")
    return {
        "scope_matches": scope_matches["n"],
        "all_players": _records(con, _PLAYERS_OVERALL)[0],
        "players": _records(con, _PLAYERS),
        "all_teams": _records(con, _TEAMS_OVERALL)[0],
        "teams": _records(con, _TEAMS),
        "heroes": _records(con, _HEROES),
    }


def _dimensions(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return {
        "events": _records(
            con,
            "SELECT event_id, name, kind, regions, CAST(start_date AS VARCHAR) AS start_date, "
            '"order" FROM ref_events ORDER BY "order"',
        ),
        "regions": [
            r["region"]
            for r in _records(
                con,
                "SELECT DISTINCT region FROM v_match_scope WHERE region IS NOT NULL ORDER BY 1",
            )
        ],
        "stages": [
            r["stage"]
            for r in _records(
                con, "SELECT DISTINCT stage FROM v_match_scope WHERE stage IS NOT NULL ORDER BY 1"
            )
        ],
        "patches": _records(
            con,
            "SELECT patch_id, label, strftime(effective_utc AT TIME ZONE 'UTC', "
            "'%Y-%m-%dT%H:%M:%SZ') AS effective_utc FROM patch WHERE is_gameplay "
            "ORDER BY effective_utc",
        ),
    }


def export_facts(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """The three facts documents, shaped like the pipeline's exports (contracts/facts-*)."""
    dimensions = _dimensions(con)

    def document(kind: str, view: str, order_by: str) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": GENERATED_AT,
            "kind": kind,
            "dimensions": dimensions,
            "rows": _records(con, f"SELECT * FROM {view} ORDER BY {order_by}"),
        }

    hero = document("hero_match", "v_hero_match_facts", "match_id, hero_id")
    hero["scope_matches"] = _records(
        con,
        "SELECT match_id, status, event_id, region, stage, series_id, patch_id, duration_s, "
        "drafted FROM v_match_scope ORDER BY match_id",
    )
    hero["ban_rows"] = _records(
        con,
        "SELECT match_id, hero_id, side, status, event_id, region, stage, series_id, patch_id, "
        "1 AS bans FROM v_hero_ban_facts ORDER BY match_id, hero_id",
    )
    return {
        "player_match": document("player_match", "v_player_match_facts", "match_id, account_id"),
        "team_match": document("team_match", "v_team_match_facts", "match_id, side"),
        "hero_match": hero,
    }


def build_fixture(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """The whole fixture: facts plus the expected metrics of every scope."""
    install_reference(con)
    scopes = []
    for scope in SCOPES:
        parameters = asdict(scope)
        name = parameters.pop("name")
        thresholds = {
            key: parameters.pop(key) for key in ("percentile_min_games", "low_sample_threshold")
        }
        scopes.append(
            {
                "name": name,
                "filter": parameters,
                **thresholds,
                "expected": compute_scope(con, scope),
            }
        )
    return {
        "description": (
            "Differential fixture (plan section 7). Written by tests/differential; refresh with "
            "DLNS_UPDATE_FIXTURES=1 uv run pytest tests/differential. Do not edit by hand."
        ),
        "facts": export_facts(con),
        "scopes": scopes,
    }


def _is_record(value: Any) -> bool:
    """True for a value with no list of objects inside: a facts row, a rate, a list of ids."""
    if isinstance(value, dict):
        return all(_is_record(item) for item in value.values())
    if isinstance(value, list):
        return not any(isinstance(item, dict) for item in value)
    return True


def render_fixture(value: Any, indent: str = "") -> str:
    """Stable JSON text with one record (facts row, expected entity) per line.

    Plain ``json.dumps(indent=...)`` would spread every row over dozens of lines; keeping a
    record on one line keeps the committed fixture and its diffs readable.
    """
    if _is_record(value):
        return json.dumps(value, ensure_ascii=False)
    inner = indent + "  "
    if isinstance(value, dict):
        fields = [
            f"{inner}{json.dumps(key)}: {render_fixture(item, inner)}"
            for key, item in value.items()
        ]
        return "{\n" + ",\n".join(fields) + f"\n{indent}}}"
    items = [f"{inner}{render_fixture(item, inner)}" for item in value]
    return "[\n" + ",\n".join(items) + f"\n{indent}]"

"""Roster spells: contiguous stints of a player on a team, derived from match appearances."""

from __future__ import annotations

import duckdb

# A player's appearances are ordered by match start. Consecutive appearances for the same team
# form one spell; playing for another team in between ends it, so A, B, A gives three spells.
# The two row numbers differ by a constant exactly within such a run (gaps and islands).
# Only fully eligible games carry a team identity, so only they count.
_ROSTER_SPELL_SQL = """
INSERT INTO roster_spell
    (team_id, account_id, first_match_id, last_match_id, first_start, last_start, games)
WITH appearance AS (
    SELECT
        pm.team_id,
        pm.account_id,
        m.match_id,
        m.start_time,
        ROW_NUMBER() OVER (PARTITION BY pm.account_id ORDER BY m.start_time, m.match_id)
        - ROW_NUMBER() OVER (
            PARTITION BY pm.account_id, pm.team_id ORDER BY m.start_time, m.match_id
        ) AS spell
    FROM player_match AS pm
    JOIN match AS m ON m.match_id = pm.match_id
    WHERE pm.team_id IS NOT NULL
)
SELECT
    team_id,
    account_id,
    arg_min(match_id, (start_time, match_id)),
    arg_max(match_id, (start_time, match_id)),
    MIN(start_time),
    MAX(start_time),
    COUNT(*)
FROM appearance
GROUP BY team_id, account_id, spell
ORDER BY team_id, account_id, MIN(start_time)
"""


def insert_roster_spells(con: duckdb.DuckDBPyConnection) -> None:
    """Fill ``roster_spell`` from the ``player_match`` and ``match`` rows already inserted."""
    con.execute(_ROSTER_SPELL_SQL)

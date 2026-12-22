"""How often our MVP estimate names the player the game itself picked.

Reads a built database and compares, for every counted match where the game picked an MVP, that
pick with the one the estimate would make (the same points as ``v_match_mvp``). Prints the
agreement, how often our player is among the game's top three, and the match counts::

    uv run python tools/mvp_agreement.py data/dlns.duckdb
"""

from __future__ import annotations

import argparse

import duckdb

# The estimate of v_match_mvp, with the game's own pick left out of the order.
SQL = """
WITH estimate AS (
    SELECT pm.match_id, pm.mvp_rank,
        ROW_NUMBER() OVER (
            PARTITION BY pm.match_id
            ORDER BY 4000 * pm.kills + 2000 * pm.assists - 3000 * pm.deaths + pm.net_worth DESC,
                pm.kills DESC, pm.net_worth DESC, pm.player_slot
        ) AS place
    FROM v_match_scope AS sc
    JOIN player_match AS pm ON pm.match_id = sc.match_id AND pm.side = sc.winning_side
),
picked AS (SELECT DISTINCT match_id FROM player_match WHERE mvp_rank = 1)
SELECT
    COUNT(*) FILTER (WHERE match_id IN (SELECT match_id FROM picked)),
    COUNT(*) FILTER (WHERE mvp_rank = 1),
    COUNT(*) FILTER (WHERE mvp_rank IS NOT NULL),
    COUNT(*) FILTER (WHERE match_id NOT IN (SELECT match_id FROM picked))
FROM estimate
WHERE place = 1
"""


def agreement(con: duckdb.DuckDBPyConnection) -> tuple[int, int, int, int]:
    """``(matches with a pick, same player, in the game's top three, matches estimated)``."""
    row = con.execute(SQL).fetchone()
    assert row is not None
    return row[0], row[1], row[2], row[3]


def main() -> None:
    """Print the agreement for the database named on the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", help="a database built by dlns.build")
    with duckdb.connect(parser.parse_args().db, read_only=True) as con:
        picked, same, top3, estimated = agreement(con)
    print(f"The game picked an MVP in {picked} counted matches.")
    if picked:
        print(f"Same player: {same} ({same / picked:.1%}); in its top three: {top3 / picked:.1%}.")
    print(f"Matches with an estimated MVP: {estimated}.")


if __name__ == "__main__":
    main()

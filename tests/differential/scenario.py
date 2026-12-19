"""The database the differential test runs on: the toy matches plus three edge-case matches.

``tests/db/conftest.py`` supplies M1-M4 (see its docstring). They share one patch (unknown) and
all have a decided first guardian, so three invented matches in a third event add what the
scope list needs:

* M5 (900000010): ``eligible``, EU group stage, on a known patch. AUSKR (amber) beat Nocturne
  in 600 s and led at every snapshot, so the win is decided and is not a comeback. Both sides
  took a guardian at 300 s (first guardian undecided by a tie), there is no 720 s snapshot
  (no soul lead at 12:00), no mid boss was claimed, and one player has no healing recorded.
* M6 (900000011): ``eligible``, NA playoffs, same patch. Team Focus (sapphire) beat Nocturne in
  1000 s. No snapshots at all (comeback undecided for the winner), no guardian fell (first
  guardian undecided by absence), sapphire claimed the only mid boss, one player abandoned.
* M7 (900000012): ``eligible_no_sides``, ungrouped game of the same two-region event, so its
  region and stage are unknown. Amber won in 1200 s.
"""

from __future__ import annotations

import duckdb
from db.conftest import M1, M1_PLAYERS, populate_toy

from dlns.db import create_database

M5, M6, M7 = 900000010, 900000011, 900000012
PATCH = "2026-12-15"
EVENT = "shift07"

# Canonical lane of each test guardian, by raw objective id (and raw lane).
_GUARDIAN_LANE = {1: "left", 3: "center", 4: "right"}


def _side(raw_team: int) -> str:
    return "amber" if raw_team == 0 else "sapphire"


def _insert_match(
    con: duckdb.DuckDBPyConnection,
    match_id: int,
    start: str,
    duration_s: int,
    winner: int,
    teams: tuple[str | None, str | None],
) -> None:
    """Insert a match on the known patch, its two sides and twelve players.

    Slots 1-6 play amber and 7-12 sapphire. Stats differ by slot so that per-player numbers
    are distinct: slot ``s`` has ``s % 4`` kills, ``s % 3`` deaths, ``s`` assists, and so on.
    """
    con.execute(
        "INSERT INTO match VALUES (?, ?, ?, ?, ?, 2, 1, ?, FALSE)",
        [match_id, start, duration_s, winner, _side(winner), PATCH],
    )
    con.executemany(
        "INSERT INTO match_side (match_id, side, raw_team, team_id) VALUES (?, ?, ?, ?)",
        [[match_id, _side(raw), raw, teams[raw]] for raw in (0, 1)],
    )
    con.executemany(
        """
        INSERT INTO player_match (
            match_id, account_id, player_slot, raw_team, side, team_id, hero_id,
            kills, deaths, assists, net_worth, last_hits, denies, level, damage, healing
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 20, ?, ?)
        """,
        [
            [
                match_id,
                account_id,
                slot,
                raw_team,
                _side(raw_team),
                teams[raw_team],
                hero_id,
                slot % 4,
                slot % 3,
                slot,
                10000 + 500 * slot,
                50 + slot,
                slot % 5,
                8000 + 300 * slot,
                100 * slot,
            ]
            for account_id, slot, raw_team, hero_id, *_ in M1_PLAYERS
        ],
    )


def _insert_guardian(
    con: duckdb.DuckDBPyConnection, match_id: int, raw_id: int, owner: int, destroyed_s: int
) -> None:
    con.execute(
        "INSERT INTO objective VALUES (?, ?, ?, ?, ?, 'guardian', ?, ?, ?, ?, 1500, 0)",
        [
            match_id,
            raw_id,
            owner,
            _side(owner),
            _side(1 - owner),
            raw_id,
            _GUARDIAN_LANE[raw_id],
            destroyed_s,
            destroyed_s - 60,
        ],
    )


def _insert_edge_cases(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO event VALUES (?, 'Night Shift #07', 'shift', ['EU', 'NA'], "
        "'2026-12-18', '2026-12-18')",
        [EVENT],
    )
    con.execute("INSERT INTO team VALUES ('nocturne', 'Nocturne')")
    con.execute(
        "INSERT INTO patch VALUES (?, '12-15-2026 Update', '2026-12-15 20:00:00+00', NULL, NULL, "
        "TRUE)",
        [PATCH],
    )
    con.execute(
        """
        INSERT INTO series VALUES
          ('shift07-groups-auskr-nocturne', ?, 'EU', 'group_stage', 'auskr', 'nocturne', 'bo1',
           'completed', NULL, NULL),
          ('shift07-playoffs-nocturne-focus', ?, 'NA', 'playoffs', 'nocturne', 'team-focus',
           'bo3', 'in_progress', NULL, NULL)
        """,
        [EVENT, EVENT],
    )
    con.execute(
        """
        INSERT INTO game (game_key, event_id, series_id, game_number, match_id, amber_team_id,
                          sapphire_team_id, status, source) VALUES
          ('shift07-groups-auskr-nocturne-g1', ?, 'shift07-groups-auskr-nocturne', 1, ?,
           'auskr', 'nocturne', 'eligible', 'manual'),
          ('shift07-playoffs-nocturne-focus-g1', ?, 'shift07-playoffs-nocturne-focus', 1, ?,
           'nocturne', 'team-focus', 'eligible', 'manual'),
          ('shift07-m900000012', ?, NULL, NULL, ?, NULL, NULL, 'eligible_no_sides', 'dlns_repo')
        """,
        [EVENT, M5, EVENT, M6, EVENT, M7],
    )

    _insert_match(con, M5, "2026-12-18 18:00:00+00", 600, 0, ("auskr", "nocturne"))
    con.execute(
        "UPDATE player_match SET healing = NULL WHERE match_id = ? AND player_slot = 8", [M5]
    )
    # Every expected snapshot (180, 360, 540 and the end at 600 s) with all twelve players;
    # amber (slots 1-6) is ahead in each, so its win is known not to be a comeback.
    con.executemany(
        "INSERT INTO snapshot (match_id, account_id, t_s, net_worth, kills, deaths, assists) "
        "VALUES (?, ?, ?, ?, 0, 0, 0)",
        [
            [M5, account_id, t_s, t_s * (12 if slot <= 6 else 10)]
            for account_id, slot, *_ in M1_PLAYERS
            for t_s in (180, 360, 540, 600)
        ],
    )
    _insert_guardian(con, M5, 1, owner=1, destroyed_s=300)
    _insert_guardian(con, M5, 3, owner=0, destroyed_s=300)

    _insert_match(con, M6, "2026-12-18 20:00:00+00", 1000, 1, ("nocturne", "team-focus"))
    con.execute(
        "UPDATE player_match SET abandoned_s = 400 WHERE match_id = ? AND player_slot = 3", [M6]
    )
    con.execute("INSERT INTO mid_boss VALUES (?, 1, 800, 1, 1, 'sapphire', 'sapphire')", [M6])

    _insert_match(con, M7, "2026-12-18 22:00:00+00", 1200, 0, (None, None))
    _insert_drafts(con)


# Heroes 901-903 are never picked in the scenario, so they are banned-only wherever they appear.
_BANS = {
    # M1 (APAC finals, eligible): amber bans a picked hero (85) and a banned-only hero.
    M1: [("amber", 85), ("amber", 901), ("sapphire", 902)],
    # M5 (EU group stage, eligible): 901 is banned again, 903 for the first time.
    M5: [("amber", 901), ("sapphire", 903)],
    # M7 (eligible_no_sides): a sapphire ban a side filter must drop from both terms.
    M7: [("amber", 902), ("sapphire", 903), ("sapphire", 85)],
}


def _insert_drafts(con: duckdb.DuckDBPyConnection) -> None:
    """Bans for three matches. M2-M4 and M6 have no draft, so they stay out of ban rate."""
    con.executemany(
        "INSERT INTO draft (match_id, draft_order, side, kind, hero_id) VALUES (?, ?, ?, 'ban', ?)",
        [
            [match_id, order, side, hero_id]
            for match_id, bans in _BANS.items()
            for order, (side, hero_id) in enumerate(bans, start=1)
        ],
    )


def build_database() -> duckdb.DuckDBPyConnection:
    """An in-memory database holding the toy matches and the three edge-case matches."""
    con = create_database()
    populate_toy(con)
    _insert_edge_cases(con)
    return con

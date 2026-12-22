"""Toy database fixtures: three eligible-ish matches plus one rejected game.

The first match is a trimmed copy of real match 152324662 (AUSKR amber vs Team Focus sapphire,
sapphire won in 2591 s, amber took the first guardian at 442 s). The other two are invented so
that hand-computed sums cover side swaps, a missing stat, an abandon, a comeback, an
``eligible_no_sides`` game and a ``rejected`` game:

* M2 (900000001): sides swapped, amber (Team Focus) wins a 1800 s game after trailing 36k vs 54k
  souls at 12:00; one player has no damage recorded and one abandoned.
* M3 (900000002): ``eligible_no_sides`` (no teams), sapphire wins in 1500 s.
* M4 (900000003): ``rejected``; it must never reach a fact view.
"""

from __future__ import annotations

from collections.abc import Iterator

import duckdb
import pytest

from dlns.db import create_database

M1, M2, M3, M4 = 152324662, 900000001, 900000002, 900000003

# account_id, slot, raw_team, hero_id, k, d, a, net_worth, last_hits, denies, level, lane,
# damage, healing (real values for match 152324662).
M1_PLAYERS: list[tuple[int, int, int, int, int, int, int, int, int, int, int, int, int, int]] = [
    (446919781, 1, 0, 85, 4, 1, 13, 46066, 210, 7, 35, 4, 50707, 203),
    (24362522, 2, 0, 72, 4, 5, 15, 45925, 151, 2, 35, 4, 27547, 14069),
    (907919993, 3, 0, 19, 11, 4, 8, 54646, 261, 2, 36, 6, 42863, 15726),
    (164010109, 4, 0, 10, 0, 9, 12, 39200, 187, 4, 33, 1, 29165, 1765),
    (147680253, 5, 0, 16, 5, 6, 13, 41775, 98, 1, 33, 6, 31697, 8657),
    (1834819806, 6, 0, 25, 3, 5, 10, 46770, 315, 2, 35, 1, 26100, 15713),
    (896290672, 7, 1, 52, 8, 4, 10, 54711, 216, 5, 36, 1, 32291, 10668),
    (685742997, 8, 1, 31, 3, 6, 19, 45940, 115, 5, 35, 4, 38634, 14776),
    (1920728237, 9, 1, 65, 6, 6, 15, 50603, 194, 6, 36, 4, 34073, 3559),
    (257532919, 10, 1, 14, 3, 6, 21, 44041, 123, 1, 34, 6, 27145, 5506),
    (1810436837, 11, 1, 50, 10, 1, 13, 64405, 304, 0, 36, 6, 91775, 1882),
    (348149028, 12, 1, 67, 0, 4, 22, 45809, 230, 7, 35, 1, 24877, 6509),
]
# Real net worth at the 720 s and 1800 s snapshots, by slot.
M1_NW_720 = [8919, 9599, 12437, 8870, 8886, 9171, 8932, 8426, 8659, 9216, 12559, 8340]
M1_NW_1800 = [27127, 32181, 40450, 25483, 26179, 33990, 26331, 23855, 28740, 25051, 39893, 24751]

ACCOUNTS = [p[0] for p in M1_PLAYERS]
HEROES = {
    85: "Solomon",
    72: "Billy",
    19: "Shiv",
    10: "Paradox",
    16: "Calico",
    25: "Warden",
    52: "Mirage",
    31: "Lash",
    65: "Venator",
    14: "Holliday",
    50: "Pocket",
    67: "Paige",
}

# Curated game columns the toy rows fill, in order.
GAME = (
    "game (game_key, event_id, series_id, game_number, match_id, amber_team_id, sapphire_team_id,"
    " status, note, source, source_ref, vod_url)"
)

# Test-only objective ids. Only 0 (Core) and 1/3/4 (Tier1Lane1/3/4) are verified raw ids; the
# full 0-15 table is built from bulk-endpoint names by the registry (plan section 9).
OBJECTIVE_KINDS = [
    (0, "Core", "patron", None),
    (1, "Tier1Lane1", "guardian", 1),
    (3, "Tier1Lane3", "guardian", 3),
    (4, "Tier1Lane4", "guardian", 4),
]
LANE = {1: "left", 3: "center", 4: "right"}


def _side(raw_team: int) -> str:
    return "amber" if raw_team == 0 else "sapphire"


def _insert_curated(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO event VALUES ('shift06', 'Night Shift #06', 'shift', ['APAC'], "
        "'2026-12-11', '2026-12-11'), ('open1', 'Night Shift Open 1', 'open', ['EU', 'NA'], "
        "'2026-11-28', NULL)"
    )
    con.execute("INSERT INTO team VALUES ('auskr', 'AUSKR'), ('team-focus', 'Team Focus')")
    con.executemany("INSERT INTO player VALUES (?, NULL)", [[a] for a in ACCOUNTS])
    con.execute(
        "INSERT INTO series VALUES ('shift06-finals-auskr-focus', 'shift06', 'APAC', 'finals', "
        "'auskr', 'team-focus', 'bo3', 'in_progress', NULL, NULL)"
    )
    con.execute(
        f"""
        INSERT INTO {GAME} VALUES
          ('shift06-finals-auskr-focus-g1', 'shift06', 'shift06-finals-auskr-focus', 1, ?,
           'auskr', 'team-focus', 'eligible', NULL, 'manual', 'labels/dlns_shift06_apac', NULL),
          ('shift06-finals-auskr-focus-g2', 'shift06', 'shift06-finals-auskr-focus', 2, ?,
           'team-focus', 'auskr', 'eligible', NULL, 'manual', NULL, NULL),
          ('open1-m900000002', 'open1', NULL, NULL, ?, NULL, NULL, 'eligible_no_sides', NULL,
           'dlns_repo', 'data/matches.json', NULL),
          ('open1-m900000003', 'open1', NULL, NULL, ?, NULL, NULL, 'rejected',
           'not 12 players', 'dlns_repo', 'data/matches.json', NULL)
        """,
        [M1, M2, M3, M4],
    )
    con.executemany("INSERT INTO objective_kind VALUES (?, ?, ?, ?)", OBJECTIVE_KINDS)
    con.executemany(
        "INSERT INTO hero VALUES (?, ?, ?, NULL)",
        [[h, n, f"hero_{n.lower()}"] for h, n in HEROES.items()],
    )


def _insert_match(
    con: duckdb.DuckDBPyConnection, match_id: int, start: str, duration: int, winner: int
) -> None:
    con.execute(
        "INSERT INTO match VALUES (?, ?, ?, ?, ?, 2, 1, NULL, ?)",
        [match_id, start, duration, winner, _side(winner), match_id == M1],
    )


def _insert_m1(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(con, M1, "2026-12-11 10:31:37+00", 2591, 1)
    con.execute(
        "INSERT INTO match_side VALUES (?, 'amber', 0, 'auskr'), (?, 'sapphire', 1, 'team-focus')",
        [M1, M1],
    )
    rows = []
    for acc, slot, team, hero, k, d, a, nw, lh, dn, lvl, lane, dmg, heal in M1_PLAYERS:
        team_id = "auskr" if team == 0 else "team-focus"
        rows.append(
            [
                M1,
                acc,
                slot,
                team,
                _side(team),
                team_id,
                hero,
                lane,
                None,
                k,
                d,
                a,
                nw,
                lh,
                dn,
                lvl,
                dmg,
                heal,
                None,
            ]
        )
    con.executemany(
        "INSERT INTO player_match VALUES (" + ", ".join(["?"] * 19) + ", NULL)",
        rows,
    )
    snaps = []
    for i, acc in enumerate(ACCOUNTS):
        snaps.append([M1, acc, 720, M1_NW_720[i]])
        snaps.append([M1, acc, 1800, M1_NW_1800[i]])
        snaps.append([M1, acc, 2591, M1_PLAYERS[i][7]])
    con.executemany(
        "INSERT INTO snapshot (match_id, account_id, t_s, net_worth, kills, deaths, assists) "
        "VALUES (?, ?, ?, ?, 0, 0, 0)",
        snaps,
    )
    # raw_team = owner (loser); real destroyed times and player damage from the payload.
    objectives = [
        (1, 1, 442, 47, 3901),
        (4, 1, 534, 78, 3674),
        (3, 1, 587, 45, 4257),
        (4, 0, 631, 109, 4315),
        (1, 0, 696, 258, 4349),
        (3, 0, 794, 222, 3528),
        (0, 0, 2591, 2452, 9328),
        (0, 1, None, None, 0),
    ]
    _insert_objectives(con, M1, objectives)
    con.execute(
        "INSERT INTO mid_boss VALUES "
        "(?, 1, 1115, 0, 0, 'amber', 'amber'), (?, 2, 1691, 0, 0, 'amber', 'amber'), "
        "(?, 3, 2068, 1, 1, 'sapphire', 'sapphire'), (?, 4, 2436, 1, 1, 'sapphire', 'sapphire')",
        [M1] * 4,
    )
    con.execute(
        "INSERT INTO pause VALUES (?, 1, 9, 0, 2), (?, 2, 9, 240, 2), (?, 3, 739, 0, 11), "
        "(?, 4, 739, 10, 2)",
        [M1] * 4,
    )


def _insert_objectives(
    con: duckdb.DuckDBPyConnection,
    match_id: int,
    objectives: list[tuple[int, int, int | None, int | None, int]],
) -> None:
    kinds = {k[0]: k for k in OBJECTIVE_KINDS}
    rows = []
    for raw_id, raw_team, destroyed, first_damage, damage in objectives:
        _, _, kind, raw_lane = kinds[raw_id]
        lost = _side(raw_team)
        taken = _side(1 - raw_team)
        lane = LANE[raw_lane] if raw_lane is not None else None
        rows.append(
            [
                match_id,
                raw_id,
                raw_team,
                lost,
                taken,
                kind,
                raw_lane,
                lane,
                destroyed,
                first_damage,
                damage,
                0,
            ]
        )
    con.executemany("INSERT INTO objective VALUES (" + ", ".join(["?"] * 12) + ")", rows)


def _insert_toy_players(
    con: duckdb.DuckDBPyConnection,
    match_id: int,
    swap: bool,
    teams: dict[int, str | None],
    stats: tuple[int, int, int, int, int, int],
) -> None:
    """Insert the 12 M1 accounts with uniform stats (k, d, a, net worth, damage, healing)."""
    k, d, a, nw, dmg, heal = stats
    rows = []
    for acc, slot, team, hero, *_ in M1_PLAYERS:
        raw = 1 - team if swap else team
        rows.append(
            [
                match_id,
                acc,
                slot,
                raw,
                _side(raw),
                teams[raw],
                hero,
                None,
                None,
                k,
                d,
                a,
                nw,
                100,
                1,
                30,
                dmg,
                heal,
                None,
            ]
        )
    con.executemany("INSERT INTO player_match VALUES (" + ", ".join(["?"] * 19) + ", NULL)", rows)


def _insert_m2(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(con, M2, "2026-12-11 11:30:00+00", 1800, 0)
    con.execute(
        "INSERT INTO match_side VALUES (?, 'amber', 0, 'team-focus'), (?, 'sapphire', 1, 'auskr')",
        [M2, M2],
    )
    _insert_toy_players(con, M2, True, {0: "team-focus", 1: "auskr"}, (1, 1, 2, 30000, 20000, 1000))
    # Slot 1 (AUSKR, now sapphire) has no damage recorded; slot 12 (Focus, amber) abandoned.
    con.execute(
        "UPDATE player_match SET damage = NULL WHERE match_id = ? AND player_slot = 1", [M2]
    )
    con.execute(
        "UPDATE player_match SET abandoned_s = 900 WHERE match_id = ? AND player_slot = 12", [M2]
    )
    snaps = [
        [M2, acc, 720, 6000 if slot >= 7 else 9000] for acc, slot, *_ in M1_PLAYERS
    ]  # slots 7-12 are amber in M2
    con.executemany(
        "INSERT INTO snapshot (match_id, account_id, t_s, net_worth, kills, deaths, assists) "
        "VALUES (?, ?, ?, ?, 0, 0, 0)",
        snaps,
    )
    _insert_objectives(con, M2, [(1, 0, 500, 100, 2000), (3, 1, None, 300, 700)])


def _insert_m3_m4(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(con, M3, "2025-10-01 18:00:00+00", 1500, 1)
    con.execute(
        "INSERT INTO match_side VALUES (?, 'amber', 0, NULL), (?, 'sapphire', 1, NULL)", [M3, M3]
    )
    _insert_toy_players(con, M3, True, {0: None, 1: None}, (2, 0, 0, 20000, 10000, 0))
    _insert_match(con, M4, "2025-10-01 19:00:00+00", 1200, 0)
    _insert_toy_players(con, M4, False, {0: None, 1: None}, (9, 9, 9, 99999, 99999, 9))


def populate_toy(con: duckdb.DuckDBPyConnection) -> None:
    """Insert the four toy matches and their curated rows into an empty schema."""
    _insert_curated(con)
    _insert_m1(con)
    _insert_m2(con)
    _insert_m3_m4(con)


@pytest.fixture
def empty_db() -> Iterator[duckdb.DuckDBPyConnection]:
    """A fresh in-memory database with the schema applied and no rows."""
    con = create_database()
    yield con
    con.close()


@pytest.fixture
def toy_db(empty_db: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """The schema populated with the toy matches described in the module docstring."""
    populate_toy(empty_db)
    return empty_db

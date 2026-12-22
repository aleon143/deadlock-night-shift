"""Players credited in a key moment, on the toy match M1 with hand-placed kills and assists."""

from __future__ import annotations

import duckdb
import pytest
from db.conftest import ACCOUNTS, M1, M1_NW_720, M1_NW_1800, populate_toy

from dlns.db import create_database
from dlns.winprob.credit import MAX_PLAYERS, Credits, PlayerCredit
from dlns.winprob.moments import Moment, Point


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    con = create_database()
    populate_toy(con)
    con.execute("DELETE FROM death WHERE match_id = ?", [M1])
    return con


def _moment(start: int, end: int, *, amber: bool = True) -> Moment:
    p = 0.7 if amber else 0.3
    return Moment(1, Point(start, 0.5, 0), Point(end, p, 0), {"amber": 0, "sapphire": 0}, (), ())


def _players(con: duckdb.DuckDBPyConnection, side: str) -> list[tuple[int, int]]:
    return con.execute(
        "SELECT player_slot, account_id FROM player_match WHERE match_id = ? AND side = ? "
        "ORDER BY player_slot",
        [M1, side],
    ).fetchall()


def _kill(con: duckdb.DuckDBPyConnection, index: int, victim: int, t_s: int, slot: int) -> None:
    con.execute(
        "INSERT INTO death (match_id, account_id, death_index, t_s, killer_slot, death_duration_s) "
        "VALUES (?, ?, ?, ?, ?, 10)",
        [M1, victim, index, t_s, slot],
    )


def _assists(con: duckdb.DuckDBPyConnection, account: int, t_s: int, total: int) -> None:
    con.execute(
        "UPDATE snapshot SET assists = ? WHERE match_id = ? AND account_id = ? AND t_s = ?",
        [total, M1, account, t_s],
    )


def _souls(account: int) -> int:
    i = ACCOUNTS.index(account)
    return M1_NW_1800[i] - M1_NW_720[i]


def test_kills_in_the_stretch_and_assist_and_soul_gains(con: duckdb.DuckDBPyConnection) -> None:
    amber, sapphire = _players(con, "amber"), _players(con, "sapphire")
    slot, account = amber[2]
    victim = sapphire[0][1]
    _kill(con, 1, victim, 720, slot)  # at the start: the stretch before
    _kill(con, 2, victim, 721, slot)
    _kill(con, 3, victim, 1800, slot)  # at the end: inside
    _kill(con, 4, victim, 1801, slot)  # after the end
    _kill(con, 5, amber[0][1], 900, slot)  # his own side: not a kill
    _kill(con, 6, victim, 950, 0)  # a non-hero unit: no one's
    _assists(con, account, 720, 2)
    _assists(con, account, 1800, 5)
    top = Credits(con).top_players(M1, _moment(720, 1800))[0]
    assert (top.slot, top.account_id) == (slot, account)
    assert (top.kills, top.assists, top.souls) == (2, 3, _souls(account))


def test_order_is_takedowns_then_kills_then_souls(con: duckdb.DuckDBPyConnection) -> None:
    amber, victim = _players(con, "amber"), _players(con, "sapphire")[0][1]
    (a_slot, a), (b_slot, _), (_, c) = amber[0], amber[1], amber[2]
    _kill(con, 1, victim, 800, b_slot)
    _kill(con, 2, victim, 900, b_slot)
    _kill(con, 3, victim, 1000, a_slot)
    _assists(con, a, 1800, 1)  # one kill, one assist: level on takedowns, behind on kills
    _assists(con, c, 1800, 3)  # three assists: first
    top = Credits(con).top_players(M1, _moment(720, 1800))
    assert [p.slot for p in top] == [amber[2][0], b_slot, a_slot]


def test_without_takedowns_the_soul_gain_decides(con: duckdb.DuckDBPyConnection) -> None:
    for side in ("amber", "sapphire"):
        top = Credits(con).top_players(M1, _moment(720, 1800, amber=side == "amber"))
        gains = sorted((_souls(a) for _, a in _players(con, side)), reverse=True)
        assert [p.souls for p in top] == gains[:MAX_PLAYERS]
        assert {p.account_id for p in top} <= {a for _, a in _players(con, side)}


def test_a_stretch_from_the_start_counts_from_zero(con: duckdb.DuckDBPyConnection) -> None:
    top: list[PlayerCredit] = Credits(con).top_players(M1, _moment(0, 720))
    assert [p.souls for p in top] == [M1_NW_720[ACCOUNTS.index(p.account_id)] for p in top]

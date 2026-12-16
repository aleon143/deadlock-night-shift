"""Offline tests of tools/cross_check.py: parsing, comparison and the roster side check.

The network run is manual (docs/research/cross-check.md). These tests pin the logic that
decides whether two sources agree, using responses saved from that run, so a parser change
that silently stops comparing values (and so reports "all agree") fails here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import duckdb
import pytest

# Loaded by path under another name: this test package is itself called ``cross_check``.
_SPEC = importlib.util.spec_from_file_location(
    "tools_cross_check", Path(__file__).resolve().parents[2] / "tools" / "cross_check.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
cc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = cc  # dataclasses look their module up while being created
_SPEC.loader.exec_module(cc)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cross_check"


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def ours_152324662() -> cc.MatchLine:
    return cc.parse_export_page(load_json("export_152324662.json"))


@pytest.fixture
def api_152324662() -> tuple[cc.MatchLine, list[cc.Diff]]:
    raw = load_json("api_152324662.json")
    per_account = {int(k): (v[0], v[1]) for k, v in raw["per_account"].items()}
    line = cc.build_api_line(152324662, raw["game_stats"], raw["hero_stats"], per_account)
    return line, cc.api_self_check(152324662, raw["hero_stats"], per_account)


# ----------------------------------------------------------------------------- dlns-stats


def test_dlns_page_parses_every_player_and_the_summary() -> None:
    page = (FIXTURES / "dlns_38787362.html").read_text(encoding="utf-8")
    line = cc.parse_dlns_page(page, 38787362)
    assert line is not None
    assert len(line.players) == 12
    assert line.duration_s == 22 * 60 + 50
    assert line.winning_team == "Hydra Nation"
    lash = next(p for p in line.players if p.account_id == 1387549649)
    assert (lash.hero_id, lash.kills, lash.deaths, lash.assists) == (31, 5, 3, 11)
    assert (lash.net_worth, lash.damage, lash.won, lash.team) == (
        26067,
        17501,
        True,
        "Hydra Nation",
    )
    assert {p.team for p in line.players if not p.won} == {"PKP"}


def test_client_rendered_page_is_reported_unusable() -> None:
    shell = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
    assert cc.parse_dlns_page(shell, 1) is None


@pytest.mark.parametrize(("text", "seconds"), [("22:50", 1370), ("0:59", 59), ("1:02:03", 3723)])
def test_parse_duration(text: str, seconds: int) -> None:
    assert cc.parse_duration(text) == seconds


def test_winning_team_is_the_last_part_of_the_summary() -> None:
    page = (
        "<h1>A vs B</h1><p>Night Shift · Week 9 · NA · Team · With Dots won in 30:00</p>"
        '<h3>A</h3><table><tbody><tr><td><a href="/player/1">x</a></td><td><a href="/hero/2">'
        "y</a></td><td>1/2/3</td><td>1,000</td><td>2,000</td><td>Win</td></tr></tbody></table>"
    )
    line = cc.parse_dlns_page(page, 9)
    assert line is not None
    assert line.winning_team == "With Dots"
    assert line.duration_s == 1800


# ----------------------------------------------------------------------------- deadlock-api


def test_api_responses_agree_with_our_export(
    ours_152324662: cc.MatchLine, api_152324662: tuple[cc.MatchLine, list[cc.Diff]]
) -> None:
    api, self_diffs = api_152324662
    assert self_diffs == []
    assert api.winning_side == "sapphire"
    assert api.duration_s == 2591
    tally = cc.Tally()
    assert cc.compare(ours_152324662, api, "api", tally) == []
    # Every stat was really compared for all twelve players, not skipped as missing.
    for stat in ("kills", "deaths", "assists", "net_worth", "damage", "healing", "hero_id"):
        assert tally.compared[("api", stat)] == 12
        assert tally.agreed[("api", stat)] == 12


def test_api_side_follows_the_win_flag(api_152324662: tuple[cc.MatchLine, list[cc.Diff]]) -> None:
    api, _ = api_152324662
    sides = {p.side for p in api.players if p.won}
    assert sides == {"sapphire"}
    assert sum(1 for p in api.players if p.side == "amber") == 6


def test_api_self_check_catches_a_roster_row_that_disagrees() -> None:
    raw = load_json("api_152324662.json")
    per_account = {int(k): (v[0], v[1]) for k, v in raw["per_account"].items()}
    heroes = [dict(h) for h in raw["hero_stats"]]
    heroes[0]["total_kills"] += 1
    diffs = cc.api_self_check(152324662, heroes, per_account)
    assert [d.stat for d in diffs] == ["roster_total_kills"]


# ----------------------------------------------------------------------------- compare


def test_compare_reports_each_changed_value(ours_152324662: cc.MatchLine) -> None:
    first = ours_152324662.players[0]
    changed = replace(first, kills=(first.kills or 0) + 1, damage=None)
    theirs = replace(ours_152324662, players=(changed, *ours_152324662.players[1:]))
    tally = cc.Tally()
    diffs = cc.compare(ours_152324662, theirs, "x", tally)
    assert [(d.subject, d.stat) for d in diffs] == [(f"player {first.account_id}", "kills")]
    # A value the source does not show is not compared (and so cannot "agree").
    assert tally.compared[("x", "damage")] == 11


def test_compare_flags_an_unknown_account(ours_152324662: cc.MatchLine) -> None:
    stranger = replace(ours_152324662.players[0], account_id=1)
    theirs = replace(ours_152324662, players=(stranger, *ours_152324662.players[1:]))
    diffs = cc.compare(ours_152324662, theirs, "x", cc.Tally())
    assert [(d.stat, d.theirs) for d in diffs] == [("account_id", 1)]


def _with_team_headings(ours: cc.MatchLine, names: dict[str, str], winner: str) -> cc.MatchLine:
    players = tuple(replace(p, side=None, team=names[p.side or ""]) for p in ours.players)
    return replace(ours, teams={}, winning_side=None, winning_team=winner, players=players)


def test_team_headings_matching_our_sides_agree(ours_152324662: cc.MatchLine) -> None:
    theirs = _with_team_headings(
        ours_152324662, {"amber": "auskr", "sapphire": "TEAM FOCUS"}, "Team Focus"
    )
    tally = cc.Tally()
    assert cc.compare(ours_152324662, theirs, "dlns-stats", tally) == []
    assert tally.compared[("dlns-stats", "team")] == 2
    assert tally.agreed[("dlns-stats", "winning_team")] == 1


def test_reversed_team_headings_are_a_side_attribution_diff(ours_152324662: cc.MatchLine) -> None:
    theirs = _with_team_headings(
        ours_152324662, {"amber": "Team Focus", "sapphire": "AUSKR"}, "AUSKR"
    )
    diffs = cc.compare(ours_152324662, theirs, "dlns-stats", cc.Tally())
    assert {(d.subject, d.stat, d.cause) for d in diffs} == {
        ("amber side", "team", cc.SIDE_ERROR),
        ("sapphire side", "team", cc.SIDE_ERROR),
        ("match", "winning_team", cc.SIDE_ERROR),
    }


def test_a_former_team_name_matches_through_the_aliases(ours_152324662: cc.MatchLine) -> None:
    theirs = _with_team_headings(
        ours_152324662, {"amber": "Old Name", "sapphire": "Team Focus"}, "Team Focus"
    )
    aliases = {"auskr": {"auskr", "old name"}}
    assert cc.compare(ours_152324662, theirs, "dlns-stats", cc.Tally(), aliases) == []


def test_games_without_registry_sides_skip_the_team_check(ours_152324662: cc.MatchLine) -> None:
    no_sides = replace(
        ours_152324662,
        teams={"amber": None, "sapphire": None},
        winning_team=None,
        players=tuple(replace(p, team=None) for p in ours_152324662.players),
    )
    theirs = _with_team_headings(ours_152324662, {"amber": "A", "sapphire": "B"}, "B")
    tally = cc.Tally()
    assert cc.compare(no_sides, theirs, "dlns-stats", tally) == []
    assert tally.compared[("dlns-stats", "team")] == 0


# ----------------------------------------------------------------------------- rosters


def test_roster_majority_needs_a_strict_majority() -> None:
    rows = [("amber", "a", 10), ("amber", "b", 2), ("sapphire", "c", 3), ("sapphire", "d", 3)]
    assert cc.roster_majority(rows) == {"amber": "a", "sapphire": None}


def test_swapped_rosters_are_flagged() -> None:
    tally = cc.Tally()
    diffs = cc.compare_rosters(
        7, {"amber": "a", "sapphire": "b"}, {"amber": "b", "sapphire": None}, tally
    )
    assert [(d.subject, d.ours, d.theirs) for d in diffs] == [("amber side", "a", "b")]
    assert tally.compared[("rosters", "team")] == 1


def _tiny_db() -> duckdb.DuckDBPyConnection:
    """Three games of one series: the same six accounts are always amber, but the registry
    names the second game's sides the other way round (the week 4 EU finals pattern)."""
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE match (match_id BIGINT, start_time TIMESTAMPTZ, duration_s INT, "
        "winning_side VARCHAR)"
    )
    con.execute("CREATE TABLE match_side (match_id BIGINT, side VARCHAR, team_id VARCHAR)")
    con.execute("CREATE TABLE team (team_id VARCHAR, display_name VARCHAR)")
    con.execute("CREATE TABLE team_alias (alias VARCHAR, team_id VARCHAR)")
    con.execute(
        "CREATE TABLE player_match (match_id BIGINT, account_id BIGINT, player_slot INT, "
        "side VARCHAR, team_id VARCHAR, hero_id INT, kills INT, deaths INT, assists INT, "
        "net_worth INT, damage BIGINT, healing BIGINT, last_hits INT, denies INT, level INT)"
    )
    con.execute("INSERT INTO team VALUES ('x', 'Team X'), ('y', 'Team Y')")
    con.execute("INSERT INTO team_alias VALUES ('Old X', 'x')")
    games = {1: ("x", "y"), 2: ("y", "x"), 3: ("x", "y")}
    for mid, (amber, sapphire) in games.items():
        con.execute(
            "INSERT INTO match VALUES (?, TIMESTAMPTZ '2025-09-03 20:00:00+00' + "
            "INTERVAL (?) HOUR, 1800, 'amber')",
            [mid, mid],
        )
        con.execute(
            "INSERT INTO match_side VALUES (?, 'amber', ?), (?, 'sapphire', ?)",
            [mid, amber, mid, sapphire],
        )
        for slot in range(12):
            side, team = ("amber", amber) if slot < 6 else ("sapphire", sapphire)
            con.execute(
                "INSERT INTO player_match VALUES (?, ?, ?, ?, ?, ?, 1, 2, 3, 1000, 500, 50, "
                "10, 1, 20)",
                [mid, 100 + slot, slot + 1, side, team, slot + 1],
            )
    return con


def test_roster_sql_finds_the_reversed_game() -> None:
    con = _tiny_db()
    majority = cc.roster_majority(con.execute(cc.ROSTER_SQL, [2]).fetchall())
    assert majority == {"amber": "x", "sapphire": "y"}
    diffs = cc.compare_rosters(2, {"amber": "y", "sapphire": "x"}, majority, cc.Tally())
    assert len(diffs) == 2
    assert all(d.cause == cc.SIDE_ERROR for d in diffs)


def test_load_ours_reads_the_database_columns() -> None:
    con = _tiny_db()
    line = cc.load_ours(con, 1)
    assert line.teams == {"amber": "Team X", "sapphire": "Team Y"}
    assert line.winning_team == "Team X"
    assert len(line.players) == 12
    assert line.players[0].healing == 50
    assert cc.load_aliases(con)["team x"] == {"team x", "old x"}
    with pytest.raises(LookupError):
        cc.load_ours(con, 99)


# ----------------------------------------------------------------------------- fetching


def test_fetcher_caches_and_never_calls_dlns_db(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_get(url: str) -> tuple[int, str]:
        calls.append(url)
        return 200, "body"

    fetcher = cc.Fetcher(tmp_path, fake_get)
    url = f"{cc.DLNS_BASE}/matches/1"
    assert fetcher.fetch(url, "dlns/1.html", 0.0) == (200, "body")
    assert fetcher.fetch(url, "dlns/1.html", 0.0) == (200, "body")
    assert calls == [url]
    with pytest.raises(ValueError, match="robots"):
        fetcher.fetch(f"{cc.DLNS_BASE}/db/matches/1/players", "dlns/db.json", 0.0)
    assert len(calls) == 1


def test_api_params_set_the_tight_window() -> None:
    params = cc.api_params(5, 1_000_000, [3, 1, 2])
    assert params["min_match_id"] == params["max_match_id"] == "5"
    assert params["match_mode"] == "private_lobby"
    assert params["account_ids"] == "1,2,3"
    assert int(params["min_unix_timestamp"]) < 1_000_000 < int(params["max_unix_timestamp"])


def test_selection_has_ten_distinct_matches() -> None:
    ids = [m.match_id for m in cc.MATCHES]
    assert len(ids) == len(set(ids)) == 10
    assert {152324662, 152343093} <= set(ids)
    assert all(not m.on_dlns_stats for m in cc.MATCHES if m.match_id in {152324662, 152343093})

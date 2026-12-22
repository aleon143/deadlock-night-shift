"""Leaderboards, search index and exports index on the toy database, hand-checked.

The toy has three counted matches: 152324662 (real, 2591 s), 900000001 (1800 s, account
446919781 has no damage, 348149028 abandoned) and 900000002 (eligible_no_sides, 1500 s). Every
player has three games, so the default threshold of 10 leaves the average boards empty.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pytest

from dlns.contracts import Contracts
from dlns.export import export, leaderboards, metrics

from .conftest import GENERATED_AT, Loader

POCKET = 1810436837
SOLOMON_PLAYER = 446919781  # no damage in 900000001


def _board(page: dict[str, Any], metric_id: str) -> dict[str, Any]:
    return next(b for b in page["boards"] if b["metric_id"] == metric_id)


def _record(page: dict[str, Any], record_id: str) -> dict[str, Any]:
    return next(r for r in page["records"] if r["record_id"] == record_id)


def test_average_boards_respect_the_threshold(load: Loader) -> None:
    page = load("pages/leaderboards.json")
    assert page["min_games_default"] == 10
    assert _board(page, "kda")["average"]["entries"] == []
    assert _board(page, "games")["average"] is None  # games has no average
    assert _board(page, "kda")["total"] is None  # KDA has no total


def test_totals_rank_every_player(load: Loader) -> None:
    page = load("pages/leaderboards.json")
    wins = _board(page, "win_rate")["total"]
    # Six players with 2 wins share rank 1 (ties: more games, then lower account id); the
    # next rank is 7.
    assert [(e["rank"], e["value"]) for e in wins["entries"]][5:7] == [(1, 2), (7, 1)]
    assert wins["entries"][0]["player"]["account_id"] == 257532919
    damage = _board(page, "damage_per_min")["total"]
    # 91775 + 20000 + 10000; Solomon's player has no damage in 900000001: n = 2, never 0.
    assert damage["entries"][0]["value"] == 121775
    solomon = next(e for e in damage["entries"] if e["player"]["account_id"] == SOLOMON_PLAYER)
    assert (solomon["value"], solomon["n"], solomon["games"]) == (60707, 2, 3)
    assert damage["unranked"] == 0


def test_average_boards_with_a_lower_threshold(
    tmp_path: Path,
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(leaderboards, "MIN_GAMES_DEFAULT", 3)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)
    page = json.loads((tmp_path / "pages/leaderboards.json").read_text(encoding="utf-8"))
    kda = _board(page, "kda")["average"]["entries"]
    # Pocket: (10+1+2 + 13+2+0) / max(1, 1+1+0) = 28 / 2; Solomon: (4+1+2 + 13+2+0) / 2 = 11.
    assert [(e["rank"], e["player"]["account_id"], e["value"]) for e in kda[:2]] == [
        (1, POCKET, 14.0),
        (2, SOLOMON_PLAYER, 11.0),
    ]
    win = _board(page, "win_rate")["average"]["entries"][0]
    assert (win["value"], win["n"], win["low_sample"]) == (2 / 3, 3, True)
    assert win["interval"] is not None
    dpm = _board(page, "damage_per_min")["average"]["entries"]
    solomon = next(e for e in dpm if e["player"]["account_id"] == SOLOMON_PLAYER)
    # The row without damage leaves both terms: (50707 + 10000) / ((2591 + 1500) / 60).
    assert solomon["value"] == pytest.approx(60707 / (4091 / 60))
    assert solomon["n"] == 2


def test_records(load: Loader) -> None:
    page = load("pages/leaderboards.json")
    kills = _record(page, "kills")
    assert (kills["entries"][0]["value"], kills["entries"][0]["match_id"]) == (11, 152324662)
    assert kills["entries"][0]["player"]["account_id"] == 907919993
    assert kills["entries"][0]["hero"]["name"] == "Shiv"
    assert kills["entries"][0]["event"] == {"event_id": "shift06", "name": "Night Shift #06"}
    assert len(kills["entries"]) == 10
    denies = _record(page, "denies")
    assert [e["rank"] for e in denies["entries"][:3]] == [1, 1, 3]  # two 7s share rank 1
    assert _record(page, "damage")["unrecorded"] == 1  # missing damage is not a 0
    duration = _record(page, "duration")
    assert [(e["value"], e["player"], e["hero"]) for e in duration["entries"]] == [
        (2591, None, None),
        (1800, None, None),
        (1500, None, None),
    ]


def test_directories(load: Loader) -> None:
    page = load("pages/leaderboards.json")
    assert len(page["players"]) == 12
    assert page["players"][0]["current_team"] == {"team_id": "auskr", "name": "AUSKR", "logo": None}
    assert [h["hero_id"] for h in page["heroes"]][:2] == [10, 14]


def test_search_index(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.execute("INSERT INTO team_alias VALUES ('Melee Creeps', 'team-focus', NULL, NULL)")
    toy_db.execute("UPDATE player SET handle = 'Pockets' WHERE account_id = ?", [POCKET])
    if not toy_db.execute("SELECT 1 FROM player WHERE account_id = ?", [POCKET]).fetchall():
        toy_db.execute("INSERT INTO player VALUES (?, 'Pockets')", [POCKET])
    export(toy_db, tmp_path, GENERATED_AT, {POCKET: "steam pocket"}, contracts)
    index = json.loads((tmp_path / "search/index.json").read_text(encoding="utf-8"))
    entries = {(e["kind"], e["id"]): e for e in index["entries"]}
    assert [k for k, _ in entries] == sorted(
        (k for k, _ in entries), key=("player", "team", "hero", "event", "match").index
    )
    pocket = entries[("player", str(POCKET))]
    assert pocket["name"] == "Pockets"
    assert pocket["aliases"] == [str(POCKET), "steam pocket"]
    assert pocket["detail"] == "Team Focus"
    assert entries[("team", "team-focus")]["aliases"] == ["Melee Creeps"]
    assert entries[("hero", "50")]["name"] == "Pocket"
    assert entries[("event", "open1")]["name"] == "Night Shift Open 1"
    match = entries[("match", "152324662")]
    assert match["detail"] == "Night Shift #06 · AUSKR vs Team Focus"
    # The eligible_no_sides match names no teams.
    assert entries[("match", "900000002")]["detail"] == "Night Shift Open 1"


def test_exports_index_lists_every_written_file(out_dir: Path, load: Loader) -> None:
    index = load("index.json")
    listed = [f["path"] for f in index["files"]]
    written = sorted(
        p.relative_to(out_dir).as_posix()
        for p in out_dir.rglob("*.json")
        if p.name != "index.json" or p.parent != out_dir
    )
    assert listed == written
    by_path = {f["path"]: f for f in index["files"]}
    assert by_path["pages/match/152324662.json"]["contract"] == "page-match"
    assert by_path["search/index.json"]["schema_url"] == (
        "https://aleon143.github.io/deadlock-night-shift/contracts/search-index.schema.json"
    )
    assert {f["schema_version"] for f in index["files"]} == {"1.10.0"}


class _StubContext:
    """Just enough of ``PageContext`` for ``_average`` and ``_total`` to name players."""

    class refs:  # noqa: N801
        @staticmethod
        def player(account_id: int) -> dict[str, Any]:
            return {"account_id": account_id, "name": str(account_id)}

    @staticmethod
    def current_team(account_id: int) -> None:
        return None


def _player_row(damage: int | None, *, abandoned: int = 0) -> dict[str, Any]:
    return {
        "games": 1,
        "wins": 1,
        "kills": 1,
        "deaths": 1,
        "assists": 1,
        "net_worth": 30000,
        "damage": damage,
        "healing": None,
        "last_hits": 100,
        "denies": 5,
        "duration_s": 1800,
        "abandoned": abandoned,
    }


def test_low_sample_follows_the_observations_used() -> None:
    """Regression (phase 4 r1 P2): ``low_sample`` is ``n < 10``, not ``games < 10``.

    Ten games, so the player passes the min-games threshold of 10. Damage is recorded in two
    rows, one of them abandoned: damage per minute uses n = 1 (abandons are left out of rate
    per minute), the damage total n = 2 (every recorded row). Both are low-sample; win rate
    over all 10 games is not.
    """
    rows = [_player_row(20000), _player_row(5000, abandoned=1)] + [
        _player_row(None) for _ in range(8)
    ]
    account = 1
    summaries = {account: metrics.summarize_player_rows(rows)}
    ctx: Any = _StubContext()

    dpm = leaderboards._average(summaries, "damage_per_min", ctx, 10, 25)["entries"]
    assert [(e["games"], e["n"], e["low_sample"]) for e in dpm] == [(10, 1, True)]
    assert dpm[0]["value"] == pytest.approx(20000 / 30)

    win = leaderboards._average(summaries, "win_rate", ctx, 10, 25)["entries"]
    assert [(e["games"], e["n"], e["low_sample"]) for e in win] == [(10, 10, False)]

    total = leaderboards._total({account: rows}, "damage", ctx, 25)["entries"]
    assert [(e["games"], e["n"], e["value"], e["low_sample"]) for e in total] == [
        (10, 2, 25000, True)
    ]
    wins = leaderboards._total({account: rows}, "wins", ctx, 25)["entries"]
    assert [(e["n"], e["low_sample"]) for e in wins] == [(10, False)]
    # Missing everywhere: unranked, never ranked as 0.
    assert leaderboards._total({account: rows}, "healing", ctx, 25) == {
        "entries": [],
        "unranked": 1,
    }

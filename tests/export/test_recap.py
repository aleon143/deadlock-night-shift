"""The event recap: who won each region, its MVP, the biggest comeback and best single games."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import M1, M1_PLAYERS, M2

from dlns.contracts import Contracts
from dlns.export import export
from dlns.export.context import PageContext
from dlns.export.facts import load_fact_rows, scope_dimensions
from dlns.export.mvp import MatchMvp, Mvps, PlayerLine
from dlns.export.recap import (
    best_games,
    biggest_comeback,
    deciding_series,
    event_mvp,
    region_recaps,
)
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord, load_series
from dlns.registry.enums import GameStatus, SeriesStatus
from dlns.registry.models import Game, Series

from .conftest import GENERATED_AT
from .test_mvp import SERIES, _complete_toy_series

SLOT = {slot: account for account, slot, *_ in M1_PLAYERS}


def _record(
    name: str,
    stage: str,
    wins: str,
    start: str | None = "2026-12-01T20:00:00Z",
    teams: tuple[str, str] = ("w", "l"),
    first_match: int = 1,
    mvps: Mvps | None = None,
    status: str = "completed",
) -> SeriesRecord:
    """A series whose games were won by ``wins`` ("ab" = one each); team A always plays amber."""
    series = Series(
        series_id=name,
        event_id="e",
        region="EU",
        stage=stage,
        team_a=teams[0],
        team_b=teams[1],
        format="unknown",
        status=status,
        awarded_winner=None,
        vod=None,
    )
    ids = range(first_match, first_match + len(wins))
    games = [
        Game(
            game_key=f"{name}-g{n}",
            event_id="e",
            series_id=name,
            game_number=n,
            match_id=match_id,
            amber_team=teams[0],
            sapphire_team=teams[1],
            status="eligible",
            source="manual",
            source_ref=None,
            vod=None,
            reported_winner=None,
            note=None,
        )
        for n, match_id in enumerate(ids, start=1)
    ]
    side: dict[int, Any] = {
        m: "amber" if won == "a" else "sapphire" for m, won in zip(ids, wins, strict=True)
    }
    starts = {} if start is None else dict.fromkeys(ids, start)
    return SeriesRecord(series, games, side, {}, starts, mvps)


def _decider(*records: SeriesRecord) -> str | None:
    best = deciding_series(records)
    return None if best is None else best.series.series_id


# ── The deciding series ─────────────────────────────────────────────────────


def test_the_last_finals_series_decides() -> None:
    semi = _record("semi", "finals", "aa", "2026-12-01T18:00:00Z")
    final = _record("final", "finals", "bb", "2026-12-01T20:00:00Z")
    later = _record("later", "challenger", "a", "2026-12-01T22:00:00Z")
    assert _decider(final, later, semi) == "final"


def test_an_unplayed_final_is_not_passed_over_for_a_semi_final() -> None:
    semi = _record("semi", "finals", "aa")
    final = _record("final", "finals", "", None, status="scheduled")
    assert _decider(semi, final) == "final"
    assert final.result().winner is None


def test_without_stages_the_last_series_decides_if_it_took_two_wins() -> None:
    first = _record("first", "other", "a", "2026-12-01T20:00:00Z")
    last = _record("last", "other", "bab", "2026-12-01T21:00:00Z")
    assert _decider(last, first) == "last"
    # Only the best of one has been played so far: no final yet.
    qualifier = _record("qualifier", "other", "aa", "2026-11-28T20:00:00Z")
    assert _decider(qualifier, first) is None
    assert _decider(qualifier) is None  # a single series never decides


def test_a_night_with_its_final_missing_has_no_decider() -> None:
    qualifier = _record("qualifier", "qualifier", "aa", "2026-12-01T18:00:00Z")
    challenger = _record("challenger", "challenger", "aa", "2026-12-01T20:00:00Z")
    assert _decider(qualifier, challenger) is None


# ── The MVP ─────────────────────────────────────────────────────────────────


def _mvps(picks: dict[int, tuple[int, str]]) -> Mvps:
    return Mvps(
        {m: MatchMvp(m, account, 1, "amber", team, "game") for m, (account, team) in picks.items()},
        {m: [PlayerLine(account, team, 1, 1, 1)] for m, (account, team) in picks.items()},
    )


def test_event_mvp_counts_every_series_of_the_winner_and_no_other() -> None:
    # Player 2 is MVP of the final once, but player 1 has two MVPs over the night. Player 9 has
    # three, in a series the winner did not play.
    mvps = _mvps({1: (1, "w"), 2: (1, "w"), 3: (2, "w"), 4: (9, "x"), 5: (9, "x"), 6: (9, "x")})
    challenger = _record("c", "challenger", "a", teams=("w", "x"), mvps=mvps)
    final = _record("f", "finals", "aa", first_match=2, mvps=mvps)
    other = _record("o", "qualifier", "aaa", teams=("x", "y"), first_match=4, mvps=mvps)
    best = event_mvp("w", [challenger, final, other])
    assert best is not None
    assert (best.account_id, best.match_mvps, best.games) == (1, 2, 3)


def test_no_event_mvp_when_a_game_of_the_winner_is_unknown() -> None:
    mvps = _mvps({1: (1, "w"), 2: (1, "w"), 3: (1, "w")})
    final = _record("f", "finals", "aa", mvps=mvps)
    challenger = _record("c", "challenger", "a", first_match=3, mvps=mvps)
    unknown = [challenger.games[0].model_copy(update={"status": GameStatus.PENDING_API})]
    assert event_mvp("w", [final, challenger]) is not None
    assert event_mvp("w", [final, replace(challenger, games=unknown)]) is None
    # The same gap in a series the winner did not play changes nothing.
    elsewhere = _record("o", "qualifier", "a", teams=("x", "y"), first_match=3, mvps=mvps)
    assert event_mvp("w", [final, replace(elsewhere, games=unknown)]) is not None


# ── On the toy database ─────────────────────────────────────────────────────


@pytest.fixture
def ctx(toy_db: duckdb.DuckDBPyConnection) -> PageContext:
    refs = Refs(toy_db, {})
    return PageContext.load(
        toy_db, refs, load_fact_rows(toy_db), load_series(toy_db), scope_dimensions(toy_db)
    )


def test_region_without_a_result_is_listed_without_a_winner(ctx: PageContext) -> None:
    assert region_recaps([ctx.series[SERIES]], ctx) == [
        {"region": "APAC", "final": None, "mvp": None}
    ]


def test_awarded_final_shows_no_score(ctx: PageContext) -> None:
    record = ctx.series[SERIES]
    awarded = replace(
        record,
        series=record.series.model_copy(
            update={"status": SeriesStatus.COMPLETED, "awarded_winner": "auskr"}
        ),
    )
    (region,) = region_recaps([awarded], ctx)
    assert region["final"]["winner"]["team_id"] == "auskr"
    assert region["final"]["loser"]["team_id"] == "team-focus"
    assert region["final"]["score"] is None


def test_biggest_comeback_needs_a_low_enough_chance(ctx: PageContext) -> None:
    def row(match_id: int, value: int) -> dict[str, Any]:
        return {
            "match_id": match_id,
            "value": value,
            "came_back": "team-focus",
            "threw": "auskr",
        }

    best = biggest_comeback([row(1, 80), row(3, 93), row(2, 93)], ctx)
    assert best is not None
    assert (best["match_id"], best["chance"], best["team"]["team_id"]) == (2, 7, "team-focus")
    assert biggest_comeback([row(1, 75)], ctx) is not None  # 25 % still counts
    assert biggest_comeback([row(1, 74)], ctx) is None
    assert biggest_comeback([], ctx) is None


def test_best_games_name_the_first_and_count_the_ties(ctx: PageContext) -> None:
    def row(match_id: int, slot: int, kills: int, damage: int | None) -> dict[str, Any]:
        return {
            "match_id": match_id,
            "account_id": SLOT[slot],
            "hero_id": 1,
            "kills": kills,
            "damage": damage,
            "healing": None,
        }

    hero = ctx.facts.player[0]["hero_id"]
    rows = [row(M2, 1, 9, 10), row(M1, 2, 9, None), row(M1, 3, 4, 30)]
    kills, damage = best_games([r | {"hero_id": hero} for r in rows], ctx)  # no healing recorded
    first = min((M2, SLOT[1]), (M1, SLOT[2]))
    assert (kills["record_id"], kills["value"], kills["tied"]) == ("kills", 9, 1)
    assert (kills["match_id"], kills["player"]["account_id"]) == first
    assert (damage["record_id"], damage["value"], damage["tied"]) == ("damage", 30, 0)


def test_exported_recap(
    toy_db: duckdb.DuckDBPyConnection,
    contracts: Contracts,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The toy matches have no win probability. The larger comeback is another event's.
    teams = {"came_back": "team-focus", "threw": "auskr"}
    comebacks = [{"match_id": M1, "value": 91} | teams, {"match_id": 999, "value": 99} | teams]
    monkeypatch.setattr("dlns.export.pipeline.match_comebacks", lambda *_: comebacks)
    _complete_toy_series(toy_db)
    export(toy_db, tmp_path, GENERATED_AT, contracts=contracts)
    event_id = load_series(toy_db)[SERIES].series.event_id
    page = json.loads((tmp_path / "pages/event" / f"{event_id}.json").read_text(encoding="utf-8"))
    (region,) = page["recap"]["regions"]
    assert region["final"]["series_id"] == SERIES
    assert region["final"]["winner"]["team_id"] == "team-focus"
    assert region["final"]["score"] == {"winner": 2, "loser": 0}
    mvp = region["mvp"]
    assert (mvp["player"]["account_id"], mvp["match_mvps"], mvp["games"]) == (SLOT[11], 1, 2)
    played = toy_db.execute(
        "SELECT SUM(kills), SUM(deaths), SUM(assists) FROM player_match "
        "WHERE account_id = ? AND match_id IN (?, ?)",
        [SLOT[11], M1, M2],
    ).fetchone()
    assert (mvp["kills"], mvp["deaths"], mvp["assists"]) == played
    assert [b["record_id"] for b in page["recap"]["best_games"]] == ["kills", "damage", "healing"]
    best = page["recap"]["biggest_comeback"]
    assert (best["match_id"], best["chance"], best["team"]["team_id"]) == (M1, 9, "team-focus")

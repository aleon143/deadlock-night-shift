"""Bans and drafts in the exports, hand-checked on the toy matches (tests/db/conftest.py).

Heroes 901-905 exist only as bans: no toy player picks them. M1 (AUSKR amber, Team Focus
sapphire) has an ordered draft; M3 (``eligible_no_sides``) an unordered one; M2 none, unless a
test drafts it too.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pytest
from db.conftest import M1, M2, M3

from dlns.contracts import Contracts
from dlns.export import export

from .conftest import GENERATED_AT

BAN_ONLY = (901, 902, 903, 904, 905)

Bans = dict[str, list[int]]


def _draft(con: duckdb.DuckDBPyConnection, match_id: int, bans: Bans, *, ordered: bool) -> None:
    """Insert a draft: ``bans`` per side, then each side's picks equal to its match heroes."""
    entries: list[tuple[str, str, int]] = [
        (side, "ban", hero) for side, heroes in bans.items() for hero in heroes
    ]
    for side, hero in con.execute(
        "SELECT side, hero_id FROM player_match WHERE match_id = ? ORDER BY side, hero_id",
        [match_id],
    ).fetchall():
        entries.append((side, "pick", hero))
    con.executemany(
        "INSERT INTO draft VALUES (?, ?, ?, ?, ?)",
        [
            [match_id, n if ordered else None, side, kind, hero]
            for n, (side, kind, hero) in enumerate(entries, start=1)
        ],
    )


def _export(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, contracts: Contracts, drafts: bool = True
) -> Path:
    con.executemany(
        "INSERT INTO hero VALUES (?, ?, ?, NULL)",
        [[h, f"Ban{h}", f"hero_ban{h}"] for h in BAN_ONLY],
    )
    if drafts:
        _draft(con, M1, {"amber": [901, 902], "sapphire": [903, 904]}, ordered=True)
        _draft(con, M3, {"amber": [901], "sapphire": [902]}, ordered=False)
    out = tmp_path / "data"
    export(con, out, GENERATED_AT, contracts=contracts)
    return out


def _load(out: Path, relative: str) -> Any:
    return json.loads((out / relative).read_text(encoding="utf-8"))


@pytest.fixture
def out(tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts) -> Path:
    return _export(toy_db, tmp_path, contracts)


# Facts ------------------------------------------------------------------------------------------


def test_hero_facts_list_ban_rows_and_the_drafted_flag(out: Path) -> None:
    doc = _load(out, "facts/hero_match.json")
    assert {m["match_id"]: m["drafted"] for m in doc["scope_matches"]} == {M1: 1, M2: 0, M3: 1}
    rows = [(r["match_id"], r["hero_id"], r["side"], r["status"]) for r in doc["ban_rows"]]
    assert rows == [
        (M1, 901, "amber", "eligible"),
        (M1, 902, "amber", "eligible"),
        (M1, 903, "sapphire", "eligible"),
        (M1, 904, "sapphire", "eligible"),
        (M3, 901, "amber", "eligible_no_sides"),
        (M3, 902, "sapphire", "eligible_no_sides"),
    ]
    assert all(r["bans"] == 1 and "team_id" not in r for r in doc["ban_rows"])


def test_a_toy_without_drafts_has_no_ban_rows(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    out = _export(toy_db, tmp_path, contracts, drafts=False)
    assert _load(out, "facts/hero_match.json")["ban_rows"] == []
    assert _load(out, "pages/heroes.json")["drafted_matches"] == 0
    assert _load(out, "pages/coverage.json")["totals"]["drafted"] == 0


# Heroes -----------------------------------------------------------------------------------------


def test_banned_only_heroes_are_listed_without_a_win_rate(out: Path) -> None:
    page = _load(out, "pages/heroes.json")
    assert page["drafted_matches"] == 2
    assert page["scope_matches"] == 3
    by_id = {r["hero"]["hero_id"]: r for r in page["rows"]}
    banned = by_id[901]
    assert (banned["picks"], banned["wins"], banned["bans"]) == (0, 0, 2)
    assert banned["win_rate"]["value"] is None
    assert banned["win_rate"]["unavailable_reason"] == "no_games"
    assert banned["ban_rate"]["value"] == 1.0  # 2 bans / 2 drafted matches
    assert (banned["ban_rate"]["numerator"], banned["ban_rate"]["denominator"]) == (2, 2)
    assert banned["ban_rate"]["low_sample"] is False
    assert by_id[903]["bans"] == 1
    # A picked hero never banned: ban rate 0 of 2 is a real zero, not unavailable.
    picked = by_id[50]
    assert picked["bans"] == 0
    assert picked["ban_rate"]["value"] == 0.0
    assert picked["ban_rate"]["denominator"] == 2
    # Banned-only heroes (905 is never banned in a counted match here) come last.
    ids = [r["hero"]["hero_id"] for r in page["rows"]]
    assert ids[-4:] == [901, 902, 903, 904]


def test_every_hero_page_has_a_search_entry(out: Path) -> None:
    pages = {int(p.stem) for p in (out / "pages/hero").glob("*.json")}
    searchable = {
        int(e["id"]) for e in _load(out, "search/index.json")["entries"] if e["kind"] == "hero"
    }
    assert {901, 902, 903, 904} <= pages  # banned, never picked
    assert searchable == pages


def test_hero_page_for_a_banned_only_hero(out: Path) -> None:
    page = _load(out, "pages/hero/901.json")
    record = page["record"]
    assert (record["picks"], record["wins"], record["losses"], record["bans"]) == (0, 0, 0, 2)
    assert record["drafted_matches"] == 2
    assert record["ban_rate"]["value"] == 1.0
    assert record["win_rate"]["unavailable_reason"] == "no_games"
    assert page["by_patch"] == []
    assert page["by_event"] == []
    # The M3 ban has no team: only eligible games name a banning team.
    assert page["banned_by"] == [
        {"team": {"team_id": "auskr", "name": "AUSKR", "logo": None}, "bans": 1}
    ]


def test_hero_page_for_a_picked_hero_has_a_zero_ban_rate(out: Path) -> None:
    page = _load(out, "pages/hero/50.json")
    assert page["record"]["bans"] == 0
    assert page["record"]["ban_rate"]["value"] == 0.0
    assert page["banned_by"] == []


def test_banned_by_orders_by_bans_then_team_id(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    toy_db.executemany(
        "INSERT INTO hero VALUES (?, ?, ?, NULL)",
        [[h, f"Ban{h}", f"hero_ban{h}"] for h in BAN_ONLY],
    )
    _draft(toy_db, M1, {"amber": [901, 902], "sapphire": [903, 904]}, ordered=True)
    # M2: Team Focus is amber, AUSKR sapphire.
    _draft(toy_db, M2, {"amber": [901, 905], "sapphire": [902, 903]}, ordered=True)
    out = tmp_path / "data"
    export(toy_db, out, GENERATED_AT, contracts=contracts)
    banned_by = _load(out, "pages/hero/901.json")["banned_by"]
    assert [(b["team"]["team_id"], b["bans"]) for b in banned_by] == [
        ("auskr", 1),
        ("team-focus", 1),
    ]
    # Hero 902: AUSKR in M1 (amber) and AUSKR in M2 (sapphire): two bans beat Team Focus's none.
    banned_by = _load(out, "pages/hero/902.json")["banned_by"]
    assert [(b["team"]["team_id"], b["bans"]) for b in banned_by] == [("auskr", 2)]
    team = _load(out, "pages/team/team-focus.json")["bans"]
    assert team["drafted_games"] == 2
    # Made: M1 sapphire 903, 904; M2 amber 901, 905. All one ban, so hero id order.
    assert [(b["hero"]["hero_id"], b["bans"]) for b in team["made"]] == [
        (901, 1),
        (903, 1),
        (904, 1),
        (905, 1),
    ]
    # Against: M1 amber 901, 902; M2 sapphire 902, 903. Hero 902 twice comes first.
    assert [(b["hero"]["hero_id"], b["bans"]) for b in team["against"]] == [
        (902, 2),
        (901, 1),
        (903, 1),
    ]


# Match page -------------------------------------------------------------------------------------


def test_match_draft_is_null_without_a_draft(out: Path) -> None:
    assert _load(out, f"pages/match/{M2}.json")["draft"] is None


def test_ordered_draft_lists_entries_in_order(out: Path) -> None:
    draft = _load(out, f"pages/match/{M1}.json")["draft"]
    assert draft["ordered"] is True
    entries = draft["entries"]
    assert [e["order"] for e in entries] == list(range(1, 17))
    assert [(e["side"], e["kind"], e["hero"]["hero_id"]) for e in entries[:4]] == [
        ("amber", "ban", 901),
        ("amber", "ban", 902),
        ("sapphire", "ban", 903),
        ("sapphire", "ban", 904),
    ]
    assert entries[0]["hero"]["name"] == "Ban901"
    assert sum(e["kind"] == "pick" for e in entries) == 12


def test_unordered_draft_has_null_orders_grouped_by_side_and_kind(out: Path) -> None:
    draft = _load(out, f"pages/match/{M3}.json")["draft"]
    assert draft["ordered"] is False
    entries = draft["entries"]
    assert all(e["order"] is None for e in entries)
    assert [(e["side"], e["kind"]) for e in entries] == sorted(
        (e["side"], e["kind"]) for e in entries
    )
    assert [(e["side"], e["hero"]["hero_id"]) for e in entries if e["kind"] == "ban"] == [
        ("amber", 901),
        ("sapphire", 902),
    ]


# Teams ------------------------------------------------------------------------------------------


def test_team_bans_count_eligible_games_only(out: Path) -> None:
    auskr = _load(out, "pages/team/auskr.json")["bans"]
    assert auskr["drafted_games"] == 1  # M3 is drafted but not an eligible game
    assert [(b["hero"]["hero_id"], b["bans"]) for b in auskr["made"]] == [(901, 1), (902, 1)]
    assert [(b["hero"]["hero_id"], b["bans"]) for b in auskr["against"]] == [(903, 1), (904, 1)]
    focus = _load(out, "pages/team/team-focus.json")["bans"]
    assert focus["drafted_games"] == 1
    assert [b["hero"]["hero_id"] for b in focus["made"]] == [903, 904]
    assert [b["hero"]["hero_id"] for b in focus["against"]] == [901, 902]


def test_team_without_a_draft_has_empty_ban_lists(
    tmp_path: Path, toy_db: duckdb.DuckDBPyConnection, contracts: Contracts
) -> None:
    out = _export(toy_db, tmp_path, contracts, drafts=False)
    assert _load(out, "pages/team/auskr.json")["bans"] == {
        "drafted_games": 0,
        "made": [],
        "against": [],
    }


# Coverage ---------------------------------------------------------------------------------------


def test_coverage_counts_drafted_games(out: Path) -> None:
    assert _load(out, "pages/coverage.json")["totals"]["drafted"] == 2

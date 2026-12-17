"""Heroes list and hero pages, hand-checked on the toy matches.

Toy recap (tests/db/conftest.py): the same twelve players play the same heroes in M1, M2 and
M3 (no patch is known). M1 (shift06): sapphire wins in 2591 s. M2 (shift06): sides swapped,
amber wins in 1800 s. M3 (open1, ``eligible_no_sides``): sides swapped as in M2, sapphire wins
in 1500 s. Every hero is picked in all three counted matches, so each pick rate is 3 / 3.
"""

from __future__ import annotations

import pytest
from db.conftest import HEROES, M1, M2, M3

from .conftest import Loader

POCKET_HERO = 50  # account 1810436837, slot 11 (sapphire in M1, amber in M2 and M3)
POCKET = 1810436837
WARDEN = 25  # slot 6, AUSKR: amber in M1, sapphire in M2 and M3


def test_heroes_list(load: Loader) -> None:
    page = load("pages/heroes.json")
    assert page["scope_matches"] == 3
    assert {row["hero"]["hero_id"] for row in page["rows"]} == set(HEROES)
    by_id = {row["hero"]["hero_id"]: row for row in page["rows"]}
    pocket = by_id[POCKET_HERO]
    # Picked in M1, M2, M3; won M1 (sapphire) and M2 (amber), lost M3 (amber).
    assert (pocket["picks"], pocket["wins"]) == (3, 2)
    assert pocket["pick_rate"]["value"] == 1.0
    assert pocket["pick_rate"]["low_sample"] is False  # pick rate has no threshold
    assert pocket["win_rate"]["value"] == pytest.approx(2 / 3)
    assert pocket["low_sample"] is True  # 3 picks < 10
    # KDA = (10 + 13 + 1 + 2 + 2 + 0) / max(1, 1 + 1 + 0) = 28 / 2.
    assert pocket["kda"] == {"value": 14.0, "n": 3}
    assert pocket["souls_per_min"]["value"] == pytest.approx(114405 / (5891 / 60))
    # Warden lost M1 (amber) and M2 (sapphire), won M3 (sapphire).
    warden = by_id[WARDEN]
    assert (warden["picks"], warden["wins"]) == (3, 1)
    # Order: most picks (all 3), then most wins, then hero id.
    keys = [(-r["picks"], -r["wins"], r["hero"]["hero_id"]) for r in page["rows"]]
    assert keys == sorted(keys)


def test_hero_record_and_trends(load: Loader) -> None:
    page = load(f"pages/hero/{POCKET_HERO}.json")
    assert page["hero"]["name"] == "Pocket"
    record = page["record"]
    assert (record["picks"], record["wins"], record["losses"]) == (3, 2, 1)
    assert record["pick_rate"]["value"] == 1.0
    assert record["win_rate"]["interval"]["low"] == pytest.approx(0.207660, abs=1e-6)
    assert page["averages"]["kda"] == {"value": 14.0, "n": 3}
    # Healing/min = (1882 + 1000 + 0) / (5891 / 60).
    assert page["averages"]["healing_per_min"]["value"] == pytest.approx(2882 / (5891 / 60))
    # No toy match has a known patch: one row, the unknown patch.
    [patch] = page["by_patch"]
    assert patch["patch"] == {"value": None, "unavailable_reason": "patch_unknown"}
    assert (patch["picks"], patch["wins"], patch["pick_rate"]["denominator"]) == (3, 2, 3)
    # Events oldest first: open1 (M3, lost), then shift06 (M1 and M2, both won).
    events = [
        (e["event"]["event_id"], e["picks"], e["wins"], e["pick_rate"]["denominator"])
        for e in page["by_event"]
    ]
    assert events == [("open1", 1, 0, 1), ("shift06", 2, 2, 2)]
    assert page["by_event"][1]["kda"] == {"value": 13.0, "n": 2}  # (10+13+1+2) / 2


def test_hero_top_players_and_recent_matches(load: Loader) -> None:
    page = load(f"pages/hero/{POCKET_HERO}.json")
    assert page["top_players_min_games"] == 3
    [top] = page["top_players"]
    assert top["player"]["account_id"] == POCKET
    assert (top["games"], top["wins"]) == (3, 2)
    assert top["win_rate"]["value"] == pytest.approx(2 / 3)
    recent = [(m["match_id"], m["side"], m["won"]) for m in page["recent_matches"]]
    assert recent == [(M2, "amber", True), (M1, "sapphire", True), (M3, "amber", False)]
    assert page["recent_matches"][1]["kills"] == 10


def test_top_players_need_the_minimum_games(load: Loader) -> None:
    # Every toy player has exactly 3 games on their hero: all heroes list exactly one.
    for hero in HEROES:
        page = load(f"pages/hero/{hero}.json")
        assert [p["games"] for p in page["top_players"]] == [3]

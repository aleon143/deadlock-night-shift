"""The Python mirror of ``site/src/lib/metrics.ts``: hand-computed values for each formula.

Each case states its denominator and how missing data leaves it.
"""

from __future__ import annotations

from typing import Any

import pytest

from dlns.export.metrics import (
    PercentileSubject,
    kda,
    per_game,
    per_minute,
    percentile,
    rate,
    summarize_hero_rows,
    summarize_team_rows,
    wilson,
)


def test_wilson_matches_hand_computation() -> None:
    # 2/3: p = 2/3, z^2 = 3.8415; centre 1.30691, margin 0.83334, denominator 2.28046.
    low, high = wilson(2, 3) or (None, None)
    assert low == pytest.approx(0.207660, abs=1e-6)
    assert high == pytest.approx(0.938508, abs=1e-6)
    # The ends are set, not computed: 0/n starts at exactly 0 and n/n ends at exactly 1.
    assert wilson(0, 1) == (0, pytest.approx(0.793451, abs=1e-6))
    assert wilson(1, 1) == (pytest.approx(0.206549, abs=1e-6), 1)
    assert wilson(0, 0) is None


def test_rate_with_empty_denominator_is_unavailable() -> None:
    assert rate(0, 0) == {
        "value": None,
        "numerator": 0,
        "denominator": 0,
        "interval": None,
        "low_sample": True,
        "unavailable_reason": "no_games",
    }
    # No threshold (pick rate): never low sample; no interval for dependent trials.
    pick = rate(3, 4, low_sample_threshold=None, interval=False)
    assert pick == {
        "value": 0.75,
        "numerator": 3,
        "denominator": 4,
        "interval": None,
        "low_sample": False,
    }
    with pytest.raises(ValueError, match="numerator"):
        rate(5, 4)


def _row(**values: Any) -> dict[str, Any]:
    base = {"games": 1, "wins": 0, "kills": 0, "deaths": 0, "assists": 0, "abandoned": 0}
    return base | values


def test_kda_sums_before_dividing_and_floors_deaths() -> None:
    rows = [_row(kills=10, assists=13, deaths=1), _row(kills=1, assists=2, deaths=1)]
    assert kda(rows) == {"value": 13.0, "n": 2}  # (11 + 15) / 2
    assert kda([_row(kills=3, assists=1)]) == {"value": 4.0, "n": 1}  # deathless: / max(1, 0)
    assert kda([]) == {"value": None, "n": 0, "unavailable_reason": "no_games"}


def test_per_minute_drops_abandons_and_missing_values_from_both_terms() -> None:
    rows = [
        _row(damage=6000, duration_s=600),
        _row(damage=None, duration_s=1200),  # not recorded: out of numerator and denominator
        _row(damage=9000, duration_s=900, abandoned=1),  # abandoned: out of both
        _row(damage=3000, duration_s=300),
    ]
    # Denominator: 600 + 300 s = 15 min over the n = 2 rows that count.
    assert per_minute(rows, "damage") == {"value": 600.0, "n": 2}
    assert per_minute([rows[2]], "damage")["unavailable_reason"] == "not_applicable"
    assert per_minute([rows[1]], "damage")["unavailable_reason"] == "not_recorded"


def test_per_game_averages_recorded_rows_only() -> None:
    rows = [_row(soul_lead_720=-1750), _row(soul_lead_720=None), _row(soul_lead_720=750)]
    assert per_game(rows, "soul_lead_720") == {"value": -500.0, "n": 2}
    assert per_game([rows[1]], "soul_lead_720", "no_snapshot") == {
        "value": None,
        "n": 0,
        "unavailable_reason": "no_snapshot",
    }


def _team_row(**values: Any) -> dict[str, Any]:
    base = {
        "side": "amber",
        "games": 1,
        "wins": 0,
        "kills": 0,
        "deaths": 0,
        "assists": 0,
        "net_worth": 0,
        "damage": 0,
        "healing": 0,
        "duration_s": 60,
        "objective_damage": 0,
        "first_guardian": 0,
        "first_guardian_decided": 1,
        "mid_boss_claims": 0,
        "match_mid_boss_claims": 0,
        "soul_lead_720": None,
        "comeback_wins": 0,
        "comeback_decided_wins": 0,
    }
    return base | values


def test_team_rates_use_their_own_denominators() -> None:
    rows = [
        # Won after a comeback; took the first guardian; 2 of 4 mid boss claims.
        _team_row(
            wins=1,
            first_guardian=1,
            mid_boss_claims=2,
            match_mid_boss_claims=4,
            comeback_wins=1,
            comeback_decided_wins=1,
        ),
        # Won, but snapshots missing: not a comeback-decided win. Nobody took a guardian first.
        _team_row(side="sapphire", wins=1, first_guardian_decided=0),
        # Lost; no mid boss in this game.
        _team_row(side="sapphire"),
    ]
    summary = summarize_team_rows(rows)
    fg = summary["first_guardian_rate"]
    assert (fg["numerator"], fg["denominator"]) == (1, 2)  # first_guardian_decided games
    mid = summary["mid_boss_control"]
    assert (mid["value"], mid["denominator"], mid["interval"]) == (0.5, 4, None)
    comeback = summary["comeback_rate"]
    assert (comeback["numerator"], comeback["denominator"]) == (1, 1)  # comeback_decided_wins
    assert summary["soul_lead_720"]["unavailable_reason"] == "no_snapshot"
    split = summary["side_split"]
    assert (split["amber"]["numerator"], split["amber"]["denominator"]) == (1, 1)
    assert (split["sapphire"]["numerator"], split["sapphire"]["denominator"]) == (1, 2)


def test_team_rate_reasons_when_nothing_decides_them() -> None:
    lost = summarize_team_rows([_team_row(first_guardian_decided=0)])
    assert lost["first_guardian_rate"]["unavailable_reason"] == "not_destroyed"
    assert lost["mid_boss_control"]["unavailable_reason"] == "not_applicable"
    assert lost["comeback_rate"]["unavailable_reason"] == "not_applicable"  # no wins
    won = summarize_team_rows([_team_row(wins=1)])
    assert won["comeback_rate"]["unavailable_reason"] == "no_snapshot"
    empty = summarize_team_rows([])
    assert empty["first_guardian_rate"]["unavailable_reason"] == "no_games"


def test_hero_pick_rate_has_no_low_sample_flag() -> None:
    combat = {"kills": 3, "deaths": 2, "assists": 1, "net_worth": 30000, "healing": None}
    rows = [
        {"picks": 1, "wins": 1, "duration_s": 1800, "abandoned": 0, "damage": 18000, **combat},
        {"picks": 1, "wins": 0, "duration_s": 1200, "abandoned": 1, "damage": 6000, **combat},
    ]
    summary = summarize_hero_rows(rows, scope_matches=4)
    assert summary["pick_rate"]["value"] == 0.5
    assert summary["pick_rate"]["low_sample"] is False
    assert summary["win_rate"]["low_sample"] is True  # 2 picks < 10
    assert summary["low_sample"] is True
    assert summary["kda"] == {"value": 2.0, "n": 2}  # (6 + 2) / 4
    # The abandon leaves both terms: 18000 / 30 min.
    assert summary["damage_per_min"] == {"value": 600.0, "n": 1}
    assert summary["healing_per_min"]["unavailable_reason"] == "not_recorded"


def test_percentile_ranks_from_the_bottom_with_ties_sharing_the_lower_rank() -> None:
    pool: list[PercentileSubject] = [
        {"games": 12, "value": 10},
        {"games": 12, "value": 20},
        {"games": 12, "value": 20},
        {"games": 12, "value": 30},
        {"games": 5, "value": 99},
        {"games": 0, "value": None},
        {"games": 12, "value": None},
    ]
    # Pool (10+ games with a value): 10, 20, 20, 30; percentile = 100 x (1 + below) / 4.
    assert [percentile(m, pool) for m in pool] == [25, 50, 50, 100, None, None, None]
    # Threshold as an argument, inclusive: 99 joins the pool of five.
    assert percentile(pool[4], pool, 5) == 100
    assert percentile(pool[3], pool, 5) == 80
    assert percentile(pool[0], pool, 13) is None
    # A pool of one, and the default of ten games.
    assert percentile({"games": 10, "value": 1.5}, [{"games": 10, "value": 1.5}]) == 100
    assert percentile({"games": 9, "value": 1.5}, [{"games": 9, "value": 1.5}]) is None
    with pytest.raises(ValueError, match="population"):
        percentile({"games": 12, "value": 15}, pool)

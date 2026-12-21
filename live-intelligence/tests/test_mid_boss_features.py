"""Opt-in Mid Boss recency features (docs/reports/mid-boss.md). No network."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dlns_live.ml.features import (
    EXTRA_STATE_KEYS,
    MID_BOSS_CLAIM_DELAY_S,
    NormalizedMatch,
    decayed_claims,
    mid_boss_recency_at,
    mid_boss_recency_keys,
    recent_claims,
)
from dlns_live.ml.model import (
    EXTRA_DERIVED,
    MID_BOSS_RECENCY_DERIVED,
    Bundle,
    anti_names,
    derive,
)

V5 = Path(__file__).resolve().parents[1] / "models" / "v5"


def _match(mid_boss: tuple[tuple[int, int], ...], times: tuple[int, ...]) -> NormalizedMatch:
    n = len(times)
    zeros = tuple(0 for _ in range(n))
    return NormalizedMatch(
        match_id=1,
        start_time=0,
        duration_s=times[-1] + 60,
        winner=0,
        snapshot_times=times,
        souls=(zeros, zeros),
        player_souls=(tuple(zeros for _ in range(6)), tuple(zeros for _ in range(6))),
        deaths=((), ()),
        objectives=(),
        mid_boss=mid_boss,
        average_badge=None,
        min_player_badge=None,
        abandons=0,
    )


def test_recent_claims_window_is_half_open_and_never_counts_the_future():
    credits = (100.0, 250.0, 400.0)
    assert recent_claims(credits, 400, 300) == 2.0  # 250 and 400; 100 is exactly 300 s old
    assert recent_claims(credits, 399, 300) == 2.0  # 100, 250; 400 not yet credited
    assert recent_claims(credits, 99, 300) == 0.0


def test_decayed_claims():
    assert decayed_claims((100.0,), 100, 180) == pytest.approx(1.0)
    assert decayed_claims((100.0,), 280, 180) == pytest.approx(math.exp(-1))
    assert decayed_claims((100.0,), 99, 180) == 0.0


def test_recency_at_snapshot_respects_the_claim_delay_and_sides():
    kill = 600
    times = (kill + MID_BOSS_CLAIM_DELAY_S - 1, kill + MID_BOSS_CLAIM_DELAY_S, kill + 200)
    match = _match(((0, kill), (1, 50)), times)
    before = mid_boss_recency_at(match, 0)
    assert before["amber_mid_boss_recent_120s"] == 0.0
    assert before["amber_mid_boss_decay_180s"] == 0.0
    at = mid_boss_recency_at(match, 1)
    assert at["amber_mid_boss_recent_120s"] == 1.0
    assert at["amber_mid_boss_decay_120s"] == pytest.approx(1.0)
    assert at["sapphire_mid_boss_recent_300s"] == 0.0  # claimed at 60 s, long ago
    later = mid_boss_recency_at(match, 2)
    assert later["amber_mid_boss_recent_120s"] == 0.0  # 190 s after the credit
    assert later["amber_mid_boss_recent_300s"] == 1.0
    assert set(at) == set(mid_boss_recency_keys())


def test_recency_extras_are_opt_in():
    assert not set(mid_boss_recency_keys()) & set(EXTRA_STATE_KEYS)
    assert set(MID_BOSS_RECENCY_DERIVED) <= set(EXTRA_DERIVED)
    assert all(monotone for _, monotone in MID_BOSS_RECENCY_DERIVED.values())
    assert anti_names(3) == anti_names(3, ())  # default design unchanged
    assert "mid_boss_recent300_diff" not in anti_names(3)


def test_recency_derived_is_amber_minus_sapphire():
    frame = pd.DataFrame(
        {
            "amber_souls": [1000.0],
            "sapphire_souls": [1000.0],
            "game_time_s": [600.0],
            "amber_mid_boss_recent_300s": [1.0],
            "sapphire_mid_boss_recent_300s": [0.0],
        }
    )
    out = derive(lambda k: frame[k].to_numpy(dtype=float), 1, ("mid_boss_recent300_diff",))
    np.testing.assert_array_equal(out["mid_boss_recent300_diff"], [1.0])


@pytest.mark.skipif(not (V5 / "manifest.json").exists(), reason="v5 model not present")
def test_v5_loads_without_extras_and_ignores_recency_columns():
    bundle = Bundle.load(V5)
    model = bundle.tiers[3]
    assert model.extras == ()
    row = {k: 0.0 for k in model.required_keys()} | {"game_time_s": 1200.0}
    row |= {"amber_souls": 30000.0, "sapphire_souls": 28000.0, "amber_mid_boss": 1.0}
    plain = model.predict_frame(pd.DataFrame([row]))
    with_extra = model.predict_frame(
        pd.DataFrame(
            [row | {"amber_mid_boss_recent_300s": 1.0, "sapphire_mid_boss_recent_300s": 0.0}]
        )
    )
    np.testing.assert_array_equal(plain, with_extra)

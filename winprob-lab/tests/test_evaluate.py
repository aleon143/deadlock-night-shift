from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from winprob_lab import evaluate
from winprob_lab.model import sigmoid


def _frame(n_series: int = 40, seed: int = 0) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_series):
        for g in range(2):
            label = int(rng.random() < 0.5)
            for t in (180, 360):
                rows.append(
                    {
                        "group": f"s{s:03d}",
                        "match_id": s * 10 + g,
                        "start_time": 1000 * s + 100 * g,
                        "duration_s": 50,
                        "game_time_s": t,
                        "label": label,
                    }
                )
    frame = pd.DataFrame(rows)
    z = (2 * frame["label"].to_numpy() - 1) * 0.8 + rng.normal(size=len(frame))
    return frame, z


def test_blocks_are_whole_series_in_time_order() -> None:
    frame, _ = _frame()
    spans = evaluate.series_blocks(frame, 10)
    assert spans["block"].value_counts().tolist() == [4] * 10
    assert spans["block"].is_monotonic_increasing
    assert spans["first"].is_monotonic_increasing


def test_walk_forward_uses_only_the_past() -> None:
    frame, z = _frame()
    scored, slopes = evaluate.walk_forward(frame, {"m": z}, 10)
    assert sorted(scored["block"].unique()) == list(range(2, 11))
    assert len(scored) == len(frame) * 9 // 10
    # Changing the labels of block 5 onwards must not move the slopes of blocks 2 to 5.
    spans = evaluate.series_blocks(frame, 10)
    later = frame["group"].map(spans["block"]).to_numpy() >= 5
    flipped = frame.assign(label=np.where(later, 1 - frame["label"], frame["label"]))
    _, slopes2 = evaluate.walk_forward(flipped, {"m": z}, 10)
    for k in (2, 3, 4, 5):
        assert slopes2["m"][k] == slopes["m"][k]
    assert slopes2["m"][8] != slopes["m"][8]
    # and each probability is the sigmoid of that block's slope times the score
    k4 = scored["block"].to_numpy() == 4
    block = frame["group"].map(spans["block"]).to_numpy()
    assert np.allclose(scored.loc[k4, "p_m"], sigmoid(slopes["m"][4] * z[block == 4]))


def test_overlapping_series_are_not_used_for_calibration() -> None:
    frame, z = _frame()
    # The first series runs on until after block 2 has started: it must not calibrate block 2.
    frame.loc[frame["group"] == "s000", "duration_s"] = 10**6
    spans = evaluate.series_blocks(frame, 10)
    past = frame["group"].map(spans["last_end"]) < spans.loc[spans["block"] == 2, "first"].min()
    assert not past[frame["group"] == "s000"].any()
    evaluate.walk_forward(frame, {"m": z}, 10)


def test_paired_difference_and_interval() -> None:
    frame, z = _frame(200, seed=3)
    good, flat = sigmoid(z), np.full(len(frame), 0.5)
    out = evaluate.paired(frame, good, flat)
    y = frame["label"].to_numpy(dtype=float)
    assert out["mean"] == pytest.approx(evaluate.log_loss(y, good) - evaluate.log_loss(y, flat))
    assert out["lo"] < out["mean"] < out["hi"] < 0
    assert out["groups"] == 200
    same = evaluate.paired(frame, good, good)
    assert (same["mean"], same["lo"], same["hi"]) == (0.0, 0.0, 0.0)


def test_metrics_on_known_values() -> None:
    y = np.array([1.0, 0.0, 1.0, 0.0])
    p = np.array([0.9, 0.1, 0.6, 0.4])
    assert evaluate.auc(y, p) == 1.0
    assert evaluate.log_loss(y, p) == pytest.approx(-(np.log(0.9) + np.log(0.6)) / 2)
    assert evaluate.brier(y, p) == pytest.approx((0.01 + 0.16) / 2)
    assert evaluate.ece(y, np.array([0.95, 0.05, 0.95, 0.05])) == pytest.approx(0.05)
    out = evaluate.leave_one_block_out(
        pd.DataFrame({"label": y, "block": [2, 2, 3, 3], "p_a": p, "p_b": [0.5] * 4}), "a", "b"
    )
    assert out[3] == pytest.approx(-np.log(0.9) + np.log(0.5))

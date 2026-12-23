"""Pro-play adaptation helpers (`ml/pro_adapt.py`), on synthetic rows (label_source = synthetic)."""

import numpy as np
import pandas as pd

from dlns_live.ml.model import TierModel, fit_logistic
from dlns_live.ml.pro_adapt import Refit, TimePlatt, inner_prior, paired_ci


def rows(n, seed):
    rng = np.random.default_rng(seed)
    t = rng.uniform(60, 2400, n)
    a = rng.uniform(5000, 60000, n)
    b = a * rng.uniform(0.8, 1.25, n)
    p = 1 / (1 + np.exp(-8 * np.log(a / b)))
    return pd.DataFrame(
        {
            "game_time_s": t,
            "amber_souls": a,
            "sapphire_souls": b,
            "label": (rng.uniform(size=n) < p).astype(int),
            "match_id": np.arange(n) // 4,
        }
    )


def base_model() -> TierModel:
    m = fit_logistic(rows(800, 0), rows(200, 1), 1)
    m.cal_a = 1.3
    return m


def swapped(frame):
    return frame.assign(amber_souls=frame.sapphire_souls, sapphire_souls=frame.amber_souls)


def test_both_adaptations_keep_side_symmetry():
    m, train, test = base_model(), rows(400, 2), rows(100, 3)
    for method in (TimePlatt(m).fit(train), Refit(m, 0.1).fit(train)):
        assert np.allclose(method.predict(test) + method.predict(swapped(test)), 1.0)


def test_a_strong_pull_keeps_the_shipped_model():
    m, train, test = base_model(), rows(400, 2), rows(100, 3)
    assert np.allclose(Refit(m, 1e6).fit(train).predict(test), m.predict_frame(test), atol=1e-4)


def test_paired_ci_of_identical_losses_is_zero():
    loss = np.random.default_rng(0).uniform(size=40)
    ci = paired_ci(loss, loss, np.arange(40) // 4)
    assert ci["diff"] == 0 and ci["lo"] == 0 and ci["hi"] == 0


def test_the_lambda_prior_is_calibrated_without_the_tuning_rows():
    # Codex week-40 r1 #5: the prior must depend on the fit rows only, and leave the shipped
    # model's calibration untouched.
    m, fit = base_model(), rows(400, 4)
    prior = inner_prior(m, fit)
    assert m.cal_a == 1.3
    assert prior.cal_a != 1.3
    flipped = fit.assign(label=1 - fit["label"])
    assert inner_prior(m, flipped).cal_a < prior.cal_a

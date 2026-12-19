import time

import numpy as np
import pytest

from dlns_live.ml.evaluate import SCENARIOS, bootstrap_ci, ece, metrics, perturb
from dlns_live.ml.features import ALL_FEATURE_KEYS, TIER_KEYS, swap_sides
from dlns_live.ml.inference import Prediction, load_model
from dlns_live.ml.model import Bundle, calibrate, derive, fit_lgbm, fit_logistic, frame_getter
from dlns_live.ml.splits import chrono_split


@pytest.fixture(scope="module")
def split(frame):
    return chrono_split(frame, (0.6, 0.2))


@pytest.fixture(scope="module")
def bundle(split):
    tiers = {
        1: calibrate(fit_logistic(split.train, split.val, 1), split.val, False),
        2: calibrate(fit_lgbm(split.train, split.val, 2, seed=7), split.val, False),
        3: calibrate(fit_logistic(split.train, split.val, 3), split.val, False),
    }
    return Bundle(tiers, 0.5, {"model_version": "test-1"})


@pytest.fixture(scope="module")
def model(bundle, tmp_path_factory):
    directory = tmp_path_factory.mktemp("model")
    bundle.save(directory)
    return load_model(directory)


def feature_rows(frame, n=50):
    return [
        {k: float(v) for k, v in row.items()}
        for row in frame[list(ALL_FEATURE_KEYS)].head(n).to_dict("records")
    ]


def test_contract_interface(model, split):
    pred = model.predict(feature_rows(split.test, 1)[0])
    assert isinstance(pred, Prediction)
    assert pred.tier == 3
    assert pred.missing == ()
    assert pred.model_version == "test-1"
    assert 0.0 < pred.p_amber < 1.0
    assert pred.p_amber + pred.p_sapphire == pytest.approx(1.0, abs=1e-12)


def test_saved_model_matches_in_memory_and_single_row_matches_batch(model, bundle, split):
    rows = feature_rows(split.test, 40)
    for tier in (1, 2, 3):
        batch = bundle.predict_frame(split.test.head(40), tier)
        single = [model.predict(row, max_tier=tier).p_amber for row in rows]
        assert np.allclose(single, batch, atol=1e-9)


def test_predictions_are_deterministic(model, split):
    row = feature_rows(split.test, 1)[0]
    assert len({model.predict(row).p_amber for _ in range(20)}) == 1


def test_training_is_reproducible_with_a_fixed_seed(split):
    a = fit_lgbm(split.train, split.val, 3, seed=7).predict_frame(split.test)
    b = fit_lgbm(split.train, split.val, 3, seed=7).predict_frame(split.test)
    assert np.array_equal(a, b)


def test_tier_fallback_and_missing(model, split):
    full = feature_rows(split.test, 1)[0]
    no_minimap = {k: (None if k in TIER_KEYS[3] else v) for k, v in full.items()}
    pred = model.predict(no_minimap)
    assert pred.tier == 2
    assert set(pred.missing) == set(TIER_KEYS[3])

    no_kills = dict(full, amber_kills=None)
    pred = model.predict(no_kills)
    assert pred.tier == 1
    assert pred.missing == ("amber_kills",)

    only_clock = {"game_time_s": 600.0}
    pred = model.predict(only_clock)
    assert (pred.tier, pred.p_amber) == (0, 0.5)
    assert set(pred.missing) == set(ALL_FEATURE_KEYS) - {"game_time_s"}

    pred = model.predict({})
    assert (pred.tier, pred.p_amber) == (-1, 0.5)
    assert "game_time_s" in pred.missing

    assert model.predict(dict(full, amber_souls=float("nan"))).tier == 0
    assert model.predict(dict(full, sapphire_alive=None), max_tier=1).tier == 1


def test_missing_is_never_treated_as_zero(model, split):
    full = feature_rows(split.test, 1)[0]
    dropped = model.predict(dict(full, amber_kills=None))
    zeroed = model.predict(dict(full, amber_kills=0.0))
    assert dropped.tier == 1 and zeroed.tier == 3
    assert dropped.p_amber == model.predict(full, max_tier=1).p_amber


def test_side_swap_antisymmetry(model, split):
    for row in feature_rows(split.test, 30):
        for tier in (1, 2, 3):
            p = model.predict(row, max_tier=tier).p_amber
            q = model.predict(swap_sides(row), max_tier=tier).p_amber
            assert p + q == pytest.approx(1.0, abs=1e-9)


def test_more_souls_never_lowers_win_probability(model, split):
    for row in feature_rows(split.test, 30):
        for tier in (1, 2, 3):
            base = model.predict(row, max_tier=tier).p_amber
            richer = dict(row, amber_souls=row["amber_souls"] * 1.1)
            assert model.predict(richer, max_tier=tier).p_amber >= base - 1e-12


def test_latency_under_5_ms(model, split):
    rows = feature_rows(split.test, 50)
    for row in rows:
        model.predict(row)
    timings = []
    for row in rows * 4:
        start = time.perf_counter()
        model.predict(row)
        timings.append(time.perf_counter() - start)
    assert float(np.median(timings)) * 1000 < 5.0


def test_derive_scalar_equals_vector(split):
    frame = split.test.head(5)
    vector = derive(frame_getter(frame), 3)
    for i, row in enumerate(feature_rows(frame, 5)):
        scalar = derive(lambda key, row=row: row[key], 3)
        for name, values in vector.items():
            assert float(np.asarray(values)[i]) == pytest.approx(float(scalar[name]))


def test_metrics_and_bootstrap(split, bundle):
    p = bundle.predict_frame(split.test, 3)
    y = split.test["label"].to_numpy()
    m = metrics(y, p)
    assert m["auc"] > 0.7 and m["log_loss"] < 0.69
    assert ece(np.array([1, 0, 1, 0]), np.array([0.5, 0.5, 0.5, 0.5])) == 0.0
    assert ece(np.array([1, 1]), np.array([0.2, 0.2])) == pytest.approx(0.8)
    ci = bootstrap_ci(split.test["match_id"].to_numpy(), y, p, n_boot=100, seed=1)
    assert ci["log_loss"][0] < m["log_loss"] < ci["log_loss"][1]
    assert ci == bootstrap_ci(split.test["match_id"].to_numpy(), y, p, n_boot=100, seed=1)


def test_noise_scenarios_keep_schema_and_change_only_their_fields(split):
    frame = split.test
    for scenario in SCENARIOS:
        noisy = perturb(frame, scenario, seed=3)
        assert list(noisy.columns) == list(frame.columns)
        assert noisy["label"].equals(frame["label"])
        assert noisy["game_time_s"].equals(frame["game_time_s"])
    rounded = perturb(frame, "souls_round_1k")
    assert (rounded["amber_souls"] % 1000 == 0).all()
    noisy = perturb(frame, "souls_pm5", seed=3)
    ratio = noisy["amber_souls"] / frame["amber_souls"]
    assert ratio.between(0.95, 1.05).all() and ratio.std() > 0.01

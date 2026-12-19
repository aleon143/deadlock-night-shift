import json
import shutil
import time

import numpy as np
import pytest

from dlns_live.ml.evaluate import (
    SCENARIOS,
    bootstrap_ci,
    ece,
    evaluate_frame,
    metrics,
    perturb,
)
from dlns_live.ml.features import ALL_FEATURE_KEYS, TIER_KEYS, swap_sides
from dlns_live.ml.inference import BundleError, Prediction, load_model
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


def late_state(minutes: float, amber_souls: float, sapphire_souls: float = 400_000.0) -> dict:
    """A long game with realistic totals (the downloaded data reaches 3,300-3,600 s)."""
    return {
        "game_time_s": minutes * 60.0,
        "amber_souls": amber_souls,
        "sapphire_souls": sapphire_souls,
        "amber_kills": 40.0,
        "sapphire_kills": 40.0,
        "amber_kills_180s": 2.0,
        "sapphire_kills_180s": 2.0,
        "amber_alive": 6.0,
        "sapphire_alive": 6.0,
        "amber_souls_180s": 30_000.0,
        "sapphire_souls_180s": 30_000.0,
        "amber_guardians_lost": 3.0,
        "sapphire_guardians_lost": 3.0,
        "amber_walkers_lost": 2.0,
        "sapphire_walkers_lost": 2.0,
        "amber_base_lost": 1.0,
        "sapphire_base_lost": 1.0,
        "amber_mid_boss": 1.0,
        "sapphire_mid_boss": 1.0,
    }


@pytest.mark.parametrize("minutes", [20, 40, 55, 58, 60, 75])
def test_soul_advantage_never_reverses_in_long_games(model, minutes):
    """Review r1 #2: 360k/400k/440k vs 400k at 60 min gave 74 % / 50 % / 22.5 %."""
    for tier in (1, 2, 3):
        probabilities = [
            model.predict(late_state(minutes, souls), max_tier=tier).p_amber
            for souls in (300_000.0, 360_000.0, 400_000.0, 440_000.0, 500_000.0)
        ]
        assert probabilities == sorted(probabilities), (minutes, tier, probabilities)
        assert probabilities[2] == pytest.approx(0.5)
        assert probabilities[1] <= 0.5 <= probabilities[3]


@pytest.mark.parametrize(
    ("key", "better"),
    [("amber_kills", 45.0), ("amber_alive", 6.0), ("sapphire_walkers_lost", 3.0),
     ("amber_mid_boss", 2.0), ("amber_souls_180s", 40_000.0)],
)  # fmt: skip
def test_every_advantage_is_monotone_at_60_minutes(model, key, better):
    base = late_state(60, 400_000.0) | {"amber_alive": 5.0}
    for tier in (2, 3):
        if tier == 2 and key in TIER_KEYS[3]:
            continue
        low = model.predict(base, max_tier=tier).p_amber
        high = model.predict(base | {key: better}, max_tier=tier).p_amber
        assert high >= low - 1e-12, (key, tier)


def test_fitted_logistic_coefficients_are_non_negative(bundle):
    for tier in (1, 3):
        assert (bundle.tiers[tier].coef >= 0).all()


def edit_manifest(model_dir, tmp_path, change):
    target = tmp_path / "bundle"
    shutil.copytree(model_dir, target)
    manifest = json.loads((target / "manifest.json").read_text())
    change(manifest)
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target


@pytest.fixture(scope="module")
def model_dir(bundle, tmp_path_factory):
    directory = tmp_path_factory.mktemp("valid-bundle")
    bundle.save(directory)
    return directory


def _set(path, value):
    def change(manifest):
        node = manifest
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value

    return change


@pytest.mark.parametrize(
    "change",
    [
        _set(("schema",), "dlns-live/model-manifest/999"),
        _set(("tiers", "1", "scale"), [1.0]),  # would broadcast silently
        _set(("tiers", "1", "coef"), [0.1, 0.2]),
        _set(("tiers", "1", "kind"), "mystery"),
        _set(("tiers", "1", "calibration", "a"), float("nan")),
        _set(("tiers", "1", "calibration", "a"), -1.0),
        _set(("tiers", "3", "scale"), [0.0] * 30),
        _set(("tiers", "3", "coef"), [-1.0] * 30),
        _set(("tiers", "2", "file"), "../../outside.txt"),
        _set(("tiers", "2", "file"), "/etc/hosts"),
        _set(("tiers", "1", "features"), ["amber_souls", "game_time_s", "sapphire_souls"]),
        _set(("tier0", "prior_amber"), 1.5),
        lambda m: m["tiers"].pop("2"),
        lambda m: m.pop("tier0"),
    ],
)
def test_malformed_bundles_are_rejected(model_dir, tmp_path, change):
    """Review r1 #15."""
    with pytest.raises(BundleError):
        load_model(edit_manifest(model_dir, tmp_path, change))


def test_valid_bundle_and_missing_directory(model_dir, tmp_path):
    assert load_model(model_dir).max_tier == 3
    with pytest.raises(BundleError):
        load_model(tmp_path / "nope")


def test_metrics_refuse_mixed_or_missing_label_sources(split, bundle):
    """Review r1 #18 / contract §5."""
    frame = split.test
    p = bundle.predict_frame(frame, 3)
    assert evaluate_frame(frame, p, n_boot=0)["label_source"] == "api"
    mixed = frame.copy()
    mixed.loc[mixed.index[:5], "label_source"] = "weak"
    with pytest.raises(ValueError, match="mix"):
        evaluate_frame(mixed, p, n_boot=0)
    with pytest.raises(ValueError, match="label_source"):
        evaluate_frame(frame.drop(columns="label_source"), p, n_boot=0)


def test_bundle_without_context_head_ignores_team_context(model, split):
    """v5 ships no context head: the pipeline still passes context (``predict`` accepts it),
    and team keys must simply be ignored."""
    context = {
        "amber_team": "team-a",
        "sapphire_team": "team-b",
        "match_start_utc": 1_790_000_000,
        "amber_heroes": [1, 2, 3, 4, 5, 6],
        "sapphire_heroes": [7, 8, 9, 10, 11, 12],
    }
    for row in feature_rows(split.test, 10):
        plain, with_ctx = model.predict(row), model.predict(row, context=context)
        assert with_ctx.p_amber == plain.p_amber and with_ctx.tier == plain.tier
        assert with_ctx.used_context == ()

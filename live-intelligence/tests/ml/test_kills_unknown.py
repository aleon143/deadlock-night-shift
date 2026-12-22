"""Models for an incomplete kill count (docs/reports/kill-gap.md), on the synthetic dataset
(label_source = synthetic: this tests the logic, not accuracy)."""

import json

import numpy as np
import pytest
from conftest import make_payload  # at import time: tests/serve has a conftest too

from dlns_live.ml.features import ALL_FEATURE_KEYS, swap_sides
from dlns_live.ml.inference import BundleError, load_model
from dlns_live.ml.kills_unknown import USE_ORDER, VARIANTS, fit_variant
from dlns_live.ml.model import Bundle, calibrate, fit_logistic
from dlns_live.ml.splits import chrono_split

KILLS = ("amber_kills", "sapphire_kills")
KILLS_180 = ("amber_kills_180s", "sapphire_kills_180s")
STRUCTURES = tuple(
    f"{side}_{kind}_lost"
    for side in ("amber", "sapphire")
    for kind in ("guardians", "walkers", "base")
)


@pytest.fixture(scope="module")
def split(frame):
    return chrono_split(frame, (0.6, 0.2))


@pytest.fixture(scope="module")
def plain(split, tmp_path_factory):
    """A bundle as before this change: tiers only."""
    tiers = {
        t: calibrate(fit_logistic(split.train, split.val, t), split.val, False) for t in (1, 2, 3)
    }
    directory = tmp_path_factory.mktemp("plain")
    Bundle(tiers, 0.5, {"model_version": "plain-1"}).save(directory)
    return directory


@pytest.fixture(scope="module")
def extended(plain, split, tmp_path_factory):
    """The same tiers plus the kills-unknown models."""
    bundle = Bundle.load(plain)
    bundle.kills_unknown = {
        name: fit_variant(split.train, split.val, split.val, VARIANTS[name]) for name in USE_ORDER
    }
    directory = tmp_path_factory.mktemp("extended")
    bundle.save(directory)
    return directory


def rows(split, n=40):
    return [
        {k: float(v) for k, v in row.items()}
        for row in split.test[list(ALL_FEATURE_KEYS)].head(n).to_dict("records")
    ]


def without(row, *keys):
    return {k: (None if k in keys else v) for k, v in row.items()}


def test_complete_kills_are_predicted_exactly_as_without_the_models(plain, extended, split):
    old, new = load_model(plain), load_model(extended)
    for row in rows(split):
        for features in (row, without(row, *STRUCTURES), without(row, "amber_alive")):
            a, b = old.predict(features), new.predict(features)
            assert b.variant is None
            assert (a.p_amber, a.tier, a.missing) == (b.p_amber, b.tier, b.missing)


def test_incomplete_kills_use_the_model_fitted_without_them(extended, split):
    model = load_model(extended)
    for row in rows(split):
        gap = model.predict(without(row, *KILLS))
        assert (gap.variant, gap.tier) == ("structures_k180", 1)
        assert set(KILLS) <= set(gap.missing)
        early = model.predict(without(row, *KILLS, *KILLS_180))
        assert (early.variant, early.tier) == ("structures", 1)
        direct = model.bundle.kills_unknown["structures"].predict_features(row)
        assert early.p_amber == pytest.approx(direct, abs=1e-12)
        assert early.p_amber + early.p_sapphire == pytest.approx(1.0, abs=1e-12)


def test_inputs_the_models_do_not_use_are_not_needed(extended, split):
    """A late start has no souls per 180 s and no Mid Boss count for a while."""
    model = load_model(extended)
    row = rows(split, 1)[0]
    base = model.predict(without(row, *KILLS))
    less = without(row, *KILLS, "amber_souls_180s", "sapphire_souls_180s", "amber_mid_boss")
    assert model.predict(less).p_amber == base.p_amber
    assert model.predict(less).variant == "structures_k180"


def test_without_structures_or_alive_it_stays_tier_1(extended, split):
    model = load_model(extended)
    for row in rows(split, 10):
        tier1 = model.predict(row, max_tier=1)
        for gone in (STRUCTURES[:1], ("sapphire_alive",), ("amber_souls",)):
            pred = model.predict(without(row, *KILLS, *gone))
            assert pred.variant is None
            if gone != ("amber_souls",):
                assert (pred.tier, pred.p_amber) == (1, tier1.p_amber)


def test_a_stated_kill_count_or_a_tier_cap_keeps_the_tier_model(extended, split):
    model = load_model(extended)
    row = rows(split, 1)[0]
    one_side = model.predict(without(row, "amber_kills"))
    assert (one_side.variant, one_side.tier) == (None, 1)
    capped = model.predict(without(row, *KILLS), max_tier=1)
    assert (capped.variant, capped.tier) == (None, 1)
    assert capped.p_amber == model.predict(row, max_tier=1).p_amber


def test_side_swap_and_monotone_advantages(extended, split):
    model = load_model(extended)
    for row in rows(split, 20):
        gap = without(row, *KILLS)
        p = model.predict(gap).p_amber
        assert model.predict(swap_sides(gap)).p_amber == pytest.approx(1 - p, abs=1e-9)
        for key, step in (
            ("amber_souls", 5000.0),
            ("amber_alive", 1.0),
            ("amber_kills_180s", 1.0),
            ("sapphire_guardians_lost", 1.0),
            ("sapphire_base_lost", 1.0),
        ):
            assert model.predict(gap | {key: gap[key] + step}).p_amber >= p - 1e-12


def test_bundle_round_trip_and_old_bundles(plain, extended, split):
    assert "kills_unknown" not in json.loads((plain / "manifest.json").read_text())
    old, new = load_model(plain), load_model(extended)
    assert old.bundle.kills_unknown == {}
    assert tuple(new.bundle.kills_unknown) == USE_ORDER
    row = without(rows(split, 1)[0], *KILLS)
    assert (old.predict(row).variant, old.predict(row).tier) == (None, 1)
    for name, fitted in new.bundle.kills_unknown.items():
        assert "kill_diff" not in fitted.names and "amber_kills" not in fitted.required_keys()
        assert (fitted.coef >= 0).all(), name


def _broken(change):
    def apply(manifest):
        change(manifest["kills_unknown"])

    return apply


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.update(structures=[]),
        lambda s: s.update(surprise=s["structures"]),
        lambda s: s["structures"].update(derived_advantage=["soul_lr", "kill_diff"]),
        lambda s: s["structures"]["coef"].__setitem__(0, -0.1),
        lambda s: s["structures"]["scale"].__setitem__(0, 0.0),
        lambda s: s["structures"]["coef"].pop(),
        lambda s: s["structures"]["calibration"].update(a=float("nan")),
        lambda s: s["structures"]["calibration"].update(b=0.2),
        lambda s: s["structures_k180"].update(
            derived_advantage=s["structures"]["derived_advantage"]
        ),
    ],
)
def test_malformed_sections_are_rejected(extended, tmp_path, change):
    manifest = json.loads((extended / "manifest.json").read_text())
    change(manifest["kills_unknown"])
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(BundleError):
        load_model(tmp_path)


def test_single_row_equals_batch(extended, split):
    model = load_model(extended)
    fitted = model.bundle.kills_unknown["structures_k180"]
    batch = fitted.predict_frame(split.test.head(40))
    single = [fitted.predict_features(row) for row in rows(split)]
    assert np.allclose(batch, single, rtol=0, atol=1e-12)


# -- scripts/kill_gap.py: what a simulated gap or late start hides ---------------------------


def _script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).parents[2] / "scripts" / "kill_gap.py"
    spec = importlib.util.spec_from_file_location("kill_gap", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_simulated_gap_hides_only_its_own_deaths():
    from dlns_live.ml.features import normalize_match, state_at

    kg, match = _script(), normalize_match(make_payload())
    # Sapphire deaths at 350 and 355 (30 s each), an amber death at 360 (10 s).
    rows = kg.scenario_rows(match, 1, "gap", 340, 370, 0)
    assert [r["game_time_s"] for r in rows] == [540.0]  # the snapshot at 360 is inside the gap
    row = rows[0]
    assert all(row[k] == v for k, v in state_at(match, 2).items())  # API features untouched
    assert (row["miss_all_amber"], row["miss_all_sapphire"]) == (2, 1)
    # Only the amber player is alive again when the gap ends: the engine cannot count that one.
    assert (row["miss_hidden_amber"], row["miss_hidden_sapphire"]) == (0, 1)
    assert (row["miss180_all_amber"], row["miss180_all_sapphire"]) == (0, 0)  # window (360, 540]
    assert row["k180_known"] is False and row["since_s"] == 170
    assert row["mb_known"] is False and row["s180_known"] is True
    short = kg.scenario_rows(match, 1, "gap", 340, 360, 0)  # ends at the 360 snapshot
    assert [(r["since_s"], r["k180_known"]) for r in short] == [(0, False), (180, True)]
    assert all(r["mb_known"] for r in short)  # under 30 s: the credit icons bridge it


def test_simulated_late_start_hides_everything_before_it():
    from dlns_live.ml.features import normalize_match

    kg, match = _script(), normalize_match(make_payload())
    rows = kg.scenario_rows(match, 1, "start", 0, 300, 0)
    assert [r["game_time_s"] for r in rows] == [360.0, 540.0]
    assert [r["miss_all_amber"] for r in rows] == [1, 1]  # the sapphire death at 100
    assert [r["miss_hidden_amber"] for r in rows] == [1, 1]  # a new session counts none of them
    assert [r["k180_known"] for r in rows] == [False, True]
    assert [r["s180_known"] for r in rows] == [False, True]
    assert all(r["mb_known"] for r in rows)  # a start by 5:00
    assert not kg.scenario_rows(match, 1, "start", 0, 301, 0)[0]["mb_known"]

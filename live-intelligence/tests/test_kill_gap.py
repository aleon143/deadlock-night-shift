"""After a gap in coverage or a late start the kill count is incomplete (D38, GAP_BREAKS_KILLS_S).
The state keeps saying so, and a bundle with kills-unknown models predicts from souls, players
alive and structures instead of falling to tier 1 (docs/reports/kill-gap.md). An uninterrupted
game is predicted exactly as before. Synthetic frames (label_source = synthetic); the bundle
is written by hand, so these tests also run against older code, where the new behaviour fails.
"""

import json

import pytest
from helpers import REGISTRY, ScriptedReader, game, synthetic_frame

from dlns_live.db.store import Store
from dlns_live.engine.engine import Engine
from dlns_live.engine.structures import StructureFeed
from dlns_live.ml.features import tier_feature_keys
from dlns_live.ml.inference import load_model
from dlns_live.pipeline import Pipeline
from dlns_live.video.source import Frame
from dlns_live.vision.layout import DLNS_2026

SOULS_ALIVE = ["soul_lr", "soul_diff_k", "alive_diff"]
STRUCTURES = ["guardian_adv", "walker_adv", "base_adv"]


def _logistic(names, features, weight):
    entry = {
        "kind": "logistic",
        "features": features,
        "derived_advantage": names,
        "coef": [weight] * (3 * len(names)),
        "scale": [1.0] * (3 * len(names)),
        "calibration": {"method": "platt", "a": 1.0, "b": 0.0},
        "info": {},
    }
    return entry


def write_bundle(directory, kills_unknown=True):
    tier_names = {
        1: ["soul_lr", "soul_diff_k"],
        2: ["soul_lr", "soul_diff_k", "kill_diff", "kill180_diff", "alive_diff", "souls180_diff_k"],
    }
    tier_names[3] = tier_names[2] + STRUCTURES + ["mid_boss_diff"]
    manifest = {
        "schema": "dlns-live/model-manifest/3",
        "tier0": {"features": ["game_time_s"], "prior_amber": 0.5},
        "tiers": {
            str(t): _logistic(names, list(tier_feature_keys(t)), 0.01 * t)
            for t, names in tier_names.items()
        },
        "context": None,
        "model_version": "hand-1",
    }
    if kills_unknown:
        manifest["kills_unknown"] = {
            "structures_k180": _logistic(
                ["soul_lr", "soul_diff_k", "kill180_diff", "alive_diff"] + STRUCTURES, [], 0.05
            ),
            "structures": _logistic(SOULS_ALIVE + STRUCTURES, [], 0.04),
        }
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return directory


class KnownStructures:
    """Stands in for the minimap tracker: every structure seen standing, none lost."""

    lost_before_join: dict = {}

    def __init__(self, fps=None):
        pass

    def update(self, structures, time_s):
        return []

    def counts_known(self):
        return True


def replay(frames, model, minimap=True):
    """Engine ticks as the pipeline makes them; (tick, prediction) where features exist."""
    engine = Engine("test:kill-gap", REGISTRY)
    feed = StructureFeed(KnownStructures, 1.0)
    out = []
    for o in frames:
        if minimap:
            o.structures = []
        tick = engine.process(o)
        feed.apply(engine, o, tick)
        if tick.features is not None:
            out.append((tick, model.predict(tick.features)))
    return out


def variant(pred):
    return getattr(pred, "variant", None)


def complete(tick):
    return {side["kills_complete"] for side in tick.state["sides"].values()}


@pytest.fixture
def model(tmp_path):
    return load_model(write_bundle(tmp_path / "with"))


@pytest.fixture
def old_model(tmp_path):
    return load_model(write_bundle(tmp_path / "without", kills_unknown=False))


def test_uninterrupted_game_is_predicted_exactly_as_before(model, old_model):
    frames = game(100, 0, 150) + game(250, 150, 250, dead={("right", 2)})
    new, old = (
        replay(frames, model),
        replay(game(100, 0, 150) + game(250, 150, 250, dead={("right", 2)}), old_model),
    )
    assert len(new) == len(old) > 380
    for (tick, pred), (old_tick, old_pred) in zip(new, old, strict=True):
        assert complete(tick) == {True}
        assert variant(pred) is None
        assert (pred.p_amber, pred.tier, pred.missing) == (
            old_pred.p_amber,
            old_pred.tier,
            old_pred.missing,
        )
        assert tick.features == old_tick.features and tick.state == old_tick.state
    assert new[-1][0].features["amber_kills"] == 1.0 and new[-1][1].tier >= 2


def test_mid_game_gap_keeps_the_count_incomplete_and_uses_the_structures_model(model, old_model):
    # 20 s without a frame at 5:00: a death could have come and gone unseen.
    frames = game(100, 0, 300, dead=()) + game(420, 320, 250, dead={("right", 2)})
    ticks = replay(frames, model)
    before = [(t, p) for t, p in ticks if t.clock.game_time_s < 300]
    after = [(t, p) for t, p in ticks if t.clock.game_time_s >= 330]
    assert all(complete(t) == {True} and variant(p) is None for t, p in before)
    assert before[-1][1].tier >= 2
    for tick, pred in after:
        # Unknown stays unknown: the state says incomplete, no kill input is offered.
        assert complete(tick) == {False}
        assert tick.features["amber_kills"] is None and tick.features["sapphire_kills"] is None
        assert pred.tier == 1 and "amber_kills" in pred.missing
        recovered = tick.clock.game_time_s - 320 >= 180
        assert variant(pred) == ("structures_k180" if recovered else "structures")
        assert (tick.features["amber_kills_180s"] is not None) == recovered
        # A sapphire player is dead: the prediction reacts to it, tier 1 cannot.
        all_alive = tick.features | {"sapphire_alive": 6.0}
        assert tick.features["sapphire_alive"] == 5.0
        assert pred.p_amber > model.predict(all_alive).p_amber
        assert old_model.predict(tick.features).p_amber == old_model.predict(all_alive).p_amber
    assert old_model.predict(after[-1][0].features).tier == 1


def test_late_start_uses_the_structures_model(model):
    ticks = replay(game(100, 600, 240, dead={("left", 0)}), model)
    settled = [(t, p) for t, p in ticks if t.clock.game_time_s >= 610]
    for tick, pred in settled:
        assert complete(tick) == {False}
        assert tick.state["sides"]["sapphire"]["kills"] == 0  # the unseen death is not invented
        assert tick.features["amber_kills"] is None
        window = tick.features["amber_kills_180s"] is not None
        assert variant(pred) == ("structures_k180" if window else "structures")
        assert pred.tier == 1
        if tick.features["amber_alive"] == 5.0:  # while the amber player is read dead
            assert pred.p_amber < model.predict(tick.features | {"amber_alive": 6.0}).p_amber
    assert settled[0][0].features["amber_alive"] == 5.0
    # The 180 s count is whole again 180 s after the kill count was last broken.
    first = min(t.clock.game_time_s for t, p in settled if variant(p) == "structures_k180")
    assert 780 <= first <= 790


def test_without_structure_state_a_gap_still_means_tier_1(model, old_model):
    frames = game(100, 0, 300) + game(420, 320, 60, dead={("right", 2)})
    ticks = replay(frames, model, minimap=False)
    for tick, pred in [(t, p) for t, p in ticks if t.clock.game_time_s >= 330]:
        assert complete(tick) == {False}
        assert variant(pred) is None and pred.tier == 1
        assert pred.p_amber == old_model.predict(tick.features).p_amber


class _Stub:
    model_version = "stub"

    def __init__(self, **extra):
        self.extra = extra

    def predict(self, features):
        fields = dict(p_amber=0.4, p_sapphire=0.6, tier=1, model_version="stub", missing=())
        return type("P", (), fields | self.extra)()


@pytest.mark.parametrize("extra", [{}, {"variant": None}, {"variant": "structures"}])
def test_published_prediction_names_the_variant_only_when_one_was_used(extra):
    pipeline = Pipeline(
        "src", Store(":memory:"), DLNS_2026, ScriptedReader(), model=_Stub(**extra), fps=1.0
    )
    snapshot = None
    for i in range(8):
        pipeline.reader = ScriptedReader()
        pipeline.reader.clock = f"0:{i:02d}"
        snapshot = pipeline.process_frame(Frame(i, 100.0 + i, synthetic_frame()))
    wp = snapshot["win_probability"]
    assert wp["tier"] == 1
    if extra.get("variant"):
        assert wp["variant"] == "structures"
    else:
        assert "variant" not in wp

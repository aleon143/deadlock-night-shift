"""Context features (§6.1), §6.2 state features, the context head and v3 bundles."""

import json
import math
import time

import numpy as np
import pytest
from conftest import make_payload

from dlns_live.acquire.herostats import project
from dlns_live.ml.context import (
    WEEK_S,
    ContextModel,
    GameResult,
    HeroPrior,
    RankedHeroPrior,
    TeamRatings,
)
from dlns_live.ml.evaluate import paired_bootstrap
from dlns_live.ml.features import (
    ALL_FEATURE_KEYS,
    EXTRA_STATE_KEYS,
    MID_BOSS_CLAIM_DELAY_S,
    REJUV_DURATION_S,
    snapshot_rows,
    swap_sides,
)
from dlns_live.ml.inference import BundleError, load_model
from dlns_live.ml.model import (
    EXTRA_DERIVED,
    Bundle,
    ContextHead,
    calibrate,
    fit_context_head,
    fit_logistic,
)
from dlns_live.ml.splits import chrono_split

T0 = 1_800_000_000
DAY = 86400


def game(start, a, s, amber_won, ah=(1, 2, 3, 4, 5, 6), sh=(7, 8, 9, 10, 11, 12)):
    return GameResult(start, a, s, tuple(ah), tuple(sh), amber_won)


GAMES = [
    game(T0, "red", "blue", True),
    game(T0 + DAY, "red", "green", True),
    game(T0 + 2 * DAY, "blue", "green", False),
    game(T0 + 3 * DAY, "red", "blue", True),
]


# -- §6.2 state features ---------------------------------------------------------------------


def test_extra_state_features_on_the_fixture_payload():
    rows = {r["game_time_s"]: r for r in snapshot_rows(make_payload())}
    first = rows[180.0]
    worth = [1001, 1002, 1003, 1004, 1005, 1006]  # amber slots 1-6 at the first snapshot
    assert first["amber_souls_top_share"] == pytest.approx(1006 / sum(worth))
    assert first["amber_souls_spread"] == pytest.approx(float(np.std(worth)))
    # t=360: amber slot 2 died at 360 for 10 s; sapphire slot 7 has overlapping deaths
    # (350 + 30, 355 + 30) and counts once, with the later end (385 - 360 = 25 s).
    assert rows[360.0]["amber_dead_s"] == 10.0
    assert rows[360.0]["sapphire_dead_s"] == 25.0
    assert rows[540.0]["amber_dead_s"] == rows[540.0]["sapphire_dead_s"] == 0.0
    # Amber claimed the Rejuvenator killed at 400: active from 410 for REJUV_DURATION_S.
    assert 400 + MID_BOSS_CLAIM_DELAY_S <= 540 < 400 + MID_BOSS_CLAIM_DELAY_S + REJUV_DURATION_S
    assert rows[540.0]["amber_rejuv_active"] == 1.0
    assert rows[540.0]["sapphire_rejuv_active"] == 0.0
    assert rows[360.0]["amber_rejuv_active"] == 0.0
    for row in rows.values():
        assert set(EXTRA_STATE_KEYS) <= set(row)


def test_extra_state_features_identical_in_both_payload_shapes():
    a, b = snapshot_rows(make_payload("per_match")), snapshot_rows(make_payload("bulk"))
    for row_a, row_b in zip(a, b, strict=True):
        assert {k: row_a[k] for k in EXTRA_STATE_KEYS} == {k: row_b[k] for k in EXTRA_STATE_KEYS}


def test_rejuv_window_ends_after_the_buff_duration():
    payload = make_payload()
    payload["match_info"]["mid_boss"] = [
        {"team_killed": 1, "team_claimed": 1, "destroyed_time_s": 540 - 10 - REJUV_DURATION_S}
    ]
    rows = {r["game_time_s"]: r for r in snapshot_rows(payload)}
    assert rows[540.0]["sapphire_rejuv_active"] == 0.0  # exactly at the end: no longer active
    assert rows[360.0]["sapphire_rejuv_active"] == 1.0


# -- ratings and priors are computed strictly from earlier games -------------------------------


def test_elo_uses_only_games_strictly_before_t():
    ratings = TeamRatings(GAMES, k=32.0)
    assert ratings.rating("red", T0) == (0.0, 0)  # its first game starts at T0: not counted
    after_one, n = ratings.rating("red", T0 + 1)
    assert n == 1 and after_one == pytest.approx(16.0)
    # Adding a later game changes nothing before it.
    more = TeamRatings([*GAMES, game(T0 + 10 * DAY, "blue", "red", True)], k=32.0)
    assert more.rating("red", T0 + 4 * DAY) == ratings.rating("red", T0 + 4 * DAY)


def test_elo_unknown_team_is_prior_mean_and_decay_shrinks_towards_it():
    ratings = TeamRatings(GAMES, k=32.0, half_life_days=1.0)
    assert ratings.rating("nobody", T0 + 9 * DAY) == (0.0, 0)
    assert ratings.rating(None, T0 + 9 * DAY) == (0.0, 0)
    near, _ = ratings.rating("red", T0 + 3 * DAY + 1)
    far, _ = ratings.rating("red", T0 + 5 * DAY + 1)
    assert far == pytest.approx(near / 4, rel=1e-3)


def test_hero_prior_is_time_safe_and_antisymmetric():
    prior = HeroPrior(GAMES, shrink=5.0)
    assert prior.score((1, 2, 3, 4, 5, 6), (7, 8, 9, 10, 11, 12), T0) == 0.0
    later = prior.score((1, 2, 3, 4, 5, 6), (7, 8, 9, 10, 11, 12), T0 + 10 * DAY)
    assert later > 0  # the amber lineup won 3 of 4
    assert prior.score((7, 8, 9, 10, 11, 12), (1, 2, 3, 4, 5, 6), T0 + 10 * DAY) == -later


def test_ranked_prior_uses_finished_weeks_only():
    week = T0 - T0 % WEEK_S
    rows = {"all": [(week, 1, 3000, 4000), (week, 2, 1000, 4000)]}
    for w in ("short", "long"):
        rows[w] = [(week, 1, 1000, 2000), (week, 2, 1000, 2000)]
    prior = RankedHeroPrior(rows, min_matches=10)
    heroes_a, heroes_b = (1,) * 6, (2,) * 6
    assert prior.score(heroes_a, heroes_b, week + WEEK_S - 1) is None  # week not over yet
    assert prior.score(heroes_a, heroes_b, week + WEEK_S) > 0
    assert prior.score(heroes_a, heroes_b, week + 4 * WEEK_S) is None  # stale data


def test_herostats_projection_keeps_only_aggregates():
    rows = project(
        [{"hero_id": 3, "bucket": 10, "wins": 5, "matches": 9, "account_id": 1, "total_kills": 2}]
    )
    assert rows == [{"hero_id": 3, "bucket": 10, "wins": 5, "matches": 9}]


# -- context model -> features ------------------------------------------------------------------


def context_model():
    return ContextModel(ratings=TeamRatings(GAMES, k=32.0), known_teams={"red", "blue", "green"})


def test_context_features_flag_what_was_used_and_swap_sign():
    cm = context_model()
    t = T0 + 5 * DAY
    feats, used = cm.features({"amber_team": "red", "sapphire_team": "blue", "match_start_utc": t})
    assert feats["elo_diff"] > 0
    assert used == ["amber_team", "sapphire_team", "match_start_utc"]
    swapped, _ = cm.features({"amber_team": "blue", "sapphire_team": "red", "match_start_utc": t})
    assert swapped["elo_diff"] == -feats["elo_diff"]
    # Unknown team: prior mean, and only the known key is reported as used.
    feats, used = cm.features({"amber_team": "red", "sapphire_team": "??", "match_start_utc": t})
    assert used == ["amber_team", "match_start_utc"]
    assert cm.features({"amber_team": "??", "match_start_utc": t}) == ({}, [])
    assert cm.features({"amber_team": "red"}) == ({}, [])  # no start time: nothing
    assert cm.features(None) == ({}, [])


def test_context_model_json_round_trip():
    cm = context_model()
    back = ContextModel.from_json(json.loads(json.dumps(cm.to_json())))
    ctx = {"amber_team": "red", "sapphire_team": "green", "match_start_utc": T0 + 9 * DAY}
    assert back.features(ctx) == cm.features(ctx)


# -- the head inside a bundle -------------------------------------------------------------------


@pytest.fixture(scope="module")
def v3_bundle(frame):
    split = chrono_split(frame, (0.6, 0.2))
    tiers = {
        t: calibrate(fit_logistic(split.train, split.val, t), split.val, False) for t in (1, 2)
    }
    for model in tiers.values():
        model.head = ContextHead(("elo_diff",), model.cal_a * 1.1, np.array([0.8, 0.3]))
    return Bundle(tiers, 0.5, {"model_version": "test-v3"}, context_model()), split


@pytest.fixture(scope="module")
def v3_model(v3_bundle, tmp_path_factory):
    directory = tmp_path_factory.mktemp("v3")
    v3_bundle[0].save(directory)
    return load_model(directory)


def rows(frame, n=40):
    return [
        {k: float(v) for k, v in r.items()}
        for r in frame[[k for k in ALL_FEATURE_KEYS if "mid_boss" not in k]]
        .head(n)
        .to_dict("records")
    ]


CTX = {"amber_team": "red", "sapphire_team": "blue", "match_start_utc": T0 + 5 * DAY}


def test_without_context_the_prediction_is_exactly_the_platt_one(v3_model, v3_bundle):
    for row in rows(v3_bundle[1].test):
        p = v3_model.predict(row)
        assert p.used_context == ()
        for empty in ({}, {"amber_team": "unknown-team", "match_start_utc": T0}):
            assert v3_model.predict(row, empty).p_amber == p.p_amber
        tier = v3_model.bundle.tiers[p.tier]
        assert p.p_amber == pytest.approx(
            1 / (1 + math.exp(-tier.cal_a * float(tier.score(_derived(tier, row))[0])))
        )


def _derived(model, row):
    from dlns_live.ml.model import derive

    return derive(lambda k: float(row[k]), model.tier, model.extras)


def test_context_head_is_used_and_reported(v3_model, v3_bundle):
    row = rows(v3_bundle[1].test, 1)[0]
    with_ctx = v3_model.predict(row, CTX)
    assert with_ctx.used_context == ("amber_team", "sapphire_team", "match_start_utc")
    assert with_ctx.p_amber != v3_model.predict(row).p_amber


def test_context_swap_symmetry(v3_model, v3_bundle):
    swapped_ctx = {
        "amber_team": "blue",
        "sapphire_team": "red",
        "match_start_utc": CTX["match_start_utc"],
    }
    for row in rows(v3_bundle[1].test):
        p = v3_model.predict(row, CTX).p_amber
        q = v3_model.predict(swap_sides(row), swapped_ctx).p_amber
        assert p + q == pytest.approx(1.0, abs=1e-12)


def test_stronger_team_never_lowers_p_and_souls_stay_monotone(v3_model, v3_bundle):
    t = CTX["match_start_utc"]
    for row in rows(v3_bundle[1].test):
        weaker = v3_model.predict(
            row, {"amber_team": "green", "sapphire_team": "red", "match_start_utc": t}
        )
        stronger = v3_model.predict(row, CTX)  # red (3-0) is rated above green and blue
        assert stronger.p_amber >= weaker.p_amber - 1e-12
        richer = dict(row, amber_souls=row["amber_souls"] * 1.2)
        assert v3_model.predict(richer, CTX).p_amber >= stronger.p_amber - 1e-12


def test_batch_and_single_predictions_agree_with_context(v3_model, v3_bundle):
    frame = v3_bundle[1].test.head(30).copy()
    feats, _ = v3_model.bundle.context.features(CTX)
    frame["elo_diff"] = feats["elo_diff"]
    batch = v3_model.bundle.predict_frame(frame, 2)
    singles = [v3_model.predict(r, CTX, max_tier=2).p_amber for r in rows(frame, 30)]
    np.testing.assert_allclose(batch, singles, atol=1e-12)
    frame["elo_diff"] = np.nan  # no context for these rows: Platt
    np.testing.assert_allclose(
        v3_model.bundle.predict_frame(frame, 2),
        [v3_model.predict(r, max_tier=2).p_amber for r in rows(frame, 30)],
        atol=1e-12,
    )


def test_cold_context_call_is_fast(v3_model, v3_bundle):
    row = rows(v3_bundle[1].test, 1)[0]
    timings = []
    for i in range(50):
        ctx = dict(CTX, match_start_utc=T0 + i * DAY // 2)  # new start time: replays the history
        start = time.perf_counter()
        v3_model.predict(row, ctx)
        timings.append((time.perf_counter() - start) * 1000)
    assert max(timings) < 5.0


def test_loader_rejects_negative_head_coefficients(v3_bundle, tmp_path):
    v3_bundle[0].save(tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    manifest["tiers"]["1"]["head"]["coef"] = [-0.1, 0.2]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(BundleError):
        load_model(tmp_path)


def test_schema_2_bundles_still_load(v3_bundle, tmp_path):
    bundle = Bundle(v3_bundle[0].tiers, 0.5, {"model_version": "old"})
    bundle.save(tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    manifest["schema"] = "dlns-live/model-manifest/2"
    for entry in manifest["tiers"].values():
        entry.pop("extras"), entry.pop("head")
    manifest.pop("context")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    model = load_model(tmp_path)
    assert model.bundle.context is None
    assert model.predict(rows(v3_bundle[1].test, 1)[0], CTX).used_context == ()


# -- fitting ---------------------------------------------------------------------------------


def test_fit_context_head_recovers_a_positive_effect():
    rng = np.random.default_rng(0)
    n = 4000
    z, elo, tmin = rng.normal(0, 1, n), rng.normal(0, 0.5, n), rng.uniform(3, 40, n)
    y = (rng.random(n) < 1 / (1 + np.exp(-(1.2 * z + 1.5 * elo)))).astype(float)
    head = fit_context_head(z, tmin, {"elo_diff": elo}, y, ("elo_diff",), c=10.0)
    assert head.a == pytest.approx(1.2, abs=0.15)
    assert (head.coef > 0.5).all()
    flipped = fit_context_head(z, tmin, {"elo_diff": -elo}, y, ("elo_diff",), c=10.0)
    assert (flipped.coef == 0).all()  # a negative effect is clipped, never fitted


def test_monotone_extras_get_non_negative_coefficients(frame):
    split = chrono_split(frame, (0.6, 0.2))
    rng = np.random.default_rng(1)
    train, val = split.train.copy(), split.val.copy()
    for part in (train, val):
        for key in EXTRA_STATE_KEYS:
            part[key] = rng.uniform(0, 1, len(part))
        # Make dead time point the "wrong" way: the fit must still not go negative.
        part["amber_dead_s"] = part["label"] * 30.0
    model = fit_logistic(train, val, 2, ("dead_adv", "rejuv_diff", "top_share_diff"))
    width = 3 * 6  # tier 1 + tier 2 advantage features
    monotone = [EXTRA_DERIVED[n][1] for n in model.extras]
    for i, mono in enumerate(monotone):
        block = model.coef[width + 3 * i : width + 3 * i + 3]
        if mono:
            assert (block >= 0).all()


def test_paired_bootstrap_of_identical_models_is_zero():
    ids = np.repeat(np.arange(30), 4)
    y = np.tile([0, 1], 60)
    p = np.linspace(0.1, 0.9, 120)
    out = paired_bootstrap(ids, y, p, p, n_boot=50)
    assert out["log_loss"] == {"diff": 0.0, "lo": 0.0, "hi": 0.0}

"""Result availability and CV leakage regressions (extras review round 2, findings 1-3).

* A league result is available only once its game has ended (start + duration), never at
  kickoff: overlapping games cannot see each other, and a cutoff at a match's own kickoff (or
  a few seconds after it) never admits that match's result.
* Context-head cross-validation fits each fold on inputs built from the eligible past only.
"""

import json

import numpy as np
import pandas as pd
import pytest
from conftest import synthetic_frame

from dlns_live.ml.context import (
    ContextModel,
    GameResult,
    HeroPrior,
    TeamRatings,
    games_from_context_frame,
    with_end_times,
)
from dlns_live.ml.context_fit import (
    CV_FOLDS,
    ELO_HALF_LIFE,
    ELO_K,
    cv_folds,
    cv_head_c,
    cv_head_c_detail,
    fit_head,
    fold_fit_columns,
    fold_inputs,
    match_context,
    tune_elo_games,
)
from dlns_live.ml.model import calibrate, fit_logistic
from dlns_live.ml.splits import chrono_split

AMBER = (1, 2, 3, 4, 5, 6)
SAPPHIRE = (7, 8, 9, 10, 11, 12)


# -- finding 2: overlapping games -------------------------------------------------------------

# The real overlapping pair from the DLNS dataset (start epoch, duration in seconds).
FIRST = GameResult(1780086615, "red", "blue", AMBER, SAPPHIRE, True, end=1780086615 + 1978)
SECOND_START, SECOND_DURATION = 1780086619, 1450


def test_overlapping_game_does_not_see_the_unfinished_result():
    ratings = TeamRatings([FIRST], k=64.0)
    heroes = HeroPrior([FIRST], shrink=5.0)
    # The second game starts 4 s after the first, which runs another ~33 minutes.
    assert ratings.rating("red", SECOND_START) == (0.0, 0)
    assert heroes.score(AMBER, SAPPHIRE, SECOND_START) == 0.0
    assert HeroPrior([], 5.0).score(AMBER, SAPPHIRE, SECOND_START) == 0.0
    # Only strictly after the first game's end does its result count.
    assert ratings.rating("red", FIRST.available_at) == (0.0, 0)
    after, n = ratings.rating("red", FIRST.available_at + 1)
    assert n == 1 and after > 0
    assert heroes.score(AMBER, SAPPHIRE, FIRST.available_at + 1) > 0


def test_overlapping_games_through_the_context_table():
    ctx = pd.DataFrame(
        {
            "match_id": [85617616, 85617626],
            "start_time": [1780086615, SECOND_START],
            "duration_s": [1978, SECOND_DURATION],
            "label": [1, 0],
            "amber_team": ["red", "red"],
            "sapphire_team": ["blue", "green"],
            "amber_heroes": [json.dumps(AMBER), json.dumps(AMBER)],
            "sapphire_heroes": [json.dumps(SAPPHIRE), json.dumps(SAPPHIRE)],
        }
    )
    games = games_from_context_frame(with_end_times(ctx))
    model = ContextModel(TeamRatings(games, 64.0), HeroPrior(games, 5.0), None, None)
    per_match = match_context(model, with_end_times(ctx)).set_index("match_id")
    assert per_match.loc[85617626, "elo_diff"] == 0.0
    assert per_match.loc[85617626, "draft_league"] == 0.0


def test_context_table_without_duration_is_refused():
    ctx = pd.DataFrame({"match_id": [1], "start_time": [10], "label": [1]})
    with pytest.raises(ValueError):
        with_end_times(ctx)
    with pytest.raises(ValueError):
        games_from_context_frame(ctx)
    snapshots = pd.DataFrame({"match_id": [1, 1], "duration_s": [0, 0]})
    with pytest.raises(ValueError):  # a zero duration is no availability time
        with_end_times(ctx, snapshots)
    snapshots["duration_s"] = 600
    assert with_end_times(ctx, snapshots)["end_time"].tolist() == [610]


# -- finding 1 (ML side): cutoff at the archived kickoff -----------------------------------------

# Match 112691800 (archived start 1791422303) with a real-shaped league history: earlier games
# of both teams, then the match itself (Sapphire won), then a later one.
START = 1791422303


def _game(days: int, amber: str, sapphire: str, amber_won: bool, duration: int) -> GameResult:
    start = START + days * 86400
    return GameResult(start, amber, sapphire, AMBER, SAPPHIRE, amber_won, start + duration)


HISTORY = [
    _game(-9, "new-legacy", "x", True, 2100),
    _game(-7, "cloud9", "x", False, 1900),
    _game(-2, "new-legacy", "cloud9", True, 2400),
    _game(0, "new-legacy", "cloud9", False, 1704),  # 112691800 itself
    _game(1, "cloud9", "x", True, 1700),
]


def _bundle_context() -> ContextModel:
    model = ContextModel(
        TeamRatings(HISTORY, 64.0, 90.0), HeroPrior(HISTORY, 5.0), None, {"new-legacy", "cloud9"}
    )
    return ContextModel.from_json(json.loads(json.dumps(model.to_json())))  # as shipped


def test_cutoff_at_kickoff_equals_cutoff_six_seconds_later():
    model = _bundle_context()

    def features(t):
        ctx = {"amber_team": "new-legacy", "sapphire_team": "cloud9", "match_start_utc": t}
        ctx |= {"amber_heroes": list(AMBER), "sapphire_heroes": list(SAPPHIRE)}
        return model.features(ctx)[0]

    at_kickoff, six_later = features(START), features(START + 6)
    # Same results replayed; only the 90-day decay over 6 s differs (relative 1e-6).
    assert six_later == pytest.approx(at_kickoff, rel=1e-5)
    assert at_kickoff["elo_diff"] > 0  # new-legacy beat cloud9 two days earlier
    # Once the match has ended its own result (a cloud9 win) is admitted.
    after_end = features(START + 1704 + 1)
    assert after_end["elo_diff"] < at_kickoff["elo_diff"]
    assert model.ratings is not None
    assert model.ratings.rating("cloud9", START + 6)[1] == 2  # not 3


def test_bundle_history_carries_end_times_and_legacy_rows_load():
    rows = _bundle_context().to_json()["games"]
    assert all(len(r) == 7 for r in rows)
    assert GameResult.from_json(rows[3]).end == START + 1704
    legacy = GameResult.from_json(rows[3][:6])  # schema-3 bundles (v3) have no end
    assert legacy.end is None and legacy.available_at == START


# -- finding 3: forward-chaining CV with past-only fitting inputs --------------------------------

TEAMS = ("a", "b", "c", "d", "e", "f")


def _context_table(frame: pd.DataFrame) -> pd.DataFrame:
    first = frame.groupby("match_id").first().reset_index()
    rng = np.random.default_rng(3)
    pairs = [rng.choice(len(TEAMS), 2, replace=False) for _ in range(len(first))]
    return with_end_times(
        pd.DataFrame(
            {
                "match_id": first["match_id"],
                "start_time": first["start_time"],
                "duration_s": first["duration_s"],
                "label": first["label"],
                "amber_team": [TEAMS[i] for i, _ in pairs],
                "sapphire_team": [TEAMS[j] for _, j in pairs],
                "amber_heroes": None,
                "sapphire_heroes": None,
            }
        )
    )


def _cmodel(ctx: pd.DataFrame) -> ContextModel:
    return ContextModel(TeamRatings(games_from_context_frame(ctx), 64.0), None, None, set(TEAMS))


@pytest.fixture(scope="module")
def cv_data():
    frame = synthetic_frame(n_matches=120, seed=5)
    ctx = _context_table(frame)
    train = frame.merge(match_context(_cmodel(ctx), ctx), on="match_id", how="left")
    return train, ctx


def test_flipping_a_held_outcome_leaves_that_folds_fitting_inputs_unchanged(cv_data):
    train, ctx = cv_data
    folds = cv_folds(train)
    names = ("elo_diff",)
    for held in range(1, CV_FOLDS):
        held_ids = train.loc[folds == held, "match_id"].unique()
        flipped = ctx.copy()
        flipped.loc[flipped["match_id"] == held_ids[0], "label"] ^= 1
        before = fold_fit_columns(_cmodel(ctx), ctx, train, names, folds, held)
        after = fold_fit_columns(_cmodel(flipped), flipped, train, names, folds, held)
        np.testing.assert_array_equal(before["elo_diff"], after["elo_diff"])
        # The flip is visible to later games' full-history features (the test is sensitive):
        full_before = match_context(_cmodel(ctx), ctx)["elo_diff"].to_numpy()
        full_after = match_context(_cmodel(flipped), flipped)["elo_diff"].to_numpy()
        if held < CV_FOLDS - 1:
            assert not np.array_equal(full_before, full_after)


def test_cv_fits_only_on_earlier_folds_and_needs_the_context_model(cv_data, frame):
    train, ctx = cv_data
    split = chrono_split(frame, (0.6, 0.2))
    model = calibrate(fit_logistic(split.train, split.val, 1), split.val, False)
    with pytest.raises(ValueError):
        cv_head_c(model, train, ("elo_diff",), False)
    c, scores = cv_head_c(model, train, ("elo_diff",), False, _cmodel(ctx), ctx)
    assert set(scores) and all(np.isfinite(v) for v in scores.values())
    assert scores[str(c)] == min(scores.values())
    # Without context features no context model is needed (side prior only).
    cv_head_c(model, train, (), True)


# -- round-2 verdict #3: Elo K / half-life tuned per CV fold -------------------------------------


def _flip(ctx: pd.DataFrame, ids) -> pd.DataFrame:
    out = ctx.copy()
    out.loc[out["match_id"].isin(list(ids)), "label"] ^= 1
    return out


def test_held_outcomes_cannot_move_a_folds_elo_parameters_or_fitting_inputs(cv_data):
    train, ctx = cv_data
    folds = cv_folds(train)
    names = ("elo_diff",)
    games = games_from_context_frame(ctx)
    for held in range(1, CV_FOLDS):
        # Flip every outcome of the held fold and of all later folds.
        flipped = _flip(ctx, train.loc[folds >= held, "match_id"].unique())
        before = fold_inputs(_cmodel(ctx), ctx, train, names, folds, held)
        after = fold_inputs(_cmodel(flipped), flipped, train, names, folds, held)
        assert before.elo is not None and before.elo == after.elo
        assert before.cutoff == after.cutoff
        np.testing.assert_array_equal(before.fit["elo_diff"], after.fit["elo_diff"])
        # The fold's choice uses only results that ended before its first kickoff ...
        past = [g for g in games if g.available_at < before.cutoff]
        assert before.elo["n_results"] == len(past)
        assert before.elo["k"] == tune_elo_games(past)[0]["k"]
        # ... while tuning on the whole period does see the flipped outcomes (sensitive test).
        whole = [r["train_log_loss"] for r in tune_elo_games(games)[1]]
        whole_flipped = [
            r["train_log_loss"] for r in tune_elo_games(games_from_context_frame(flipped))[1]
        ]
        assert whole != whole_flipped


def test_cv_records_the_per_fold_elo_choice(cv_data, frame):
    train, ctx = cv_data
    split = chrono_split(frame, (0.6, 0.2))
    model = calibrate(fit_logistic(split.train, split.val, 1), split.val, False)
    c, scores, detail = cv_head_c_detail(model, train, ("elo_diff",), False, _cmodel(ctx), ctx)
    assert scores[str(c)] == min(scores.values())
    assert [d["fold"] for d in detail] == list(range(1, CV_FOLDS))
    for d in detail:
        assert d["elo"]["k"] in ELO_K and d["elo"]["half_life_days"] in ELO_HALF_LIFE
    head = fit_head(model, train, ("elo_diff",), False, _cmodel(ctx), ctx)
    assert head.info["cv_folds"] == json.loads(json.dumps(detail))


def test_real_flip_of_85256685_leaves_fold_4_parameters_unchanged():
    """Codex extras r3, verdict #3: flipping match 85256685 (fold 4) moved the half-life tuned
    on the whole training period from 90 to 180 days. Per-fold tuning must not move."""
    from dlns_live.acquire.paths import data_root

    if not (data_root() / "datasets" / "dlns_context_f3.parquet").exists():
        pytest.skip("needs the local DLNS _f3 datasets")
    from dlns_live.ml.context_fit import build_context_model, tune_elo
    from dlns_live.ml.train import load_data

    data = load_data(None, "_f3")
    ctx, cut_val = data.context, data.dlns_split.cut_val
    assert ctx is not None
    flipped = _flip(ctx, [85256685])
    cmodel, _ = build_context_model(ctx, cut_val)
    cmodel_flipped, _ = build_context_model(flipped, cut_val)
    train = data.dlns_split.train.merge(match_context(cmodel, ctx), on="match_id", how="left")
    folds = cv_folds(train)
    assert set(folds[train["match_id"] == 85256685]) == {4}
    # The leak as reported: whole-period tuning moves.
    assert tune_elo(ctx, cut_val)[0]["half_life_days"] == 90.0
    assert tune_elo(flipped, cut_val)[0]["half_life_days"] == 180.0
    before = fold_inputs(cmodel, ctx, train, ("elo_diff",), folds, 4)
    after = fold_inputs(cmodel_flipped, flipped, train, ("elo_diff",), folds, 4)
    assert before.elo == after.elo
    np.testing.assert_array_equal(before.fit["elo_diff"], after.fit["elo_diff"])

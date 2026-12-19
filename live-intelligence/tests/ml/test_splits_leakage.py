import numpy as np
import pandas as pd
import pytest
from conftest import synthetic_frame

from dlns_live.ml.evaluate import auc
from dlns_live.ml.model import fit_logistic
from dlns_live.ml.splits import Split, assert_no_leakage, chrono_split


def test_split_is_by_group_and_strictly_chronological(frame):
    split = chrono_split(frame, (0.6, 0.2))
    assert_no_leakage(split)
    parts = split.parts()
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        assert not set(parts[a]["match_id"]) & set(parts[b]["match_id"])
        assert not set(parts[a]["group"]) & set(parts[b]["group"])
    assert split.train["start_time"].max() < split.val["start_time"].min()
    assert split.val["start_time"].max() < split.test["start_time"].min()
    assert split.val["start_time"].min() >= split.cut_val
    assert split.test["start_time"].min() >= split.cut_test
    kept = sum(p["match_id"].nunique() for p in parts.values())
    assert kept == frame["match_id"].nunique()  # nothing straddles in this fixture


def test_series_straddling_a_cut_is_purged_not_split():
    frame = synthetic_frame(100)
    # Stretch one series across the whole timeline: it can belong to no part.
    long_series = frame["group"] == "series-3"
    late = long_series & (frame["match_id"] == frame.loc[long_series, "match_id"].max())
    frame.loc[late, "start_time"] = frame["start_time"].max() + 10
    split = chrono_split(frame, (0.6, 0.2))
    assert_no_leakage(split)
    assert split.purged_groups == 1
    assert all("series-3" not in set(p["group"]) for p in split.parts().values())


def test_assert_no_leakage_detects_shared_match_and_time_overlap(frame):
    split = chrono_split(frame, (0.6, 0.2))
    leaky = Split(
        pd.concat([split.train, split.test.head(3)]), split.val, split.test,
        split.cut_val, split.cut_test, 0,
    )  # fmt: skip
    with pytest.raises(AssertionError):
        assert_no_leakage(leaky)
    swapped = Split(split.val, split.train, split.test, split.cut_val, split.cut_test, 0)
    with pytest.raises(AssertionError, match="chronological"):
        assert_no_leakage(swapped)


def test_shuffled_labels_give_chance_level_auc(frame):
    """If the pipeline leaked the label, a model trained on shuffled labels would still score."""
    split = chrono_split(frame, (0.6, 0.2))
    rng = np.random.default_rng(0)
    train = split.train.copy()
    per_match = train.groupby("match_id")["label"].first()
    shuffled = pd.Series(rng.permutation(per_match.to_numpy()), index=per_match.index)
    train["label"] = train["match_id"].map(shuffled)
    model = fit_logistic(train, split.val, tier=3)
    score = auc(split.test["label"].to_numpy(), model.predict_frame(split.test))
    assert 0.35 < score < 0.65
    honest = fit_logistic(split.train, split.val, tier=3)
    assert auc(split.test["label"].to_numpy(), honest.predict_frame(split.test)) > 0.7

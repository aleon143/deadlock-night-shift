"""Scene training keeps per-row provenance (review extras-r2 #16): engine-derived replay
labels are `weak`, span labels `manual`, and the fit is reported per source only."""

from __future__ import annotations

import numpy as np

from dlns_live.tools import eval_scene as es


def test_engine_replays_inside_manual_spans_are_weak_rows():
    t = np.array([1.0, 2.0, 3.0, 50.0])
    spans = [(0.0, 10.0, "in_game")]
    weak = ["in_game", "replay", None, "replay"]
    labels, sources = es.training_labels(t, spans, weak)
    assert labels == ["in_game", "replay", "in_game", None]
    assert sources == ["manual", "weak", "manual", None]


def test_training_report_never_mixes_label_sources():
    truth = np.array(["in_game", "in_game", "replay", "replay"])
    sources = np.array(["manual", "manual", "weak", "weak"])
    pred = ["in_game", "replay", "replay", "replay"]
    rep = es.train_report(pred, truth, sources)
    assert set(rep) == {"manual", "weak"}
    assert rep["manual"]["train_accuracy"] == 0.5
    assert rep["weak"]["train_accuracy"] == 1.0
    assert rep["weak"]["frames"] == {"replay": 2}
    assert "train_accuracy" not in rep  # no combined number

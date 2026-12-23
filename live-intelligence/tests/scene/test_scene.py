"""Scene classifier: features and model plumbing on synthetic frames (`label_source =
synthetic`). Accuracy on real footage is in docs/readers/scene.md."""

from __future__ import annotations

import csv
from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.vision import scene as S

LABEL_DIR = Path(__file__).parent / "labels"


def _frame(colour) -> np.ndarray:
    return np.full((1080, 1920, 3), colour, np.uint8)


def test_feature_vector_is_fixed_length_and_finite():
    a = S.features(_frame((10, 20, 30)))
    b = S.features(np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), dtype=np.uint8))
    assert a.shape == b.shape and a.ndim == 1
    assert np.isfinite(a).all() and np.isfinite(b).all()


def test_hud_bars_show_up_in_features():
    frame = _frame((40, 40, 40))
    amber = cv2.cvtColor(np.uint8([[[20, 220, 200]]]), cv2.COLOR_HSV2BGR)[0, 0]
    sapph = cv2.cvtColor(np.uint8([[[110, 150, 200]]]), cv2.COLOR_HSV2BGR)[0, 0]
    (x0, y0, x1, y1), (u0, v0, u1, v1) = S.SOUL_BARS
    frame[y0:y1, x0:x1] = amber
    frame[v0:v1, u0:u1] = sapph
    f = S.features(frame)
    n_grid = S.GRID[0] * S.GRID[1] * 6
    # per bar: h, s, v, is_amber, is_sapphire
    assert f[n_grid + 3] == 1.0 and f[n_grid + 4] == 0.0
    assert f[n_grid + 9] == 1.0 and f[n_grid + 8] == 0.0


def test_model_round_trip_and_classify(tmp_path):
    rng = np.random.default_rng(1)
    dim = S.features(_frame(0)).shape[0]
    coef = rng.normal(size=(len(S.LABELS), dim)).astype(np.float32)
    m = S.SceneModel(np.zeros(dim), np.ones(dim), coef, np.zeros(len(S.LABELS)))
    path = tmp_path / "m.json"
    m.save(path)
    m2 = S.SceneModel.load(path)
    x = S.features(_frame((200, 10, 10)))
    assert np.allclose(m.proba(x), m2.proba(x), atol=1e-6)
    label, conf = S.classify_scene(_frame((200, 10, 10)), m2)
    assert label in S.LABELS and 0 < conf <= 1
    p = m2.proba(np.stack([x, x]))
    assert p.shape == (2, len(S.LABELS)) and np.allclose(p.sum(1), 1)


def test_shipped_model_loads_with_all_labels():
    if not S.MODEL_PATH.exists():
        pytest.skip("no trained scene model in this checkout")
    m = S.SceneModel.load()
    assert m.labels == S.LABELS
    assert m.coef.shape == (len(S.LABELS), S.features(_frame(0)).shape[0])


def test_manual_label_files_use_known_labels():
    for path in LABEL_DIR.glob("*.csv"):
        with open(path, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                # "skip" marks spans left out of training (the rerun of game 2).
                assert row["label"] in (*S.LABELS, "skip"), (path.name, row)

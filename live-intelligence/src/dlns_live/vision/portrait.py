"""Is a player dead? A dead player's portrait turns grey, shows a red respawn countdown and
its souls box fades. Six colour statistics per portrait feed a small logistic model whose
coefficients are fitted on portraits labelled from API death intervals (`tools.train_dead`).
"""

from __future__ import annotations

import json
from importlib import resources

import cv2
import numpy as np

from dlns_live.vision.layout import LayoutProfile

FEATURES = ("red_center", "red_ring", "grey_frac", "sat_mean", "box_v", "box_s")


def portrait_features(image: np.ndarray, layout: LayoutProfile, screen: str, slot: int):
    """Colour statistics of one portrait and its souls box (BGR frame at 1920x1080)."""
    cx = layout.player_x[screen][slot]
    y0, y1 = layout.portrait_y
    hsv = cv2.cvtColor(image[y0 : layout.player_souls_y[1], cx - 34 : cx + 34], cv2.COLOR_BGR2HSV)
    hsv = hsv.astype(np.int16)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((h <= 8) | (h >= 172)) & (s >= 140) & (v >= 140)
    top = y1 - y0  # rows of the portrait itself
    center = np.zeros_like(red)
    center[19 : top - 15, 12:56] = True
    portrait = np.zeros_like(red)
    portrait[4:top, :] = True
    ring = portrait & ~center
    body = center & ~red
    box = slice(layout.player_souls_y[0] - y0 + 4, layout.player_souls_y[1] - y0 - 4)
    return np.array(
        [
            red[center].mean(),
            red[ring].mean(),
            (s[body] < 45).mean() if body.any() else 0.0,
            s[body].mean() / 255.0 if body.any() else 0.0,
            v[box, 12:56].mean() / 255.0,
            s[box, 12:56].mean() / 255.0,
        ],
        dtype=np.float64,
    )


class DeadClassifier:
    """Logistic model over `portrait_features`. `predict` returns P(dead)."""

    def __init__(self, mean, scale, coef, intercept: float, meta: dict | None = None) -> None:
        self.mean = np.asarray(mean, dtype=np.float64)
        self.scale = np.asarray(scale, dtype=np.float64)
        self.coef = np.asarray(coef, dtype=np.float64)
        self.intercept = float(intercept)
        self.meta = meta or {}

    def predict(self, feats: np.ndarray) -> float:
        z = float(((feats - self.mean) / self.scale) @ self.coef + self.intercept)
        return 1.0 / (1.0 + np.exp(-z))

    def to_json(self) -> str:
        return json.dumps(
            {
                "features": FEATURES,
                "mean": self.mean.tolist(),
                "scale": self.scale.tolist(),
                "coef": self.coef.tolist(),
                "intercept": self.intercept,
                "meta": self.meta,
            },
            indent=1,
        )

    @classmethod
    def from_json(cls, text: str) -> DeadClassifier:
        d = json.loads(text)
        if tuple(d["features"]) != FEATURES:
            raise ValueError("dead-classifier file was fitted on different features")
        return cls(d["mean"], d["scale"], d["coef"], d["intercept"], d.get("meta"))

    @classmethod
    def load_default(cls) -> DeadClassifier:
        text = resources.files("dlns_live.vision").joinpath("dead_model.json").read_text()
        return cls.from_json(text)

"""Is a player dead? A dead player's portrait turns grey, shows a red respawn countdown and
its souls box fades. A low-health player ("CRITICAL") also turns red but keeps its colours,
so the two are told apart by colour statistics of the portrait, fed to a small boosted-tree
model fitted on portraits labelled from API death intervals (`tools.train_dead`).
"""

from __future__ import annotations

from importlib import resources

import cv2
import numpy as np

from dlns_live.vision.layout import LayoutProfile

FEATURES = (
    "red_center", "red_ring", "red_low", "grey_center", "grey_ring", "sat_center",
    "val_center", "white_low", "box_v", "box_s",
    "hue0", "hue1", "hue2", "hue3", "hue4", "hue5",
)  # fmt: skip
MODEL_FILE = "dead_model.txt"


def portrait_features(image: np.ndarray, layout: LayoutProfile, screen: str, slot: int):
    """Colour statistics of one portrait and its souls box (BGR frame at 1920x1080)."""
    cx = layout.player_x[screen][slot]
    y0, y1 = layout.portrait_y
    patch = image[y0 : layout.player_souls_y[1], cx - 34 : cx + 34]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int16)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((h <= 8) | (h >= 172)) & (s >= 140) & (v >= 140)
    top = y1 - y0  # rows of the portrait itself
    center = np.zeros_like(red)
    center[19 : top - 15, 12:56] = True
    portrait = np.zeros_like(red)
    portrait[4:top, :] = True
    ring = portrait & ~center
    low = np.zeros_like(red)
    low[top - 28 : top - 6, 6:62] = True  # where the CRITICAL caption sits
    body = center & ~red
    ring_body = ring & ~red
    box = slice(layout.player_souls_y[0] - y0 + 4, layout.player_souls_y[1] - y0 - 4)
    coloured = center & (s >= 80) & (v >= 60)
    hue_hist = np.histogram(h[coloured], bins=6, range=(0, 180))[0] / max(int(center.sum()), 1)
    feats = [
        red[center].mean(),
        red[ring].mean(),
        red[low].mean(),
        (s[body] < 45).mean() if body.any() else 0.0,
        (s[ring_body] < 45).mean() if ring_body.any() else 0.0,
        s[body].mean() / 255.0 if body.any() else 0.0,
        v[center].mean() / 255.0,
        ((s[low] < 40) & (v[low] > 200)).mean(),
        v[box, 12:56].mean() / 255.0,
        s[box, 12:56].mean() / 255.0,
        *hue_hist,
    ]
    return np.array(feats, dtype=np.float64)


class DeadClassifier:
    """Boosted trees over `portrait_features`. `predict` returns P(dead)."""

    def __init__(self, booster) -> None:
        self.booster = booster
        if booster.num_feature() != len(FEATURES):
            raise ValueError("dead-classifier file was fitted on different features")

    def predict(self, feats: np.ndarray) -> float:
        return float(self.booster.predict(feats.reshape(1, -1))[0])

    def predict_many(self, feats: np.ndarray) -> np.ndarray:
        return self.booster.predict(feats)

    @classmethod
    def from_string(cls, text: str) -> DeadClassifier:
        import lightgbm as lgb

        return cls(lgb.Booster(model_str=text))

    @classmethod
    def load_default(cls) -> DeadClassifier:
        text = resources.files("dlns_live.vision").joinpath(MODEL_FILE).read_text()
        return cls.from_string(text)

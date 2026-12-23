"""What kind of screen the broadcast shows: in_game | replay | desk | draft | post_game | other.

Cheap, per frame, no state. Features are colour and texture statistics on a coarse grid of
the frame, the soul-bar colours of the live HUD, the pick/ban panel evidence from
`vision.draft`, and the "HIGHLIGHTS" banner the production lays over replays. A multinomial
logistic regression (weights in `scene_model.json`, trained by `tools/eval_scene.py` on the
development recording only) turns them into a label.

What a single frame cannot show: an instant replay or a rerun without the banner looks
exactly like live play. Those stay the engine's clock rules' job; see docs/readers/scene.md.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from dlns_live.vision.draft import panel_present

LABELS = ("in_game", "replay", "desk", "draft", "post_game", "other")
MODEL_PATH = Path(__file__).with_name("scene_model.json")
# Grey crop of the replay banner's crescent and frame (dev recording kSoLtekXbKk, 2850 s).
# The same box carries "HIGHLIGHTS", "REPLAY" and "PLAYER OF THE MATCH HIGHLIGHTS".
BANNER_TEMPLATE_PATH = Path(__file__).with_name("scene_banner.npy")
BANNER_SEARCH = (1372, 270, 1478, 372)
BANNER_MIN = 0.6  # dev: replay frames median 0.998, live play at most 0.27 (139 frames)

GRID = (8, 6)  # columns x rows of the coarse colour grid
SOUL_BARS = ((856, 110, 876, 136), (1046, 110, 1066, 136))  # dlns_2026 soul bar patches
BANNER_TEXT = (1480, 290, 1900, 352)  # "HIGHLIGHTS" lettering on a dark box
BANNER_MOON = (1395, 290, 1455, 350)  # gold crescent left of it
DESK_LOGO = (780, 20, 1140, 150)  # gold NIGHT SHIFT logo above the caster cameras


def _box(image: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]


def _gold_fraction(patch: np.ndarray) -> float:
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    return float(
        ((hsv[:, 0] >= 12) & (hsv[:, 0] <= 32) & (hsv[:, 1] >= 80) & (hsv[:, 2] >= 110)).mean()
    )


@lru_cache(maxsize=1)
def _banner_template() -> np.ndarray:
    return np.load(BANNER_TEMPLATE_PATH)


def banner_score(image: np.ndarray) -> float:
    """Normalised correlation of the replay banner's crescent and frame (about 1 when the
    production's HIGHLIGHTS / REPLAY banner is up)."""
    g = cv2.cvtColor(_box(image, BANNER_SEARCH), cv2.COLOR_BGR2GRAY)
    r = cv2.matchTemplate(g, _banner_template(), cv2.TM_CCOEFF_NORMED)
    return float(np.nan_to_num(r, nan=0.0).max())


def features(image: np.ndarray) -> np.ndarray:
    """Feature vector of one 1920x1080 BGR frame."""
    small = cv2.resize(image, (160, 90), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).astype(np.float32)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    edges = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    cols, rows = GRID
    cw, rh = 160 // cols, 90 // rows
    grid = []
    for r in range(rows):
        for c in range(cols):
            sl = (slice(r * rh, (r + 1) * rh), slice(c * cw, (c + 1) * cw))
            b = small[sl].reshape(-1, 3).astype(np.float32) / 255.0
            grid += list(b.mean(0))  # B, G, R
            grid.append(float(hsv[sl][..., 1].mean()) / 255.0)  # saturation
            grid.append(float(gray[sl].std()) / 64.0)  # texture
            grid.append(float(edges[sl].mean()) / 128.0)
    extra = []
    for box in SOUL_BARS:
        h, s, v = np.median(cv2.cvtColor(_box(image, box), cv2.COLOR_BGR2HSV).reshape(-1, 3), 0)
        extra += [float(h) / 180.0, float(s) / 255.0, float(v) / 255.0]
        amber = 12 <= h <= 27 and s >= 170 and v >= 140
        sapph = 100 <= h <= 122 and s >= 95 and v >= 130
        extra += [float(amber), float(sapph)]
    extra.append(panel_present(image))
    text = cv2.cvtColor(_box(image, BANNER_TEXT), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    extra.append(float((text[:, 2] < 50).mean()))
    extra.append(float(((text[:, 2] > 200) & (text[:, 1] < 50)).mean()))
    extra.append(_gold_fraction(_box(image, BANNER_MOON)))
    extra.append(_gold_fraction(_box(image, DESK_LOGO)))
    extra.append(float(gray.mean()) / 255.0)
    extra.append(float(gray.std()) / 64.0)
    extra.append(banner_score(image))  # last: `classify_scene` reads it back
    return np.array(grid + extra, dtype=np.float32)


class SceneModel:
    """Multinomial logistic regression on standardised features."""

    def __init__(self, mean, scale, coef, intercept, labels=LABELS) -> None:
        self.mean = np.asarray(mean, dtype=np.float32)
        self.scale = np.asarray(scale, dtype=np.float32)
        self.coef = np.asarray(coef, dtype=np.float32)
        self.intercept = np.asarray(intercept, dtype=np.float32)
        self.labels = tuple(labels)

    def proba(self, x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(x)
        z = ((x - self.mean) / self.scale) @ self.coef.T + self.intercept
        z -= z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)

    def to_json(self) -> dict:
        return {
            "labels": list(self.labels),
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
            "coef": self.coef.tolist(),
            "intercept": self.intercept.tolist(),
        }

    @classmethod
    def from_json(cls, d: dict) -> SceneModel:
        return cls(d["mean"], d["scale"], d["coef"], d["intercept"], d["labels"])

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_json()), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> SceneModel:
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


@lru_cache(maxsize=2)
def default_model(path: str | None = None) -> SceneModel:
    return SceneModel.load(Path(path) if path else MODEL_PATH)


def decide(p: np.ndarray, banner: float, labels=LABELS) -> tuple[str, float]:
    """Label from the model's probabilities, with one rule on top: in-game footage is a
    replay exactly when the replay banner is up. A replay without the banner (an instant
    replay the production does not mark, a rerun) cannot be told from live play on one
    frame; it is left to the engine's clock rules."""
    i = int(np.argmax(p))
    label, conf = labels[i], float(p[i])
    ig, rp = labels.index("in_game"), labels.index("replay")
    if label in ("in_game", "replay"):
        both = float(p[ig] + p[rp])
        label = "replay" if banner >= BANNER_MIN else "in_game"
        conf = both
    return label, conf


def classify_scene(image: np.ndarray, model: SceneModel | None = None) -> tuple[str, float]:
    """(label, confidence) for one 1920x1080 BGR frame."""
    model = model or default_model()
    x = features(image)
    return decide(model.proba(x)[0], float(x[-1]), model.labels)

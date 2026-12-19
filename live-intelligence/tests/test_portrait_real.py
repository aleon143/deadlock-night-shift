"""The death classifier on three real top-bar strips (Night Shift #59 NA finals).

Expected values were read off the images by eye (label_source = manual). These are regression
fixtures, not an accuracy measurement: see docs/reports/cv-eval.md for that.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.tools.labels import strip_layout
from dlns_live.vision.layout import DLNS_2026
from dlns_live.vision.portrait import DeadClassifier, portrait_features

FIXTURES = Path(__file__).parent / "fixtures"
LAYOUT = strip_layout(DLNS_2026)


def dead_slots(name: str) -> set[tuple[str, int]]:
    model = DeadClassifier.load_default()
    image = cv2.imread(str(FIXTURES / name))
    slots = [(s, i) for s in ("left", "right") for i in range(6)]
    feats = np.array([portrait_features(image, LAYOUT, s, i) for s, i in slots])
    return {slot for slot, p in zip(slots, model.predict_many(feats), strict=True) if p >= 0.5}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # 6:10, one red countdown (7) on left 0.
        ("top_g1_1298.jpg", {("left", 0)}),
        # 19:03, two red CRITICAL portraits (left 1 and 3, alive) and a countdown on right 2.
        ("top_g1_2071.jpg", {("right", 2)}),
        # 26:06, cyan Rejuvenator glow on left 1 and 2 (alive); five countdowns on the right.
        ("top_g2_5327.jpg", {("right", 0), ("right", 2), ("right", 3), ("right", 4), ("right", 5)}),
    ],
)
def test_dead_portraits(name, expected):
    assert dead_slots(name) == expected

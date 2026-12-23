"""Portrait-state readers (vision.portrait_state) on small committed crops.

Fixture provenance:
- `fixtures/hero_<id>_<side>.jpg`: portraits from match 112714806 (development), game time
  1300 s; `<id>` is the API hero of that HUD slot (label_source api).
- `fixtures/rejuv_<side>_<n>_<match>_<t>.jpg`: Rejuvenator icon boxes; `<n>` icons counted by
  eye (manual). `yellow` is a box over a yellow scene with no icon (manual).
- `../fixtures/top_*.jpg`: the project's top-bar strips; countdowns and icons read by eye
  (manual), heroes from the API through the match's HUD slot mapping (api).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.tools.labels import STRIP_ORIGIN
from dlns_live.vision.layout import DLNS_2026
from dlns_live.vision.portrait_state import (
    JUNK,
    PortraitModel,
    PortraitState,
    _shrink,
    count_rejuv_icons,
    digit_components,
    hero_features,
    hero_features_batch,
    read_portrait_state,
    read_rejuv_credits,
    red_mask,
    red_masks,
)

HERE = Path(__file__).parent
FIX = HERE / "fixtures"
STRIPS = HERE.parent / "fixtures"


@pytest.fixture(scope="module")
def model() -> PortraitModel:
    return PortraitModel.load_default()


def frame_from_strip(name: str) -> np.ndarray:
    strip = cv2.imread(str(STRIPS / name))
    frame = np.zeros((1080, 1920, 3), np.uint8)
    ox, oy = STRIP_ORIGIN
    frame[oy : oy + strip.shape[0], ox : ox + strip.shape[1]] = strip
    return frame


# ---------------------------------------------------------------- no model needed


def test_area_shrink_matches_cv2():
    rng = np.random.default_rng(0)
    gray = rng.integers(0, 256, (3, 86, 80)).astype(np.uint8)
    for size in (48, 10):
        ours = _shrink(gray, size)
        ref = np.stack([cv2.resize(g, (size, size), interpolation=cv2.INTER_AREA) for g in gray])
        assert np.array_equal(ours, ref.astype(np.float32))
    colour = rng.integers(0, 256, (2, 86, 80, 3)).astype(np.uint8)
    ours = _shrink(colour, 8)
    ref = np.stack([cv2.resize(c, (8, 8), interpolation=cv2.INTER_AREA) for c in colour])
    assert np.abs(ours - ref).max() <= 1  # cv2's fixed-point rounding on 3 channels


def test_batch_features_equal_single():
    a = cv2.imread(str(FIX / "hero_1_left.jpg"))
    b = cv2.imread(str(FIX / "hero_52_right.jpg"))
    batch = hero_features_batch([a, b], ["left", "right"])
    assert batch.shape[0] == 2
    assert np.allclose(batch[0], hero_features(a, "left"))
    assert np.allclose(batch[1], hero_features(b, "right"))


def test_red_masks_equal_single():
    crops = [cv2.imread(str(FIX / n)) for n in ("hero_1_left.jpg", "hero_81_right.jpg")]
    for one, many in zip([red_mask(c) for c in crops], red_masks(crops), strict=True):
        assert np.array_equal(one, many)


def test_no_digits_on_plain_crop():
    assert digit_components(np.full((86, 80, 3), 90, np.uint8)) == []


@pytest.mark.parametrize(
    ("name", "screen", "count"),
    [
        ("rejuv_left_3_112714806_1170.jpg", "left", 3),
        ("rejuv_left_2_112714806_1200.jpg", "left", 2),
        ("rejuv_left_1_112691800_1005.jpg", "left", 1),
        ("rejuv_left_0_112691800_1100.jpg", "left", 0),
        ("rejuv_right_3r_112691800_1500.jpg", "right", 3),
    ],
)
def test_rejuv_icon_count(name, screen, count):
    got, conf = count_rejuv_icons(cv2.imread(str(FIX / name)), screen)
    assert got == count
    assert conf >= 0.9


def test_rejuv_yellow_scene_is_low_confidence():
    # Known failure mode: a yellow scene behind the box yields a stray icon-shaped blob.
    # The reader must at least flag it with a low confidence.
    got, conf = count_rejuv_icons(cv2.imread(str(FIX / "rejuv_left_yellow_112691800_874.jpg")),
                                  "left")  # fmt: skip
    assert got is None or got == 0 or conf < 0.5


def test_layout_without_rejuv_box():
    other = dataclasses.replace(DLNS_2026, name="other", extra={})
    frame = np.zeros((1080, 1920, 3), np.uint8)
    assert read_rejuv_credits(frame, other) == {"left": (None, 0.0), "right": (None, 0.0)}


# ---------------------------------------------------------------- shipped model


def test_model_shape(model):
    assert len(model.hero_classes) == 18
    assert model.digit_coef.shape[0] == JUNK + 1
    assert model.hero_centroids.shape == (18, model.hero_mean.shape[0])


@pytest.mark.parametrize(
    "name", ["hero_1_left.jpg", "hero_19_left.jpg", "hero_52_right.jpg", "hero_81_right.jpg"]
)
def test_hero_fixture(model, name):
    _, hero, side = Path(name).stem.split("_")
    crop = cv2.imread(str(FIX / name))
    [(got, conf)] = model.read_hero(hero_features(crop, side)[None])
    assert got == int(hero)
    assert conf >= 0.7


def test_black_frame(model):
    out = read_portrait_state(np.zeros((1080, 1920, 3), np.uint8), DLNS_2026, model)
    assert set(out) == {"left", "right"}
    for states in out.values():
        assert len(states) == 6
        assert all(isinstance(s, PortraitState) for s in states)
        assert all(s.respawn_s is None for s in states)
        assert all(s.rejuv is False for s in states)


G1 = {"left": [13, 19, 79, 50, 18, 65], "right": [17, 52, 27, 15, 84, 67]}  # match 112691800
G2 = {"left": [1, 19, 27, 67, 14, 84], "right": [52, 81, 77, 10, 80, 65]}  # match 112714806
NONE6 = [None] * 6


@pytest.mark.parametrize(
    ("name", "heroes", "respawn", "rejuv", "min_heroes"),
    [
        # 6:10, countdown 7 on left 0.
        ("top_g1_1298.jpg", G1, {"left": [7] + [None] * 5, "right": NONE6},
         {"left": False, "right": False}, 11),
        # 19:03, countdown 29 on right 2; two red CRITICAL portraits (alive) on the left.
        ("top_g1_2071.jpg", G1, {"left": NONE6, "right": [None, None, 29, None, None, None]},
         {"left": False, "right": False}, 10),
        # 26:06, five countdowns on the right (23 has touching digits); one Rejuvenator icon
        # under the left (amber) souls box. Left 1 and 2 have a cyan glow that is not the
        # Rejuvenator (it is seen before any Mid Boss kill, docs/readers/portraits.md).
        ("top_g2_5327.jpg", G2, {"left": NONE6, "right": [38, None, 57, 12, 20, 23]},
         {"left": True, "right": False}, 8),
    ],
)  # fmt: skip
def test_strip_end_to_end(model, name, heroes, respawn, rejuv, min_heroes):
    out = read_portrait_state(frame_from_strip(name), DLNS_2026, model)
    reported = 0
    for screen in ("left", "right"):
        states = out[screen]
        assert [s.respawn_s for s in states] == respawn[screen]
        assert all(s.rejuv is rejuv[screen] for s in states)
        for s, api in zip(states, heroes[screen], strict=True):
            assert s.hero_id in (None, api)  # never a wrong hero on these frames
            reported += s.hero_id is not None
    assert reported >= min_heroes


def test_week40_countdowns_sit_higher(model):
    """Week 40 (dzTBAt8Ec7c, 13:33): the countdown digits sit about 7 px higher in the
    portrait than on the finals feed (top 37-38 against 44-46), which the old digit-top
    gate (42-49) dropped, so no countdown was read on that broadcast. Values checked by eye."""
    out = read_portrait_state(frame_from_strip("top_w40_1753.jpg"), DLNS_2026, model)
    assert [s.respawn_s for s in out["left"]] == [17] + [None] * 5
    assert [s.respawn_s for s in out["right"]] == [None, None, 19, None, 0, None]

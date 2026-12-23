"""Layout registry and detector. Synthetic frames (`label_source = synthetic`) painted with
each layout's colour patches; real-footage results are in docs/readers/layouts.md."""

from __future__ import annotations

import dataclasses

import cv2
import numpy as np
import pytest

from dlns_live.vision import hud
from dlns_live.vision import layout as L

AMBER = {
    "dlns_2026": (20, 220, 200),
    "dlns_2025_08": (24, 190, 130),
    "dlns_2026_01": (24, 220, 134),
}
SAPPH = {
    "dlns_2026": (110, 150, 200),
    "dlns_2025_08": (120, 100, 150),
    "dlns_2026_01": (113, 130, 140),
}


def _paint(frame, box, hsv):
    x0, y0, x1, y1 = box
    frame[y0:y1, x0:x1] = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0]


def _hud_frame(name: str, amber_left: bool = True) -> np.ndarray:
    lay = L.LAYOUTS[name]
    frame = np.full((1080, 1920, 3), 40, np.uint8)
    sides = {"left": AMBER, "right": SAPPH} if amber_left else {"left": SAPPH, "right": AMBER}
    for s, col in sides.items():
        _paint(frame, lay.soul_bar[s], col[name])
        for i in range(6):
            _paint(frame, lay.player_souls_box(s, i), col[name])
    return frame


def test_registry_holds_all_layouts_and_keeps_dlns_2026():
    assert set(L.LAYOUTS) == {"dlns_2026", "dlns_2025_08", "dlns_2026_01"}
    assert L.PROFILES is L.LAYOUTS
    d = L.LAYOUTS["dlns_2026"]
    assert d is L.DLNS_2026
    assert d.clock == (912, 70, 1008, 102)
    assert d.soul_bar == {"left": (856, 110, 876, 136), "right": (1046, 110, 1066, 136)}
    assert d.faction_hsv is None


@pytest.mark.parametrize("name", ["dlns_2026", "dlns_2025_08", "dlns_2026_01"])
@pytest.mark.parametrize("amber_left", [True, False])
def test_detects_each_layout(name, amber_left):
    got, score = L.detect_layout(_hud_frame(name, amber_left))
    assert got == name
    assert score == 1.0


def test_no_hud_detects_nothing():
    assert L.detect_layout(np.full((1080, 1920, 3), 40, np.uint8))[0] is None


@pytest.mark.parametrize("amber_left", [True, False])
def test_layout_bar_faction_matches_hud_for_dlns_2026(amber_left):
    frame = _hud_frame("dlns_2026", amber_left)
    assert L.bar_faction(frame, L.DLNS_2026) == hud.bar_faction(frame, L.DLNS_2026)


def test_older_layouts_need_their_own_colour_rule():
    """The 2025 soul totals are translucent: the 2026 rule misses them, so hud reads each
    layout under its own rule."""
    lay = L.LAYOUTS["dlns_2025_08"]
    frame = _hud_frame("dlns_2025_08")
    assert L.bar_faction(frame, lay) == {"left": "amber", "right": "sapphire"}
    assert L.bar_faction(frame, dataclasses.replace(lay, faction_hsv=None))["left"] is None
    assert hud.bar_faction(frame, lay) == {"left": "amber", "right": "sapphire"}
    assert hud.is_in_game(hud.bar_faction(frame, lay))


@pytest.mark.parametrize("name", ["dlns_2025_08", "dlns_2026_01"])
def test_older_profiles_are_inside_the_frame(name):
    lay = L.LAYOUTS[name]
    boxes = [lay.clock, lay.match_id, lay.minimap, *lay.team_souls.values()]
    boxes += [*lay.soul_bar.values(), *lay.team_name.values()]
    boxes += [lay.player_souls_box(s, i) for s in ("left", "right") for i in range(6)]
    boxes += [lay.portrait_box(s, i) for s in ("left", "right") for i in range(6)]
    for x0, y0, x1, y1 in boxes:
        assert 0 <= x0 < x1 <= 1920 and 0 <= y0 < y1 <= 1080

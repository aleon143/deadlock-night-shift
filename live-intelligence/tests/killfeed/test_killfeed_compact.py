"""Compact kill-feed style (week 40, dzTBAt8Ec7c) on real feed crops (x 0-480, from y 200).

What each line shows was checked by eye on the full frames: video time in the file name.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.vision.killfeed import FEED_BOX, read_killfeed
from dlns_live.vision.killfeed_compact import read_killfeed_compact

FIX = Path(__file__).parent / "fixtures"


def frame(name: str) -> np.ndarray:
    crop = cv2.imread(str(FIX / name))
    assert crop is not None, name
    full = np.zeros((1080, 1920, 3), np.uint8)
    x0, y0 = FEED_BOX[:2]
    full[y0 : y0 + crop.shape[0], x0 : x0 + crop.shape[1]] = crop
    return full


def summary(entries) -> list[tuple]:
    return [(e.kind, e.killer_faction, e.victim_faction) for e in entries]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # FREEMOK (amber) -> FRIENDLY WALKER (green panel); OSES (amber) -> HOOT (sapphire).
        ("feed_w40_1755.jpg", [("other", "amber", None), ("kill", "amber", "sapphire")]),
        # LYSTIC (sapphire) URN PICKED UP!; VRAIC (sapphire, two assists) -> FREEMOK (tan amber).
        ("feed_w40_1925.jpg", [("other", "sapphire", None), ("kill", "sapphire", "amber")]),
        # FREEMOK (amber) -> FRIENDLY WALKER in a sapphire panel: wider than a name, not a kill.
        ("feed_w40_2400.jpg", [("other", "amber", None)]),
        # Two FRIENDLY BASE GUARDIAN lines, blue then saturated yellow panel.
        ("feed_w40_2700.jpg", [("other", "amber", None), ("other", "amber", None)]),
    ],
)  # fmt: skip
def test_compact_lines(name, expected):
    entries = read_killfeed_compact(frame(name), FEED_BOX)
    assert summary(entries) == expected
    assert all(e.detail in ("kill", "compact_unclassified") for e in entries)
    assert all(e.killer_hero_id is None and e.victim_hero_id is None for e in entries)


def test_read_killfeed_falls_back_to_the_compact_style():
    assert summary(read_killfeed(frame("feed_w40_1755.jpg"), matcher=None)) == [
        ("other", "amber", None),
        ("kill", "amber", "sapphire"),
    ]


def test_compact_tracker_key_is_the_arrow_past_the_assist_tiles():
    # VRAIC's line has two assist tiles: the tracker key is the arrow, past the last one, not
    # where the killer panel ends (that end jumps when a tile touches the panel).
    e = read_killfeed_compact(frame("feed_w40_1925.jpg"), FEED_BOX)[1]
    assert e.fingerprint[6] * 6 >= e.killer_icon[2] - FEED_BOX[0] + 12  # at least one tile


def test_empty_frame_has_no_compact_lines():
    assert read_killfeed_compact(np.zeros((1080, 1920, 3), np.uint8), FEED_BOX) == []


def test_tracker_marks_compact_events():
    from dlns_live.vision.killfeed import FeedTracker

    tr = FeedTracker()
    for t in (0.0, 0.5, 1.0):
        tr.update(t, read_killfeed_compact(frame("feed_w40_1755.jpg"), FEED_BOX))
    events = tr.finish()
    assert [(e.kind, e.frames, e.compact) for e in events] == [
        ("other", 3, True),
        ("kill", 3, True),
    ]


# --- Rejuvenator capture lines (D46). Built on weeks 40 and 52; week 57 is the held-out check.


def captures(name: str) -> list[str | None]:
    return [
        e.killer_faction
        for e in read_killfeed_compact(frame(name), FEED_BOX)
        if e.kind == "mid_boss" and e.detail == "rejuv_claimed"
    ]


def test_capture_lines_of_a_handover_in_order():
    # 100521177 at game time 945: JONJON (amber), POPPERS (sapphire), SAIAH (amber) captured
    # the Rejuvenator, newest at the bottom; the API's claimant is amber.
    assert captures("feed_w52_100521177_t945.png") == ["amber", "sapphire", "amber"]


def test_capture_lines_of_one_side():
    # 85214988 at video 2105: REYACHE, OVERSEAS and FREEMOK (amber) captured it.
    assert captures("feed_w40_85214988_v2105.png") == ["amber", "amber", "amber"]


def test_an_urn_returned_line_is_not_a_capture():
    # 85214988 at video 1722: VRAIC -> SOUL URN RETURNED! has the same yellow square and grey
    # panel, but the arrow of the other lines.
    assert captures("feed_w40_85214988_v1722.png") == []


@pytest.mark.parametrize("name", ["feed_w40_1755.jpg", "feed_w40_1925.jpg", "feed_w40_2700.jpg"])
def test_other_compact_lines_are_not_captures(name):
    assert captures(name) == []


@pytest.mark.parametrize(
    "name",
    [
        "feed_w40_85225088_v5733_urn.png",
        "feed_w40_85234319_v8221_urn.png",
        "feed_w40_85234319_v8761_urn.png",
        "feed_w40_85234319_v8925_urn_picked.png",
    ],
)
def test_an_urn_line_without_a_readable_arrow_is_not_a_capture(name):
    # Codex late r8 #6: SOUL URN RETURNED! / URN PICKED UP! lines whose arrow was not found
    # were read as captures; their grey panel is narrower than CAPTURED REJUVENATOR's.
    assert captures(name) == []

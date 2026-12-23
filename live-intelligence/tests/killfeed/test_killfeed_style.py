"""Kill-feed style kept per broadcast (`FeedStyle`) and the compact line grid, on real crops.

Negative fixtures (review week40-r1 #13), cut to the feed box (x 0-480, y 200-700) from the
2-fps crop cache and saved as JPEG q95 (the old readers misfire on them as on the PNGs):

- feed_112691800_v2244.5.jpg: finals, scenery (tan ceiling). Before the grid check the
  compact reader gave two `compact_unclassified` lines (tops y 251 and 272).
- feed_112714806_v5126.5.jpg: finals, scenery (blue glow). One line (top y 660).
- feed_w40_85214988_v952.0.jpg: week 40 at game time 12, a yellow wall and no feed on screen.
  The full-panel reader reads a Rejuvenator claim at confidence 0.85.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.vision.killfeed import FEED_BOX, is_compact, read_killfeed
from dlns_live.vision.killfeed_compact import on_grid, read_killfeed_compact
from dlns_live.vision.killfeed_style import CONFIRM_FRAMES, FeedStyle

FIX = Path(__file__).parent / "fixtures"
W40_CLAIM = "feed_w40_85214988_v952.0.jpg"


def frame(name: str, y0: int = FEED_BOX[1]) -> np.ndarray:
    crop = cv2.imread(str(FIX / name))
    assert crop is not None, name
    full = np.zeros((1080, 1920, 3), np.uint8)
    full[y0 : y0 + crop.shape[0], : crop.shape[1]] = crop
    return full


def kinds(entries) -> list[tuple[str, str]]:
    return [(e.kind, e.detail) for e in entries]


def test_line_grid():
    assert all(on_grid(y) for y in (204, 244, 284, 324, 202, 206, 646))
    assert not any(on_grid(y) for y in (251, 272, 660, 212, 199, 230))


@pytest.mark.parametrize("name", ["feed_112691800_v2244.5.jpg", "feed_112714806_v5126.5.jpg"])
def test_finals_scenery_is_not_a_compact_line(name):
    img = frame(name)
    assert read_killfeed_compact(img, FEED_BOX) == []
    assert read_killfeed(img, matcher=None) == []
    assert read_killfeed(img, matcher=None, style=FeedStyle()) == []


def test_full_reader_claim_on_week40_scenery_is_withheld():
    img = frame(W40_CLAIM)
    # Read alone, the frame still gives the claim: the fix is the style kept across frames.
    assert kinds(read_killfeed(img, matcher=None)) == [("mid_boss", "rejuv_claimed")]
    unknown = FeedStyle()
    assert read_killfeed(img, matcher=None, style=unknown) == []
    assert unknown.style == "unknown"
    assert read_killfeed(img, matcher=None, style=FeedStyle(style="compact")) == []


def test_compact_broadcast_is_confirmed_and_kept():
    style = FeedStyle()
    kill = frame("feed_w40_1755.jpg")  # a compact kill and a compact objective line
    for _ in range(CONFIRM_FRAMES):
        assert style.style == "unknown"
        assert kinds(read_killfeed(kill, matcher=None, style=style)) == [
            ("other", "compact_unclassified"),
            ("kill", "kill"),
        ]
    assert style.style == "compact"
    # An empty compact frame no longer lets the full reader run.
    assert read_killfeed(frame(W40_CLAIM), matcher=None, style=style) == []
    # Finals kills seen later do not move a confirmed style.
    finals_kill = frame("feed_112691800_t982.png", 196)
    for _ in range(CONFIRM_FRAMES + 1):
        assert read_killfeed(finals_kill, matcher=None, style=style) == []
    assert style.style == "compact"


def test_full_broadcast_withholds_other_kinds_until_confirmed():
    style = FeedStyle()
    claim = frame("feed_112714806_t1568.png", 196)  # Mid Boss killed, kill, claim, unknown
    assert kinds(read_killfeed(claim, matcher=None, style=style)) == [("kill", "kill")]
    kill = frame("feed_112691800_t982.png", 196)
    for _ in range(CONFIRM_FRAMES - 1):
        read_killfeed(kill, matcher=None, style=style)
    assert style.style == "full"
    assert kinds(read_killfeed(claim, matcher=None, style=style)) == [
        ("mid_boss", "killed"),
        ("other", "unknown"),
        ("kill", "kill"),
        ("mid_boss", "rejuv_claimed"),
    ]
    # The compact reader is not consulted on a confirmed full broadcast.
    w40 = read_killfeed(frame("feed_w40_1755.jpg"), matcher=None, style=style)
    assert not any(is_compact(e) for e in w40)


def test_only_kills_are_evidence():
    style = FeedStyle()
    other = frame("feed_w40_2400.jpg")  # one compact objective line, no kill
    for _ in range(CONFIRM_FRAMES + 2):
        assert kinds(read_killfeed(other, matcher=None, style=style)) == [
            ("other", "compact_unclassified")
        ]
    assert style.style == "unknown"
    assert style.compact_frames == 0 and style.full_frames == 0


def test_style_is_deterministic():
    names = ["feed_w40_2400.jpg", W40_CLAIM, "feed_w40_1755.jpg"] * 3
    runs = []
    for _ in range(2):
        style = FeedStyle()
        runs.append([kinds(read_killfeed(frame(n), matcher=None, style=style)) for n in names])
        runs[-1].append([style.style])
    assert runs[0] == runs[1]

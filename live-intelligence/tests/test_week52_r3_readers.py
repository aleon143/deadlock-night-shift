"""Codex week-52 r3 #8: synthetic compact lines through the complete reader.

Each frame carries one line built from the real templates: an amber killer panel, the arrow
(`killfeed_compact_arrow.png`) and a sapphire second panel, optionally with the word FRIENDLY
(`killfeed_compact_friendly.png`), part of it covered, a solid block or a name. Synthetic
(label_source = synthetic).
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from dlns_live.vision import killfeed_compact as kc
from dlns_live.vision.killfeed import FEED_BOX

AMBER = (40, 130, 230)  # BGR: hue ~14, in the amber panel mask
SAPPHIRE = (200, 90, 60)  # BGR: hue ~110, in the sapphire panel mask
TOP = kc.LINE_Y0  # the first line slot (frame y)
ARROW_AT = 260  # the arrow's left column (frame x)
VICTIM_AT = ARROW_AT + 36  # the second panel's first column: VICTIM_START past the arrow
WHITE = (255, 255, 255)


def line(width: int, text=None) -> np.ndarray:
    """A full frame with one compact line; `text(frame, x0, y0)` draws on the second panel."""
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[TOP : TOP + kc.LINE_H, 70 : ARROW_AT - 6] = AMBER
    arrow = kc._arrow()
    ah, aw = arrow.shape
    y = TOP + kc.ARROW_DY
    f[y : y + ah, ARROW_AT : ARROW_AT + aw] = arrow[..., None]
    f[TOP : TOP + kc.LINE_H, VICTIM_AT : VICTIM_AT + width] = SAPPHIRE
    f[TOP + 4 : TOP + 28, VICTIM_AT + 4 : VICTIM_AT + 30] = (40, 40, 40)  # the victim icon
    if text is not None:
        text(f, VICTIM_AT, TOP)
    return f


def friendly(covered: int = 0):
    """The word FRIENDLY (76 px wide) at its place in an objective panel, its first `covered`
    columns under a white overlay (a chat bubble)."""

    def draw(f, x0, y0):
        t = kc._friendly()
        ys, xs = np.nonzero(t)
        f[y0 + 8 + ys, x0 + 41 + xs] = WHITE
        f[y0 + 8 : y0 + 8 + t.shape[0], x0 + 41 : x0 + 41 + covered] = WHITE

    return draw


def block(w: int, h: int):
    def draw(f, x0, y0):
        f[y0 + 10 : y0 + 10 + h, x0 + 41 : x0 + 41 + w] = WHITE

    return draw


def name(label: str = "OSES"):
    def draw(f, x0, y0):
        cv2.putText(f, label, (x0 + 36, y0 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, WHITE, 1)

    return draw


def read(frame) -> list[tuple]:
    return [
        (e.kind, e.killer_faction, e.victim_faction)
        for e in kc.read_killfeed_compact(frame, FEED_BOX)
    ]


KILL = [("kill", "amber", "sapphire")]
OTHER = [("other", "amber", None)]


def test_the_synthetic_line_is_read_as_one_line():
    assert len(kc.read_killfeed_compact(line(120), FEED_BOX)) == 1


@pytest.mark.parametrize(
    ("width", "text", "expected"),
    [
        (170, friendly(), OTHER),  # objective panel, word visible
        (170, None, OTHER),  # wide and empty: no name text
        (170, block(15, 11), OTHER),  # was a kill: a solid block is not a name (r3 #8)
        (137, block(15, 11), OTHER),  # short, whole mask one block: not a kill
        (130, block(60, 14), OTHER),  # a chat bubble over the whole word
        (137, friendly(), OTHER),  # short objective panel, word visible
        (137, friendly(covered=40), OTHER),  # partly hidden word scores between the two
        (120, name(), KILL),  # a short name
        (170, name("FEAKY MLC GOOBER"), KILL),  # a long name
        (137, None, KILL),  # short and blank: the week-40 rule (short names read blank)
    ],
)  # fmt: skip
def test_compact_reader_on_synthetic_lines(width, text, expected):
    assert read(line(width, text)) == expected


def test_a_solid_part_beside_name_text_is_still_a_name():
    # Seven accepted real panels contain a solid 15 x 11 region: only a whole-mask block is
    # rejected.
    def draw(f, x0, y0):
        name("FEAKY MLC")(f, x0, y0)
        f[y0 + 10 : y0 + 21, x0 + 105 : x0 + 120] = WHITE

    assert read(line(137, draw)) == KILL


@pytest.mark.parametrize(("width", "covered"), [(137, 45), (170, 50), (137, 65)])
def test_partial_occlusion_is_a_documented_residual(width, covered):
    # 45-65 of FRIENDLY's 76 px under a white overlay: block plus the rest of the word reads
    # as a name (module docstring). A kill line only confirms a portrait death; it never
    # makes one alone.
    assert read(line(width, friendly(covered))) == KILL


@pytest.mark.parametrize("width", [137, 170])
def test_a_word_covered_whole_is_a_solid_block(width):
    assert read(line(width, friendly(covered=76))) == OTHER


def test_solid_threshold_ignores_a_single_stroke():
    stroke = np.zeros((kc.LINE_H, 100), np.uint8)
    stroke[10:21, 30:32] = 255  # a capital I: 22 px, fill 1.0
    assert not kc._solid(stroke)
    stroke[10:21, 30:45] = 255  # the 15 x 11 block of Codex's case
    assert kc._solid(stroke)

"""Text readers that run on any system: RapidOCR (PP-OCR models on onnxruntime).

They take the place of Apple Vision (`reader.VisionReader`, `postgame.PostGameReader`) where it
does not exist. Models come with the package: nothing is downloaded. Measured against Apple's
reader in docs/reports/text-readers.md.
"""

from __future__ import annotations

from functools import cache

import cv2
import numpy as np

from dlns_live.vision.postgame import BAND, parse_postgame
from dlns_live.vision.reader import EMPTY, Reading

# The recogniser merges two equal digits in a row when they are narrow (109111762 became
# 10911762), so the ID is stretched sideways; the crop's empty left part is left out.
ID_SKIP_PX = 60
ID_SCALE = (6, 3)  # across, down
NAME_SCALE = (2, 2)
# The engine wants 1.0 for a match ID it may count (`ID_MIN_CONFIDENCE`, Apple's scale). At this
# score 2% of the readings on the development games were wrong, against 10% of Apple's.
ID_SURE = 0.90


@cache
def _recogniser():
    import onnxruntime
    from rapidocr import RapidOCR

    onnxruntime.disable_telemetry_events()  # the Windows build has them
    ocr = RapidOCR(params={"Global.log_level": "error"})
    # Its models are loaded when first used, and one that is missing is then looked for on the
    # internet: do that now, not at the first scoreboard of a show.
    blank = np.zeros((48, 160, 3), np.uint8)
    cv2.putText(blank, "MATCH", (10, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    ocr(blank, use_det=False, use_cls=False, use_rec=True)
    ocr(blank, use_det=True, use_cls=False, use_rec=True)
    return ocr


class RapidReader:
    name = "rapidocr"

    def __init__(self) -> None:
        self._ocr = _recogniser()

    def read(self, crops: list[np.ndarray], kinds: list[str] | None = None) -> list[Reading]:
        """One reading per crop, in order. Crops are BGR images of single text fields."""
        out = []
        for crop, kind in zip(crops, kinds or [""] * len(crops), strict=True):
            is_id = kind == "match_id"
            if is_id:
                crop = crop[:, ID_SKIP_PX:]
            fx, fy = ID_SCALE if is_id else NAME_SCALE
            big = cv2.resize(crop, None, fx=fx, fy=fy, interpolation=cv2.INTER_CUBIC)
            found = self._ocr(big, use_det=False, use_cls=False, use_rec=True)
            if not found.txts or not found.txts[0]:
                out.append(EMPTY)
                continue
            score = float(found.scores[0])
            if is_id:
                score = 1.0 if score >= ID_SURE else min(score, 0.5)
            out.append(Reading(found.txts[0], score))
        return out


class RapidPostGameReader:
    """`PostGameReader` with RapidOCR: about half a second per frame, on frames without a game."""

    def __init__(self) -> None:
        self._ocr = _recogniser()

    def read(self, image: np.ndarray) -> dict | None:
        x0, y0, x1, y1 = BAND
        band = image[y0:y1, x0:x1]
        if float(band.mean()) < 12:  # black frame: nothing to read
            return None
        found = self._ocr(band, use_det=True, use_cls=False, use_rec=True)
        if found.txts is None:
            return None
        items = []
        for text, box in zip(found.txts, found.boxes, strict=True):
            (x, y), (w, h) = box.min(axis=0), np.ptp(box, axis=0)
            items.append((text, float(x), float(y), float(w), float(h)))
        return parse_postgame(items, band)

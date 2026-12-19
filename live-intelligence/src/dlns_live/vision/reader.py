"""Text readers for HUD fields.

`VisionReader` uses Apple's on-device text recognition (Vision framework, through `ocrmac`).
All field crops of a frame are pasted into one montage so a frame costs one recognition call.
It is the teacher for the portable glyph reader and the reader for free text (team names).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Reading:
    text: str
    confidence: float  # 0 when nothing was read


EMPTY = Reading("", 0.0)


class VisionReader:
    name = "apple-vision"

    def __init__(self, *, level: str = "accurate", scale: int = 3, pad: int = 12) -> None:
        from ocrmac import ocrmac  # macOS only; imported lazily so other platforms can import us

        self._ocrmac = ocrmac
        self.level = level
        self.scale = scale
        self.pad = pad

    def read(self, crops: list[np.ndarray], kinds: list[str] | None = None) -> list[Reading]:
        """One reading per crop, in order. Crops are BGR images of single text fields.
        `kinds` (what each crop is) is part of the reader interface; this reader ignores it."""
        from PIL import Image

        if not crops:
            return []
        tiles = [
            cv2.resize(c, None, fx=self.scale, fy=self.scale, interpolation=cv2.INTER_CUBIC)
            for c in crops
        ]
        width = max(t.shape[1] for t in tiles) + 2 * self.pad
        rows: list[tuple[int, int]] = []
        y = self.pad
        for t in tiles:
            rows.append((y, y + t.shape[0]))
            y += t.shape[0] + 2 * self.pad
        sheet = np.zeros((y, width, 3), dtype=np.uint8)
        for t, (y0, y1) in zip(tiles, rows, strict=True):
            sheet[y0:y1, self.pad : self.pad + t.shape[1]] = t
        results = self._ocrmac.OCR(
            Image.fromarray(cv2.cvtColor(sheet, cv2.COLOR_BGR2RGB)),
            recognition_level=self.level,
            language_preference=["en-US"],
        ).recognize()
        height = sheet.shape[0]
        parts: list[list[tuple[float, str, float]]] = [[] for _ in crops]
        for text, conf, (bx, by, _bw, bh) in results:
            # Vision boxes are normalised with the origin at the bottom-left.
            centre_y = (1.0 - by - bh / 2.0) * height
            for i, (y0, y1) in enumerate(rows):
                if y0 - self.pad <= centre_y < y1 + self.pad:
                    parts[i].append((bx, text, float(conf)))
                    break
        out: list[Reading] = []
        for p in parts:
            if not p:
                out.append(EMPTY)
                continue
            p.sort()
            out.append(Reading(" ".join(t for _, t, _ in p), min(c for _, _, c in p)))
        return out

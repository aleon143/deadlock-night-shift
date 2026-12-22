"""Read the post-game scoreboard header: winner, match ID, kills, game time.

The header shows each team's name with VICTORY or DEFEAT under it, kills and net worth in the
faction's colour, the final game time and `MATCH <id>`. The faction of each half is taken from
the colour of its kills number, never from which half it is.
"""

from __future__ import annotations

import re

import cv2
import numpy as np

from dlns_live.vision.parse import parse_clock

BAND = (100, 40, 1820, 200)  # x0, y0, x1, y1 in the 1920x1080 frame
_MATCH = re.compile(r"MATCH\s*:?\s*(\d{7,10})")
_NET = re.compile(r"^(\d{1,3}(?:\.\d)?)K$", re.IGNORECASE)


def _faction_of(patch: np.ndarray) -> str | None:
    """Faction colour of a number: gold is amber, blue is sapphire."""
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    strong = hsv[(hsv[:, 1] > 70) & (hsv[:, 2] > 110)]
    if len(strong) < 20:
        return None
    h = float(np.median(strong[:, 0]))
    if 10 <= h <= 32:
        return "amber"
    if 95 <= h <= 130:
        return "sapphire"
    return None


def parse_postgame(items: list[tuple[str, float, float, float, float]], band: np.ndarray):
    """`items` are (text, x, y, w, h) in band pixels. Returns a dict, or None when the band
    is not a scoreboard header (both VICTORY and DEFEAT must be present)."""
    width = band.shape[1]
    mid = width / 2
    spans = {
        t.upper(): (x, x + w, y) for t, x, y, w, h in items if t.upper() in ("VICTORY", "DEFEAT")
    }
    verdicts = {t: (x0 + x1) / 2 for t, (x0, x1, _y) in spans.items()}
    if set(verdicts) != {"VICTORY", "DEFEAT"}:
        return None
    if (verdicts["VICTORY"] < mid) == (verdicts["DEFEAT"] < mid):
        return None
    out: dict = {
        "winner_screen": "left" if verdicts["VICTORY"] < mid else "right",
        "match_id": None,
        "game_time_s": None,
        "names": {},
        "kills": {},
        "net_worth": {},
        "faction": {},
    }
    # Names, numbers and the clock all start above the VICTORY and DEFEAT line. Text that starts
    # lower is a hero portrait or the match ID.
    line_y = max(y for _x0, _x1, y in spans.values())
    under = {"left" if (x0 + x1) / 2 < mid else "right": (x0, x1) for x0, x1, _y in spans.values()}
    for text, x, y, w, h in items:
        cx = x + w / 2
        screen = "left" if cx < mid else "right"
        upper = text.upper().strip()
        m = _MATCH.search(upper)
        if m:
            out["match_id"] = int(m.group(1))
        elif upper in ("VICTORY", "DEFEAT", "KILLS", "NET WORTH", "GAME TIME") or y >= line_y:
            continue
        elif abs(cx - mid) < 0.06 * width and parse_clock(text) is not None:
            out["game_time_s"] = parse_clock(text)
        elif _NET.match(upper):
            out["net_worth"][screen] = int(float(_NET.match(upper).group(1)) * 1000)
        elif upper.isdigit() and len(upper) <= 3 and abs(cx - mid) < 0.2 * width:
            out["kills"][screen] = int(upper)
            pad = 2
            patch = band[
                max(int(y) - pad, 0) : int(y + h) + pad, max(int(x) - pad, 0) : int(x + w) + pad
            ]
            out["faction"][screen] = _faction_of(patch)
        elif (
            abs(cx - mid) > 0.2 * width
            and len(upper) >= 2
            and h > 0.15 * band.shape[0]
            and x < under[screen][1]
            and x + w > under[screen][0]  # above its verdict; the logo stands beside both
        ):
            out["names"][screen] = text.strip()
    return out


class PostGameReader:
    """Runs Apple Vision on the header band. Use on frames without the live HUD."""

    def __init__(self) -> None:
        from ocrmac import ocrmac

        self._ocrmac = ocrmac

    def read(self, image: np.ndarray) -> dict | None:
        from PIL import Image

        x0, y0, x1, y1 = BAND
        band = image[y0:y1, x0:x1]
        if float(band.mean()) < 12:  # black frame: nothing to read
            return None
        results = self._ocrmac.OCR(
            Image.fromarray(cv2.cvtColor(band, cv2.COLOR_BGR2RGB)),
            recognition_level="accurate",
            language_preference=["en-US"],
        ).recognize()
        hh, ww = band.shape[:2]
        items = [
            (t, bx * ww, (1 - by - bh) * hh, bw * ww, bh * hh)
            for t, _c, (bx, by, bw, bh) in results
        ]
        return parse_postgame(items, band)

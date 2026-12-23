"""Kill feed in the compact style (DLNS week 40, `dzTBAt8Ec7c`).

That broadcast draws the feed as short tiles, not the full-height panels `killfeed.py`
reads:

    [KILLER NAME  (killer icon)] [assist] [assist]  <>>  [(victim icon)  VICTIM NAME]

- Each line is 32 px tall, lines about 40 px apart, the first starting near y 204.
- The killer panel starts near x 70, not at the frame edge, in the killer side's colour.
- Assist icons are small tiles after it, then a white diamond-and-chevron (the arrow).
- The second panel is the victim's: icon then name, in the victim's side colour.
- Objective and urn lines use the same shape. Their second panel reads FRIENDLY GUARDIAN,
  FRIENDLY WALKER, TEMPLE GUARDIAN, URN PICKED UP!, ... It is wider and drawn in green,
  white, yellow or grey, or in a side colour.

Every line carries the arrow, a fixed graphic. Lines are found by matching it
(`killfeed_compact_arrow.png`, cut from week 40 at 21:29 of 85214988):
- It gives the line's rows.
- It gives the split between the killer's group and the second panel.
- Its x is the tracker key: the killer panel's own end is unstable, because the 1-3 px gap
  to the first assist tile is bridged on some frames.
A line also needs the killer side's colour at the panel's left padding (x 71-79), and its
top on the line grid (y 204 + 40 k, within `GRID_TOL`). On finals-style frames the arrow's
best match is at most 0.754 (2,137 frames), and scenery can pass that score and the padding
check together: two lines on finals 112691800 at 22:44.5 (tan ceiling, tops y 251 and 272)
and one on 112714806 at 51:26.5 (blue glow, y 660). None of them sits on the grid; 878 of
the 881 lines the reader found on week-40 game 85214988 do (the other three, score <= 0.738,
were scenery too). The style of a whole broadcast is decided across frames by
`killfeed_style.FeedStyle`.

Only kills are classified. A line is a kill when its second panel is in the other side's
colour, no wider than `NAME_MAX_W`, and does not read FRIENDLY. Width alone does not separate
names from objectives (week 52, `N1SiFHm7XiA`): the player name FEAKY MLC GOOBER makes a
162-176 px panel, while FRIENDLY SHRINE / WALKER / PATRON / GUARDIAN / BASE GUARDIAN panels in
the victim side's colour are 152-204 px, and one half covered by a chat bubble measured 137 px.
Every such objective panel starts with the word FRIENDLY, found as a fixed graphic like the
arrow: its white-text mask is matched against `killfeed_compact_friendly.png` (cut from week
52 at 2757 s). Objective panels score 0.69-0.93 on weeks 40 and 52, player names at most 0.52
(`FRIENDLY_MIN`). A panel wider than 140 px counts only when its text reads as a name; one
with too little text, or a score between the two, stays unclassified; a short one only with
a score between the two. A panel whose whole text mask is one filled rectangle (an overlay
covering the word) is never a kill (`SOLID_MIN_FILL`): no accepted panel of the six week-40
and week-52 games has that shape, though seven contain a solid 15 x 11 region beside their
text, so a solid part alone is not rejected. What stays open is partial occlusion: with
about 45-65 of FRIENDLY's 76 px under a white overlay and the rest of the word visible
(synthetic lines, `tests/test_week52_r3_readers.py`), block plus letters scores like a name,
and blob size and fill of the mask overlap those of bold name text (measured on weeks 40 and
52), so such a panel can still read as a name. That residual is bounded: a kill line only confirms a
portrait death of that side, it never makes a kill alone. Every other line is
reported as kind "other", detail "compact_unclassified": an objective, its owner or a Mid
Boss kill is never inferred from this style. Hero icons are not read (the icon classifier was
fitted on the other style's 40 px icons). Panels are measured on the line's top and bottom
rows, above and below the icons and text.

**Rejuvenator capture lines** (D46) have no arrow. They read

    [CAPTURER NAME  (icon)]  ^  [yellow square]  [CAPTURED REJUVENATOR]

with one line per capture; when the Rejuvenator changes hands, both sides' lines show (week
57 at game time 1037-1041). They are found by their yellow square: a solid block of
saturated yellow 26-28 px wide and 28 tall whose top sits 2 px below a line slot of the grid,
followed at once by a light grey panel, with the capturer's side colour at the padding
(`capture_lines`). A "SOUL URN RETURNED!" line has the same square and panel but the arrow of
the other lines in place of the capture line's up-chevron (week 40, 138 such frames), so a
square on a line that has an arrow is not a capture. Urn lines without a readable arrow (Codex
late r8 #6: "SOUL URN RETURNED!", "URN PICKED UP!") are told apart by the grey panel's width,
measured on its top and bottom edges separately (the longer counts, since an icon or chat
bubble over one edge cuts it short) and past the feed box when the frame allows (a long name
pushes the panel beyond it): "CAPTURED REJUVENATOR" edges measure 168-169 px, both edges
together 166-175 px on 540 of 552 readings in the claim windows of weeks 40 and 52; urn
panels 147-154 px, one urn edge running into a light background 161 px. So 164-180 px. The
edge and box rules were added after week-57 frames showed both cases (D46a), so week 57 is no
clean test of them. The square and panel rules were built on the 13 Mid Boss claims of
weeks 40 and 52 (one with a handover: 100521177 at 934, amber, sapphire, then amber again,
claimed by amber in the API). They are reported as kind
"mid_boss", detail "rejuv_claimed", in the capturer's side, as the full style's claim lines
are.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import cv2
import numpy as np

from dlns_live.vision.images import read_image
from dlns_live.vision.killfeed import FeedEntry, faction_masks

Box = tuple[int, int, int, int]

ARROW_FILE = Path(__file__).with_name("killfeed_compact_arrow.png")
FRIENDLY_FILE = Path(__file__).with_name("killfeed_compact_friendly.png")
ARROW_MIN = 0.72  # template score; lines 0.76-0.99 on week 40, finals frames at most 0.754
ARROW_X = (120, 460)  # columns searched for the arrow (frame coordinates)
ARROW_DY = 3  # the template's top row sits this far below the line's top
LINE_H = 32
LINE_Y0 = 204  # top of the first line (frame y)
LINE_PITCH = 40  # lines sit at LINE_Y0 + LINE_PITCH * k
GRID_TOL = 2  # px a line's top may sit off the grid
PAD_X = (71, 79)  # columns of the killer panel's left padding
PAD_FRAC = 0.6  # share of the padding in the killer side's colour on the line's rows
EDGE_ROWS = 3  # rows at the top and bottom of a line where panels are measured
COL_FRAC = 0.5  # share of edge rows in a colour for a column to belong to a panel
MAX_JOIN_GAP = 2  # columns of break bridged inside one panel
VICTIM_START = (28, 50)  # second panel's first column, from the arrow template's left
VICTIM_MIN_W = 40
KILL_MAX_W = 140  # short-name panels (week 40): kills unless they read FRIENDLY
NAME_MAX_W = 240  # wider second panels have merged with the background or scenery
FRIENDLY_MIN = 0.6  # template score of the word FRIENDLY (see docstring)
NAME_MAX_SCORE = 0.53  # names score at most 0.52; between this and FRIENDLY_MIN: unreadable
TEXT_MIN_INK = 150  # white-text pixels in the searched columns (the word alone has 438)
FRIENDLY_X = (20, 120)  # panel columns searched for it
TEXT_V_MIN, TEXT_S_MAX = 170, 90  # white panel text
# A text mask (in `FRIENDLY_X`) that is one filled rectangle is an overlay, not a name (Codex
# week-52 r3 #8). Fill = mask pixels / their bounding box. On all six week-40 and week-52
# games' saved crops, 4,170 accepted opposing panels: fill at most 0.77 (0.63 among blank
# ones); a solid 15 x 11 block is 1.0. At least `SOLID_MIN_INK` pixels, so one glyph stroke
# (a capital I is about 2 x 11) is never a block; the 15 x 11 block has 165.
SOLID_MIN_FILL = 0.95
SOLID_MIN_INK = 100
# Rejuvenator capture lines (see docstring): measured on weeks 40 and 52 (1080p).
CAPTURE_W = (22, 34)  # the yellow square's width and height
CAPTURE_DY = (0, 5)  # its top below the line slot's top
CAPTURE_FILL = 0.85
CAPTURE_X = (120, 520)  # columns where the square may start (frame coordinates)
CAPTURE_GREY_GAP = 6  # columns between the square and the grey panel
CAPTURE_GREY_W = (164, 180)  # "CAPTURED REJUVENATOR" panel edges 166-175; urn edges up to 161
CAPTURE_GREY_SPAN = 260  # columns searched for the panel's end


def load_templates() -> None:
    """Read both now, so that a missing file shows at the start and not in a game."""
    _arrow()
    _friendly()


@cache
def _arrow() -> np.ndarray:
    t = read_image(ARROW_FILE, cv2.IMREAD_GRAYSCALE)
    if t is None:
        raise FileNotFoundError(ARROW_FILE)
    return t


@cache
def _friendly() -> np.ndarray:
    t = read_image(FRIENDLY_FILE, cv2.IMREAD_GRAYSCALE)
    if t is None:
        raise FileNotFoundError(FRIENDLY_FILE)
    return t


def _solid(region: np.ndarray) -> bool:
    """Is this text mask one filled axis-aligned rectangle (see `SOLID_MIN_FILL`)?"""
    ys, xs = np.nonzero(region)
    if len(ys) < SOLID_MIN_INK:
        return False
    box = (int(ys.max()) - int(ys.min()) + 1) * (int(xs.max()) - int(xs.min()) + 1)
    return len(ys) / box >= SOLID_MIN_FILL


def panel_text(panel: np.ndarray) -> str:
    """What the start of a second panel (BGR, one line tall) reads: "friendly", "name",
    "solid" (the whole text mask is one filled block: an overlay over the panel's text),
    "blank" (too little white text: short names often) or "ambiguous" (a score between names
    and the word: what a partly hidden FRIENDLY gives; no real short panel of weeks 40 and
    52 scores there)."""
    hsv = cv2.cvtColor(panel, cv2.COLOR_BGR2HSV)
    text = ((hsv[..., 2] > TEXT_V_MIN) & (hsv[..., 1] < TEXT_S_MAX)).astype(np.uint8) * 255
    region = text[:, FRIENDLY_X[0] : FRIENDLY_X[1]]
    if _solid(region):
        return "solid"
    t = _friendly()
    if region.shape[0] < t.shape[0] or region.shape[1] < t.shape[1]:
        return "blank"
    if int((region > 0).sum()) < TEXT_MIN_INK:
        return "blank"
    score = float(cv2.matchTemplate(region, t, cv2.TM_CCOEFF_NORMED).max())
    if score >= FRIENDLY_MIN:
        return "friendly"
    return "name" if score < NAME_MAX_SCORE else "ambiguous"


def reads_friendly(panel: np.ndarray) -> bool:
    """Does this second panel start with the word FRIENDLY?"""
    return panel_text(panel) == "friendly"


def is_kill_panel(panel: np.ndarray) -> bool:
    """A second panel already in the other side's colour: is it a player's? Up to
    `KILL_MAX_W` (a short name; the week-40 rule) a name or blank text; wider, up to
    `NAME_MAX_W`, only text that reads as a name: an objective panel with its word hidden
    or missing stays unclassified (Codex week-52 r1 #9, r2 F). A "solid" mask is never a
    kill, at any width (r3 #8)."""
    width = panel.shape[1]
    if width > NAME_MAX_W:
        return False
    text = panel_text(panel)
    return text in ("name", "blank") if width <= KILL_MAX_W else text == "name"


def _side_masks(hsv: np.ndarray) -> dict[str, np.ndarray]:
    amber, sapphire = faction_masks(hsv)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    # The darker shade behind the icons and the tan panel of some lines. Tan amber spreads to
    # hue 25 at saturation ~130; objective yellow is hue 25-27 at ~240.
    yellow = (h >= 24) & (s >= 200)
    amber = amber | ((h >= 10) & (h <= 25) & (s >= 80) & (v >= 90) & ~yellow)
    sapphire = sapphire | ((h >= 100) & (h <= 125) & (s >= 70) & (v >= 90))
    return {"amber": amber, "sapphire": sapphire}


def _runs(flags: np.ndarray, max_gap: int = 0) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start = None
    gap = 0
    for i, f in enumerate(flags):
        if f:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap > max_gap:
                out.append((start, i - gap + 1))
                start, gap = None, 0
    if start is not None:
        out.append((start, len(flags) - gap))
    return out


def _panels(edge: np.ndarray) -> list[tuple[int, int]]:
    return [r for r in _runs(edge.mean(0) >= COL_FRAC, MAX_JOIN_GAP) if r[1] - r[0] >= 4]


def _arrows(gray: np.ndarray, x0: int) -> list[tuple[int, int]]:
    """(x, y) of the arrow template's top-left on each line, in crop coordinates."""
    t = _arrow()
    a, b = max(0, ARROW_X[0] - x0), min(gray.shape[1], ARROW_X[1] - x0)
    if b - a < t.shape[1] or gray.shape[0] < t.shape[0]:
        return []
    score = cv2.matchTemplate(gray[:, a:b], t, cv2.TM_CCOEFF_NORMED)
    out = []
    while True:
        _, best, _, (x, y) = cv2.minMaxLoc(score)
        if best < ARROW_MIN:
            break
        out.append((x + a, y))
        score[max(0, y - LINE_H // 2) : y + LINE_H // 2, :] = -1  # one arrow per line
    return sorted(out, key=lambda p: p[1])


def on_grid(y: int) -> bool:
    """Is frame row `y` the top of a compact line slot?"""
    d = (y - LINE_Y0) % LINE_PITCH
    return y >= LINE_Y0 - GRID_TOL and min(d, LINE_PITCH - d) <= GRID_TOL


def _yellow(hsv: np.ndarray) -> np.ndarray:
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    return (h >= 20) & (h <= 34) & (s >= 180) & (v >= 180)


def _grey(hsv: np.ndarray) -> np.ndarray:
    s, v = hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    return (s < 70) & (v >= 130) & (v <= 245)


def capture_lines(
    hsv: np.ndarray,
    box: Box,
    sides: dict[str, np.ndarray],
    arrow_tops: set[int] | frozenset[int] = frozenset(),
    panel_hsv: np.ndarray | None = None,
) -> list[FeedEntry]:
    """Rejuvenator capture lines (see docstring) in a compact feed crop (`hsv` of `box`).
    `arrow_tops`: crop rows where a line with the arrow starts (an urn line, not a capture).
    `panel_hsv`: the same rows from `box`'s left edge but wider, where the frame allows: a
    long capturer name pushes the grey panel past the feed box, and a panel cut at the box's
    edge cannot be measured (week 57, "FORGIVING MLC GOOBER": 150 px inside the box)."""
    x0, y0, _, _ = box
    yellow = _yellow(hsv).astype(np.uint8)
    grey = _grey(panel_hsv if panel_hsv is not None else hsv)
    pa, pb = PAD_X[0] - x0, PAD_X[1] - x0
    n, _, stats, _ = cv2.connectedComponentsWithStats(yellow)
    out: list[FeedEntry] = []
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in stats[i])
        if not (CAPTURE_W[0] <= w <= CAPTURE_W[1] and CAPTURE_W[0] <= h <= CAPTURE_W[1]):
            continue
        if area / (w * h) < CAPTURE_FILL or not CAPTURE_X[0] <= x0 + x <= CAPTURE_X[1]:
            continue
        top = next(
            (y - d for d in range(CAPTURE_DY[0], CAPTURE_DY[1] + 1) if on_grid(y0 + y - d)),
            None,
        )
        if top is None or top < 0 or top + LINE_H > hsv.shape[0]:
            continue
        if any(abs(top - a) <= 2 * GRID_TOL for a in arrow_tops):
            continue  # an arrow on this line: an urn line
        # The grey panel, just past the square: its top and bottom edge rows, each measured
        # alone (a chat bubble or icon over one edge cuts that edge's run short: week 57).
        g0 = x + w
        panel = None
        for r0 in (top + 1, top + LINE_H - 1 - EDGE_ROWS):
            span = grey[r0 : r0 + EDGE_ROWS, g0 : g0 + CAPTURE_GREY_GAP + CAPTURE_GREY_SPAN]
            cols = span.mean(0) >= COL_FRAC
            start = next((j for j, c in enumerate(cols) if c), None)
            if start is None or start > CAPTURE_GREY_GAP:
                continue
            run = next((r for r in _runs(cols[start:], MAX_JOIN_GAP)), None)
            if run is not None and (panel is None or run[1] > panel[1][1]):
                panel = (start, run)
        if panel is None:
            continue
        start, run = panel
        if not CAPTURE_GREY_W[0] <= run[1] - run[0] <= CAPTURE_GREY_W[1]:
            continue  # not the capture panel's width: an urn line or a light background
        pad = {k: float(m[top + 2 : top + LINE_H - 2, pa:pb].mean()) for k, m in sides.items()}
        side = max(pad, key=lambda k: pad[k])
        if pad[side] < PAD_FRAC:
            continue  # no capturer panel at its place
        out.append(
            FeedEntry(
                kind="mid_boss",
                killer_faction=side,
                killer_hero_id=None,
                victim_faction=None,
                victim_hero_id=None,
                confidence=0.85,
                box=(x0 + pa - 1, y0 + top, x0 + g0 + start + run[1], y0 + top + LINE_H),
                detail="rejuv_claimed",
                killer_icon=None,
                victim_icon=None,
                fingerprint=(
                    "mid_boss",
                    "rejuv_claimed",
                    side,
                    None,
                    None,
                    None,
                    (x0 + x) // 6,
                    None,
                    "compact",
                ),
            )
        )
    return out


def read_killfeed_compact(image: np.ndarray, box: Box) -> list[FeedEntry]:
    """Lines of the compact feed inside `box` (frame coordinates), top to bottom."""
    x0, y0, x1, y1 = box
    crop = image[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    sides = _side_masks(hsv)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    arrows = _arrows(gray, x0)
    wide = image[y0:y1, x0 : min(image.shape[1], x1 + CAPTURE_GREY_SPAN)]
    captures = capture_lines(
        hsv,
        box,
        sides,
        {ay - ARROW_DY for _, ay in arrows},
        cv2.cvtColor(wide, cv2.COLOR_BGR2HSV),
    )
    if not arrows:
        return captures
    pa, pb = PAD_X[0] - x0, PAD_X[1] - x0
    out: list[FeedEntry] = []
    for ax, ay in arrows:
        r0 = ay - ARROW_DY
        r1 = r0 + LINE_H
        if r0 < 0 or r1 > crop.shape[0] or not on_grid(y0 + r0):
            continue
        pad = {k: float(m[r0 + 2 : r1 - 2, pa:pb].mean()) for k, m in sides.items()}
        side = max(pad, key=lambda k: pad[k])
        if pad[side] < PAD_FRAC:
            continue  # no killer panel at its place: not a compact feed line
        rows = np.r_[r0 : r0 + EDGE_ROWS, r1 - EDGE_ROWS : r1]
        kind, detail, conf = "other", "compact_unclassified", 0.5
        victim_side = None
        victim: tuple[int, int] | None = None
        for vs in ("amber", "sapphire"):
            run = next(
                (
                    g
                    for g in _panels(sides[vs][rows])
                    if VICTIM_START[0] <= g[0] - ax <= VICTIM_START[1]
                ),
                None,
            )
            if run is not None and run[1] - run[0] >= VICTIM_MIN_W:
                victim = run
                if vs != side and is_kill_panel(crop[r0:r1, run[0] : run[1]]):
                    kind, detail, conf, victim_side = "kill", "kill", 0.85, vs
                break
        kpanel = next(
            (g for g in _panels(sides[side][rows]) if abs(g[0] - pa) <= 10 and g[1] <= ax), None
        )
        kbox = None
        if kpanel is not None:
            kbox = (x0 + kpanel[1] - LINE_H, y0 + r0, x0 + kpanel[1], y0 + r1)
        vbox = None
        if victim is not None:
            vbox = (x0 + victim[0], y0 + r0, x0 + victim[0] + LINE_H, y0 + r1)
        right = victim[1] if victim is not None else ax + _arrow().shape[1]
        vw = None if victim is None else (victim[1] - victim[0]) // 6
        out.append(
            FeedEntry(
                kind=kind,  # type: ignore[arg-type]
                killer_faction=side,
                killer_hero_id=None,
                victim_faction=victim_side,
                victim_hero_id=None,
                confidence=conf,
                box=(x0 + pa - 1, y0 + r0, x0 + right, y0 + r1),
                detail=detail,
                killer_icon=kbox,
                victim_icon=vbox,
                # The tracker keys a line on where its arrow is (see module docstring).
                fingerprint=(kind, detail, side, victim_side, None, None, ax // 6, vw, "compact"),
            )
        )
    return sorted(out + captures, key=lambda e: e.box[1])

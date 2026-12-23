"""Kill feed and centre banners on the DLNS 2026 broadcast.

Where the feed is: top-left, under the prize-pool box, starting at y ~ 220 (1920x1080). Each
line is a horizontal panel that starts at the left edge of the frame:

- kill: [killer icon | KILLER NAME, assist icons, bounty] in the killer's faction colour, then
  [VICTIM NAME | victim icon] in the victim's faction colour.
- objective: same shape, the second panel carries a lane badge (G/B/Y), "GUARDIAN"/"WALKER"
  and the objective's icon; told apart from a kill by the victim icon.
- mid boss: one coloured panel (the team that *killed* it), then "MIDBOSS" in white on the
  dark background and the mid boss icon (grey with a teal gem).
- rejuvenator claimed: one coloured panel per player of the claiming team, followed by a gold
  ankh icon right after the panel.
- revived: one coloured panel, "REVIVED!" in white and the gold ankh (a Rejuvenator revive).
- urn / soul bag / rift: panel + cyan urn, panel + "STOLEN! 340 SOUL BAG", panel + "RIFT
  SECURED!" and a green ring.

Colours, not names, identify sides: amber panels are orange, sapphire panels blue. A line
lives for ~5-8 s and slides up as older lines leave, so the engine should de-duplicate by
`FeedEntry.fingerprint` (kind, factions, heroes, panel widths: stable while the line is on
screen) rather than by position.

The broadcast shows no centre-screen announcement of its own; see `read_banner`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from typing import TYPE_CHECKING, Literal

import cv2
import numpy as np

if TYPE_CHECKING:
    from dlns_live.vision.killfeed_style import FeedStyle

Box = tuple[int, int, int, int]
Kind = Literal["kill", "mid_boss", "objective", "other"]

# Region the lead should add to `LayoutProfile.extra` as "killfeed" (1920x1080 frame).
FEED_BOX: Box = (0, 200, 480, 700)
CACHE_BOX: Box = (0, 196, 480, 720)  # what the evaluation tool caches (FEED_BOX with margin)

NAME_X = (44, 150)  # columns right of the killer icon that are panel colour on every line
MIN_BAND_ROWS = 5  # solid rows a line must have
MIN_LINE_ROWS = 16
LINE_FRAC = 0.28  # share of panel colour (or glow) right of the icon on a line's rows
SOLID_FRAC = 0.5  # ... on the rows of its name band
MAX_LINE_ROWS = 60
MIN_PANEL, MAX_PANEL = 100, 330  # first panel's right end (px)
MIN_EDGE_FILL = 0.1
ICON = 40  # side of a hero icon crop
TEMPLATE_FILE = "killfeed_heroes.npz"


@dataclass(frozen=True)
class FeedEntry:
    kind: Kind
    killer_faction: str | None  # faction of the first panel (killer, claimer, reviver)
    killer_hero_id: int | None
    victim_faction: str | None
    victim_hero_id: int | None
    confidence: float
    box: Box  # frame coordinates of the whole line
    detail: str = ""  # kill | guardian/walker/objective | killed | rejuv_claimed | revived | ...
    killer_hero_conf: float = 0.0
    victim_hero_conf: float = 0.0
    killer_icon: Box | None = None  # where the hero icons were read (frame coordinates)
    victim_icon: Box | None = None
    fingerprint: tuple = field(default=(), compare=False)


@dataclass(frozen=True)
class Banner:
    kind: Literal["mid_boss", "rejuvenator", "walker", "patron", "other"]
    faction: str | None
    confidence: float


# ---------------------------------------------------------------------------- colour masks


def faction_masks(hsv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(amber, sapphire) panel masks of an HSV crop."""
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    amber = (h >= 9) & (h <= 21) & (s >= 120) & (v >= 130)
    sapphire = (h >= 95) & (h <= 120) & (s >= 90) & (v >= 110)
    return amber, sapphire


def glow_mask(hsv: np.ndarray) -> np.ndarray:
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return (h >= 78) & (h <= 100) & (s >= 50) & (v >= 150)


def _runs(flags: np.ndarray, max_gap: int = 0) -> list[tuple[int, int]]:
    """[start, end) runs of True, bridging gaps of at most `max_gap`."""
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


@dataclass
class _Line:
    y0: int
    y1: int
    faction: str
    band: tuple[int, int]  # rows (crop coords) of the solid name band
    panel_end: int  # x where the first panel ends
    victim_faction: str | None
    victim_end: int | None


def _segment(amber: np.ndarray, sapphire: np.ndarray, glow: np.ndarray | None = None):
    lines: list[_Line] = []
    x0, x1 = NAME_X
    if glow is None:
        glow = np.zeros_like(amber)
    # The urn carrier's panel glows cyan over its name: glow counts toward finding the line's
    # rows, never toward its faction.
    ga = (amber | glow)[:, x0:x1].mean(1)
    gs = (sapphire | glow)[:, x0:x1].mean(1)
    fa = np.where(amber[:, x0:x1].mean(1) >= 0.1, ga, 0.0)
    fs = np.where(sapphire[:, x0:x1].mean(1) >= 0.1, gs, 0.0)
    for name, frac, mask, other, oname in (
        ("amber", fa, amber, sapphire, "sapphire"),
        ("sapphire", fs, sapphire, amber, "amber"),
    ):
        for y0, y1 in _runs(frac >= LINE_FRAC, max_gap=2):
            if not MIN_LINE_ROWS <= y1 - y0 <= MAX_LINE_ROWS:
                continue
            solid = _runs(frac[y0:y1] >= SOLID_FRAC, max_gap=1)
            if not solid:
                continue
            b0, b1 = max(solid, key=lambda r: r[1] - r[0])
            if b1 - b0 < MIN_BAND_ROWS:
                continue
            b0, b1 = y0 + b0, y0 + b1
            # The panel's first-colour columns, contiguous from the left (small gaps bridged).
            colfrac = mask[b0:b1].mean(0)
            unionfrac = (mask | glow)[b0:b1].mean(0)
            col_runs = [r for r in _runs(unionfrac >= 0.3, max_gap=30) if r[0] <= x0 < r[1]]
            if not col_runs:
                continue
            own = np.flatnonzero(colfrac[: col_runs[0][1]] >= 0.45)
            if not len(own):
                continue
            panel_end = int(own[-1]) + 1  # glow past the last panel column is an urn icon
            if not MIN_PANEL <= panel_end <= MAX_PANEL:
                continue
            if mask[b0:b1, :x0].mean() < MIN_EDGE_FILL:
                continue  # every feed panel starts at the frame edge, around the icon
            ofrac = other[b0:b1].mean(0)
            v_runs = [
                r
                for r in _runs(ofrac >= 0.3, max_gap=30)
                if panel_end - 40 <= r[0] <= panel_end + 30 and r[1] - r[0] >= 40
            ]
            victim, vend = (oname, v_runs[0][1]) if v_runs else (None, None)
            if v_runs:
                panel_end = min(panel_end, v_runs[0][0])
            lines.append(_Line(y0, y1, name, (b0, b1), panel_end, victim, vend))
    lines.sort(key=lambda ln: ln.y0)
    return lines


# ---------------------------------------------------------------------------- single-panel tails


def _tail_features(hsv: np.ndarray, line: _Line) -> dict[str, float]:
    """Colour evidence in the dark area right of a single panel."""
    b0, b1 = line.band
    y0, y1 = max(b0 - 6, 0), min(b1 + 8, hsv.shape[0])
    x0 = line.panel_end - 16  # an urn icon can touch the panel
    x1 = min(line.panel_end + 230, hsv.shape[1])
    t = hsv[y0:y1, x0:x1].astype(np.int16)
    h, s, v = t[..., 0], t[..., 1], t[..., 2]
    gold = (h >= 22) & (h <= 34) & (s >= 140) & (v >= 170)
    cyan = (h >= 82) & (h <= 98) & (s >= 110) & (v >= 140)
    teal = (h >= 70) & (h <= 95) & (s >= 90) & (v >= 90)
    white = (s <= 50) & (v >= 190)
    red = ((h <= 6) | (h >= 170)) & (s >= 150) & (v >= 150)
    green = (h >= 40) & (h <= 70) & (s >= 100) & (v >= 120)
    lgreen = (h >= 60) & (h <= 85) & (s >= 60) & (s < 200) & (v >= 170)
    for m in (gold, teal, white, red, green, lgreen):
        m[:, :16] = False  # only the urn may overlap the panel's end

    def cols(m: np.ndarray) -> np.ndarray:
        return np.flatnonzero(m.sum(0) >= 2)

    wc, gc = cols(white), cols(gold)
    # Width of the first cluster of white text (gaps between letters bridged), so a chat
    # bubble further right does not count as part of "MIDBOSS".
    wrun = _runs(white.sum(0) >= 2, max_gap=10)
    wfirst = wrun[0] if wrun else (0, 0)
    return {
        "gold": float(gold.sum()),
        "gold_x": float(gc[0]) if len(gc) else -1.0,
        "cyan": float(cyan.sum()),
        "teal": float(teal.sum()),
        "white": float(white.sum()),
        "white_w": float(wfirst[1] - wfirst[0]),
        "white_x": float(wc[0]) if len(wc) else -1.0,
        "red": float(red.sum()),
        "lgreen": float(lgreen.sum()),
        "green": float(green.sum()),
    }


def _classify_tail(f: dict[str, float]) -> tuple[Kind, str, float]:
    if f["gold"] >= 40:
        # Ankh right after the panel: claim; after white "REVIVED!": a revive.
        if f["white_w"] >= 40 and 0 <= f["white_x"] < f["gold_x"]:
            return "other", "revived", 0.9
        return "mid_boss", "rejuv_claimed", 0.85 if f["white"] < 60 else 0.6
    if f["lgreen"] >= 80:  # the green "340" box of "STOLEN! 340 SOUL BAG"
        return "other", "soul_bag_stolen", 0.8
    # "MIDBOSS" (white, ~55 px) and the grey-teal boss icon. Checked before the urn: the
    # urn carrier's own panel glows cyan and may be the line's killer.
    if 44 <= f["white_w"] <= 62 and f["teal"] >= 8:
        return "mid_boss", "killed", 0.85
    if f["cyan"] >= 30:  # urn
        if f["white_w"] >= 40:
            return "objective", "urn_returned", 0.7
        return "other", "urn", 0.8
    if f["white_w"] >= 72:  # "RIFT SECURED!"
        return "objective", "rift_secured", 0.6
    return "other", "unknown", 0.3


# ---------------------------------------------------------------------------- hero icons


BADGE_RADIUS = (7, 13)
BADGE_VOTES = 14  # Hough accumulator threshold; 0 of 1589 kill-line frames passed (dev)


def _has_badge(crop: np.ndarray, line: _Line) -> bool:
    """A lane badge (circle, radius ~10 px) at the start of the second panel."""
    top = line.y0
    x0 = max(line.panel_end - 5, 0)
    region = crop[top : top + 40, x0 : x0 + 60]
    if region.shape[0] < 2 * BADGE_RADIUS[1] or region.shape[1] < 2 * BADGE_RADIUS[1]:
        return False
    gray = cv2.GaussianBlur(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        dp=1,
        minDist=20,
        param1=80,
        param2=BADGE_VOTES,
        minRadius=BADGE_RADIUS[0],
        maxRadius=BADGE_RADIUS[1],
    )
    return circles is not None


def killer_icon_box(line: _Line, oy: int) -> Box:
    b0 = line.band[0] + oy
    return (0, b0 - 10, ICON, b0 + ICON - 10)


def victim_icon_box(line: _Line, oy: int) -> Box | None:
    if line.victim_end is None:
        return None
    b0 = line.band[0] + oy
    return (line.victim_end - ICON, b0 - 10, line.victim_end, b0 + ICON - 10)


def icon_crop(image: np.ndarray, box: Box) -> np.ndarray | None:
    x0, y0, x1, y1 = box
    if x0 < 0 or y0 < 0 or y1 > image.shape[0] or x1 > image.shape[1]:
        return None
    return image[y0:y1, x0:x1]


def icon_vector(image: np.ndarray, box: Box) -> np.ndarray | None:
    crop = icon_crop(image, box)
    return None if crop is None else icon_descriptor(crop)


def _hog(gray: np.ndarray, cell: int = 8, bins: int = 9) -> np.ndarray:
    """Histogram of oriented gradients over a square grayscale patch (unsigned, L2)."""
    g = gray.astype(np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    mag = np.hypot(gx, gy)
    b = np.minimum(((np.arctan2(gy, gx) % np.pi) / np.pi * bins).astype(np.int64), bins - 1)
    n = g.shape[0] // cell
    rows = np.arange(n * cell) // cell
    cell_idx = rows[:, None] * n + rows[None, :]
    idx = (cell_idx * bins + b[: n * cell, : n * cell]).ravel()
    v = np.bincount(idx, mag[: n * cell, : n * cell].ravel(), n * n * bins)
    return v / (np.linalg.norm(v) + 1e-6)


def icon_descriptor(crop: np.ndarray) -> np.ndarray:
    """Shape and colour of a feed icon: HOG of the 32x32 grayscale icon, and a hue x
    saturation histogram of the pixels that are not panel colour."""
    small = cv2.resize(crop, (32, 32), interpolation=cv2.INTER_AREA)
    hog = _hog(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    amber, sapphire = faction_masks(hsv)
    fg = (~(amber | sapphire)).astype(np.uint8)
    hist = cv2.calcHist([hsv], [0, 1], fg, [12, 4], [0, 180, 0, 256]).ravel()
    hist = hist / max(float(hist.sum()), 1.0)
    return np.concatenate([hog, hist]).astype(np.float32)


OBJECTIVE_CLASSES = {-1: "guardian", -2: "walker", -3: "objective"}
HERO_MIN_P = 0.35  # hero ids below this probability are not reported
MIN_CANDIDATE_MASS = 0.05


class HeroMatcher:
    """Multinomial logistic regression over `icon_descriptor`, fitted on feed icons labelled
    from the API (`tools.eval_killfeed train`). `classes` are API hero ids; negative ids are
    non-hero icons (`OBJECTIVE_CLASSES`). A hero it never saw is reported as the closest
    one it knows, with low probability: callers should respect `min_conf`."""

    def __init__(self, mean, scale, coef, intercept, classes) -> None:
        self.mean = np.asarray(mean, np.float32)
        self.scale = np.asarray(scale, np.float32)
        self.coef = np.asarray(coef, np.float32)
        self.intercept = np.asarray(intercept, np.float32)
        self.classes = np.asarray(classes, np.int64)

    def proba(self, desc: np.ndarray) -> np.ndarray:
        z = self.coef @ ((desc - self.mean) / self.scale) + self.intercept
        z = np.exp(z - z.max())
        return z / z.sum()

    def predict(
        self,
        vec: np.ndarray | None,
        role: int = 0,
        candidates=None,
        only: Literal["any", "hero", "objective"] = "any",
    ) -> tuple[int | None, float]:
        """(class, probability), renormalised over the allowed classes: heroes only,
        objective icons only, or any. With `candidates` (hero ids that can be on this line,
        e.g. the six heroes of the line's faction) heroes are further restricted to them,
        and None is returned when they hold under `MIN_CANDIDATE_MASS` of the probability
        (the icon is probably a hero the classifier never saw). `role` is unused (kept for
        callers that distinguish killer and victim icons)."""
        if vec is None:
            return None, 0.0
        p = self.proba(vec)
        cls = self.classes
        keep = np.ones(len(cls), bool)
        if only == "hero":
            keep &= cls >= 0
        elif only == "objective":
            keep &= cls < 0
        if candidates is not None and only != "objective":
            keep &= np.isin(cls, list(candidates)) | (cls < 0)
            if float(p[keep & (cls >= 0)].sum()) < MIN_CANDIDATE_MASS:
                return None, 0.0
        if not keep.any():
            return None, 0.0
        p = np.where(keep, p, 0.0)
        p = p / float(p.sum())
        i = int(np.argmax(p))
        return int(cls[i]), float(p[i])

    def save(self, path) -> None:
        np.savez_compressed(
            path,
            mean=self.mean,
            scale=self.scale,
            coef=self.coef,
            intercept=self.intercept,
            classes=self.classes,
        )

    @classmethod
    def load(cls, path) -> HeroMatcher:
        d = np.load(path)
        return cls(d["mean"], d["scale"], d["coef"], d["intercept"], d["classes"])

    @classmethod
    def load_default(cls) -> HeroMatcher | None:
        ref = resources.files("dlns_live.vision").joinpath(TEMPLATE_FILE)
        if not ref.is_file():
            return None
        with resources.as_file(ref) as p:
            return cls.load(p)


_DEFAULT: list[HeroMatcher | None] = []


def _default_matcher() -> HeroMatcher | None:
    if not _DEFAULT:
        _DEFAULT.append(HeroMatcher.load_default())
    return _DEFAULT[0]


# ---------------------------------------------------------------------------- readers


def feed_box(layout) -> Box:
    extra = getattr(layout, "extra", None) or {}
    return extra.get("killfeed", FEED_BOX)


def read_killfeed(
    image: np.ndarray,
    layout=None,
    matcher: HeroMatcher | str | None = "default",
    heroes: dict[str, list[int]] | None = None,
    style: FeedStyle | None = None,
):
    """Entries visible on this frame, top to bottom (BGR frame at 1920x1080).

    `matcher`: the hero-icon classifier, "default" for the packaged one, None to skip hero
    reading. `heroes`: optional {faction: [hero_id x6]} of this game (draft or portrait
    reader, contract §6.1); restricts each icon to the heroes of its panel's faction.
    `style`: the broadcast's `FeedStyle`, kept by the caller across frames (one per
    broadcast). Without it each frame is read alone: compact lines if any, else this
    module's reader."""
    if isinstance(matcher, str):
        matcher = _default_matcher()
    box = feed_box(layout)
    # The compact style (week 40) is tried first: its lines are anchored on a fixed arrow
    # graphic, a panel at x 71-79 and a fixed line grid, which finals-style frames do not
    # show, while this reader's rules misfire on compact broadcasts (a claim or an objective
    # read from a kill or from scenery).
    from dlns_live.vision.killfeed_compact import read_killfeed_compact

    if style is not None and style.style == "full":
        return _read_full(image, box, matcher, heroes)
    compact = read_killfeed_compact(image, box)
    if style is None:
        return compact or _read_full(image, box, matcher, heroes)
    if style.style == "compact" or compact:
        style.observe(compact, [])
        return compact
    full = _read_full(image, box, matcher, heroes)
    if style.observe([], full) == "full":
        return full
    # Style not confirmed yet: only kills, the evidence `FeedStyle` counts (its docstring).
    return [e for e in full if e.kind == "kill"]


def _read_full(
    image: np.ndarray,
    region: Box,
    matcher: HeroMatcher | None,
    heroes: dict[str, list[int]] | None,
) -> list[FeedEntry]:
    """This module's reader (full-height panels from the frame edge) inside `region`."""
    x0, y0, x1, y1 = region
    crop = image[y0:y1, x0:x1]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    amber, sapphire = faction_masks(hsv)
    out: list[FeedEntry] = []
    for ln in _segment(amber, sapphire, glow_mask(hsv)):
        box = (x0, y0 + ln.y0, x0 + (ln.victim_end or ln.panel_end + 200), y0 + ln.y1)
        kh = kc = vh = vc = None
        kbox = killer_icon_box(ln, y0)
        vbox = victim_icon_box(ln, y0)
        if ln.victim_faction is not None:
            # Objective lines carry a round lane badge (G/B/Y) where a kill line's victim
            # name starts; no kill line on the development games showed one.
            if _has_badge(crop, ln):
                kind: Kind = "objective"
                detail, conf = "objective", 0.8
                if matcher is not None and vbox is not None:
                    oh, oc = matcher.predict(icon_vector(image, vbox), 1, only="objective")
                    detail = OBJECTIVE_CLASSES.get(oh or 0, "objective")
            else:
                kind, detail, conf = "kill", "kill", 0.9
                if matcher is not None and vbox is not None:
                    vc_set = heroes.get(ln.victim_faction) if heroes else None
                    vh, vc = matcher.predict(icon_vector(image, vbox), 1, vc_set, only="hero")
        else:
            kind, detail, conf = _classify_tail(_tail_features(hsv, ln))
        if matcher is not None:
            kc_set = heroes.get(ln.faction) if heroes else None
            kh, kc = matcher.predict(icon_vector(image, kbox), 0, kc_set, only="hero")
        hero_k = kh if (kh is not None and kh >= 0 and (kc or 0.0) >= HERO_MIN_P) else None
        hero_v = vh if (vh is not None and vh >= 0 and (vc or 0.0) >= HERO_MIN_P) else None
        fp = (
            kind,
            detail,
            ln.faction,
            ln.victim_faction,
            hero_k,
            hero_v,
            ln.panel_end // 6,
            None if ln.victim_end is None else (ln.victim_end - ln.panel_end) // 6,
        )
        out.append(
            FeedEntry(
                kind=kind,
                killer_faction=ln.faction,
                killer_hero_id=hero_k,
                victim_faction=ln.victim_faction,
                victim_hero_id=hero_v,
                confidence=conf,
                box=box,
                detail=detail,
                killer_hero_conf=float(kc or 0.0) if hero_k is not None else 0.0,
                victim_hero_conf=float(vc or 0.0) if hero_v is not None else 0.0,
                killer_icon=kbox,
                victim_icon=vbox,
                fingerprint=fp,
            )
        )
    return out


def read_banner(image: np.ndarray, layout=None) -> Banner | None:
    """Centre-screen announcements. The DLNS 2026 broadcast draws none: Mid Boss, Rejuvenator,
    walker and patron events appear only as kill-feed lines (see module docstring); the
    centre messages seen on air ("BOON RECEIVED", "Extra Slot Unlocked") belong to the
    spectated player's own HUD and say nothing about which team acted. Always None."""
    return None


# ---------------------------------------------------------------------------- de-duplication


@dataclass
class FeedEvent:
    """One feed line followed across the frames it stays on screen. Kind, detail and heroes
    are decided by confidence-weighted votes over those frames."""

    killer_faction: str | None
    victim_faction: str | None
    first_seen: float
    last_seen: float
    frames: int = 0
    kind_votes: dict[tuple[str, str], float] = field(default_factory=dict)
    # Frames per kind read: the weighted winner alone may rest on one frame (one kill frame
    # and one objective frame vote "kill"; Codex week40 r1 #11).
    kind_frames: dict[str, int] = field(default_factory=dict)
    killer_votes: dict[int, float] = field(default_factory=dict)
    victim_votes: dict[int, float] = field(default_factory=dict)
    widths: tuple[int, int | None] = (0, None)
    y0: int = 0
    entries: list[tuple[float, FeedEntry]] = field(default_factory=list)
    compact: bool = False  # a line of the compact style (`killfeed_compact.py`)
    # Deaths this event has witnessed, set by the engine. Kept on the event, not keyed by
    # id(), which Python reuses after an event is freed (Codex week40 r1 #1).
    witnessed: int = 0
    # The event's own line (its start time) has been given to a death; further uses are the
    # capacity its time on screen suggests, and keep their death's own time (Codex week-52
    # r3 #1). A revive took it: no ordinary death may use any of its capacity.
    fresh_used: bool = False
    revive_used: bool = False

    @staticmethod
    def _top(votes: dict):
        return max(votes, key=votes.__getitem__, default=None)

    @property
    def kind(self) -> str:
        top = self._top(self.kind_votes)
        return top[0] if top else "other"

    @property
    def detail(self) -> str:
        top = self._top(self.kind_votes)
        return top[1] if top else ""

    def confirmed(self, kind: str, min_frames: int) -> bool:
        """The line won the vote as `kind` and was read as `kind` on `min_frames` frames."""
        return self.kind == kind and self.kind_frames.get(kind, 0) >= min_frames

    @property
    def killer_hero_id(self) -> int | None:
        return self._top(self.killer_votes)

    @property
    def victim_hero_id(self) -> int | None:
        return self._top(self.victim_votes)


def _widths(e: FeedEntry) -> tuple[int, int | None]:
    return e.fingerprint[6], e.fingerprint[7]


def is_compact(e: FeedEntry) -> bool:
    return len(e.fingerprint) > 8 and e.fingerprint[8] == "compact"


class FeedTracker:
    """Turns per-frame entries into events. A line matches an open event with the same
    factions and first-panel width (±`width_tol` units of 6 px; the victim panel's end is
    too unsteady under its icon to use) whose last position is not above
    it by more than a few pixels (lines only slide up). An event closes after `ttl_s` unseen.
    Kind is not part of the match: a frame that misreads it votes, it does not split."""

    def __init__(
        self,
        ttl_s: float = 3.0,
        width_tol: int = 2,
        keep_entries: bool = False,
    ):
        self.ttl_s = ttl_s
        self.width_tol = width_tol
        self.keep_entries = keep_entries
        self.open: list[FeedEvent] = []
        self.closed: list[FeedEvent] = []

    def _match(self, e: FeedEntry, used: set[int]) -> FeedEvent | None:
        w = _widths(e)
        best = None
        for i, ev in enumerate(self.open):
            if i in used:
                continue
            if (ev.killer_faction, ev.victim_faction) != (e.killer_faction, e.victim_faction):
                continue
            if abs(ev.widths[0] - w[0]) > self.width_tol:
                continue
            if e.box[1] > ev.y0 + 12:
                continue  # a line never moves down
            d = ev.y0 - e.box[1]
            if best is None or d < best[0]:
                best = (d, i)
        if best is None:
            return None
        used.add(best[1])
        return self.open[best[1]]

    def update(self, t: float, entries: list[FeedEntry]) -> list[FeedEvent]:
        """Feed one frame; returns the events that started on it."""
        still = []
        for ev in self.open:
            (still if t - ev.last_seen <= self.ttl_s else self.closed).append(ev)
        self.open = still
        used: set[int] = set()
        new: list[FeedEvent] = []
        for e in entries:
            ev = self._match(e, used)
            if ev is None:
                ev = FeedEvent(
                    e.killer_faction,
                    e.victim_faction,
                    t,
                    t,
                    widths=_widths(e),
                    compact=is_compact(e),
                )
                self.open.append(ev)
                used.add(len(self.open) - 1)
                new.append(ev)
            ev.last_seen = t
            ev.frames += 1
            ev.y0 = e.box[1]
            key = (e.kind, e.detail)
            ev.kind_votes[key] = ev.kind_votes.get(key, 0.0) + e.confidence
            ev.kind_frames[e.kind] = ev.kind_frames.get(e.kind, 0) + 1
            if e.killer_hero_id is not None:
                k = e.killer_hero_id
                ev.killer_votes[k] = ev.killer_votes.get(k, 0.0) + e.killer_hero_conf
            if e.victim_hero_id is not None:
                k = e.victim_hero_id
                ev.victim_votes[k] = ev.victim_votes.get(k, 0.0) + e.victim_hero_conf
            if self.keep_entries:
                ev.entries.append((t, e))
        return new

    def finish(self) -> list[FeedEvent]:
        self.closed.extend(self.open)
        self.open = []
        return sorted(self.closed, key=lambda ev: ev.first_seen)

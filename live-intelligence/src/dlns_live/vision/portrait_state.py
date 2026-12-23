"""Per-portrait state from the broadcast top bar: hero identity, respawn countdown, and the
Rejuvenator credits of each side (contract §6.3).

    read_portrait_state(image, layout) -> {screen: [PortraitState] * 6}

`image` is a BGR frame scaled to the 1920x1080 reference (as for `vision.hud.read_hud`).
Nothing is kept between frames; aggregation over time (a hero does not change within a game,
a countdown falls by one per second) is the engine's job.

Three readers, all plain numpy + OpenCV at run time (weights in `portrait_state_model.npz`,
fitted by `dlns_live.tools.train_portraits`):

1. Hero: a multinomial logistic regression over a masked portrait crop (gradient-orientation
   histograms of the contrast-normalised grey image, a coarse a/b colour layout and a grey
   thumbnail). The fill bar beside each portrait and the game world outside the disc are
   masked out. Dead portraits (greyed, countdown on top) are in the training data and in an
   augmentation, so the same model reads them. Only heroes seen in training are known; a
   portrait whose best probability is below `HERO_MIN_CONF`, or which lies farther than
   `HERO_MAX_DIST` from that hero's training centroid, gets `hero_id = None`.
2. Respawn: the red countdown on a dead portrait. Red connected components at the place and
   size of the digits are classified one by one (10 digits plus a "not a digit" class for
   red hero art and the CRITICAL glow); a number is returned only if every component is a
   digit with probability >= `DIGIT_MIN_CONF`.
3. Rejuvenator: on these broadcasts the Rejuvenator does not tint the portraits. A team that
   claims crystals gets one yellow winged icon per credit (one to three) under its team
   souls box, for about three minutes or until the credit revives someone
   (docs/readers/portraits.md).
   The icons are counted; `rejuv` is True on all six portraits of a side holding at least
   one credit. `read_rejuv_credits` gives the count.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources

import cv2
import numpy as np

from dlns_live.vision.layout import Box, LayoutProfile

SCREENS = ("left", "right")
MODEL_FILE = "portrait_state_model.npz"

HERO_MIN_CONF = 0.7  # below this the hero is reported as None (unknown or unsure)
# A portrait farther than this from the chosen hero's training centroid (RMS over the
# standardised features) is reported as None: a hero absent from training otherwise tends
# to be taken, confidently, for the known hero it resembles most.
HERO_MAX_DIST = 1.2
DIGIT_MIN_CONF = 0.8  # every digit of a countdown must reach this
JUNK = 10  # digit-classifier class for a red shape that is not a digit

# Portrait crop geometry (pixels of the 80x86 crop `layout.portrait_box` gives at 1080p).
PORTRAIT_SIZE = (80, 86)  # w, h
DISC_CENTRE = (40, 50)  # x, y
DISC_RADIUS = 37
# Fill bar drawn beside the disc: on its left for the left team, its right for the right.
BAR_X = {"left": (3, 20), "right": (60, 77)}
# Countdown digits: 20-23 px tall, tops at rows 44-47, centred on the disc.
DIGIT_BAND = (28, 74, 10, 72)  # y0, y1, x0, x1 searched for red components
DIGIT_TOP = (35, 49)  # 44-46 on the finals feed, 37-38 on week 40 (dzTBAt8Ec7c): fitted there
DIGIT_H = (18, 25)
DIGIT_W = (3, 22)
DIGIT_MIN_AREA = 30
GLYPH_CANVAS = (20, 24)  # w, h; one digit scaled to 22 px high, centred
GLYPH_GRID = (10, 12)

# Rejuvenator credit icons, frame coordinates at 1080p (DLNS 2026 layout), measured on the
# NA finals (kSoLtekXbKk): the icons sit just under each team souls box. A layout may give
# its own boxes as `extra["rejuv_left"]` / `extra["rejuv_right"]`.
REJUV_BOXES: dict[str, dict[str, Box]] = {
    "dlns_2026": {"left": (848, 144, 934, 190), "right": (986, 144, 1072, 190)},
}
# Icon centres seen in the box (x, y), for one to three credits; the right side's two- and
# one-icon positions were never seen in development, so mirrored positions are allowed too.
ICON_CENTRES = {
    "left": [(19, 18), (42, 30), (63, 18), (30, 30), (52, 18), (42, 22)],
    "right": [(19, 18), (39, 30), (57, 18), (27, 30), (49, 30), (27, 18), (49, 18), (38, 22)],
}
ICON_TOL = 6
ICON_W = (10, 28)
ICON_H = (10, 23)
ICON_AREA = (60, 240)
ICON_FILL = (0.22, 0.75)
STRAY_YELLOW_MAX = 250  # more yellow than this outside icons: the box is not readable


@dataclass(frozen=True)
class PortraitState:
    hero_id: int | None
    hero_conf: float
    respawn_s: int | None
    respawn_conf: float
    rejuv: bool | None
    rejuv_conf: float
    # A status effect's yellow bar drawn across the portrait: under it the dead/alive classifier
    # and the countdown can fail (docs/reports/alive-accuracy.md, status badge).
    badge: bool = False


# ---------------------------------------------------------------- status badge

BADGE_HUE = (22, 34)  # OpenCV hue of the badge yellow; the countdown digits are red (< 10)
BADGE_MIN_SAT = 150
BADGE_MIN_VAL = 180
BADGE_MIN_SHARE = 0.08  # badged portraits measure 0.150-0.158 of the box, clean ones 0.000


def badge_share(crop: np.ndarray) -> float:
    """Share of a BGR portrait crop's pixels in the status badge's yellow."""
    if crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    mask = (
        (hsv[..., 0] >= BADGE_HUE[0])
        & (hsv[..., 0] <= BADGE_HUE[1])
        & (hsv[..., 1] >= BADGE_MIN_SAT)
        & (hsv[..., 2] >= BADGE_MIN_VAL)
    )
    return float(mask.mean())


def has_badge(crop: np.ndarray) -> bool:
    return badge_share(crop) >= BADGE_MIN_SHARE


# ---------------------------------------------------------------- hero identity


def _disc_mask(screen: str) -> np.ndarray:
    w, h = PORTRAIT_SIZE
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = DISC_CENTRE
    m = (yy - cy) ** 2 + (xx - cx) ** 2 <= DISC_RADIUS**2
    m |= (yy < 22) & (xx > 8) & (xx < 72)  # heads and hats rise above the disc
    x0, x1 = BAR_X[screen]
    m &= ~((xx >= x0) & (xx < x1) & (yy > 15))
    return m


_MASKS = {s: _disc_mask(s) for s in SCREENS}


def hero_features(crop: np.ndarray, screen: str) -> np.ndarray:
    """Feature vector of one 80x86 BGR portrait crop."""
    return hero_features_batch([crop], [screen])[0]


def _area_matrix(src: int, dst: int) -> np.ndarray:
    """Rows of pixel-area weights: `R @ x` is cv2.INTER_AREA downscaling along one axis."""
    r = np.zeros((dst, src), np.float32)
    step = src / dst
    for i in range(dst):
        a, b = i * step, (i + 1) * step
        for j in range(int(np.floor(a)), int(np.ceil(b))):
            r[i, j] = min(b, j + 1) - max(a, j)
    return r / step


_HOG_CELL, _HOG_BINS, _HOG_SIZE = 8, 9, 48
_NC = _HOG_SIZE // _HOG_CELL
_yy, _xx = np.mgrid[0:_HOG_SIZE, 0:_HOG_SIZE]
_CELL_INDEX = ((_yy // _HOG_CELL) * _NC + _xx // _HOG_CELL) * _HOG_BINS
_W, _H = PORTRAIT_SIZE
_AREA = {k: (_area_matrix(_H, k), _area_matrix(_W, k)) for k in (_HOG_SIZE, 10, 8)}


def _shrink(x: np.ndarray, size: int) -> np.ndarray:
    """(n, 86, 80) or (n, 86, 80, c) uint8-valued -> (n, size, size[, c]), rounded like
    cv2.resize(INTER_AREA) on uint8 (one batched product instead of a call per crop)."""
    ry, rx = _AREA[size]
    if x.ndim == 3:
        out = ry @ x.astype(np.float32) @ rx.T
    else:
        chw = x.astype(np.float32).transpose(0, 3, 1, 2)  # (n, c, h, w)
        out = (ry @ chw @ rx.T).transpose(0, 2, 3, 1)
    return np.round(out)


def hero_features_batch(crops: list[np.ndarray], screens: list[str]) -> np.ndarray:
    """Hero feature vectors of many 80x86 BGR portrait crops (one row per crop):
    gradient-orientation histograms of the masked, contrast-normalised grey portrait at
    48x48 (8 px cells, 9 bins), its a/b colour at 8x8 and a 10x10 grey thumbnail."""
    n = len(crops)
    fixed = [
        c if c.shape[:2] == (_H, _W) else cv2.resize(c, PORTRAIT_SIZE, interpolation=cv2.INTER_AREA)
        for c in crops
    ]
    stack = np.ascontiguousarray(np.concatenate(fixed, axis=0))
    gray = cv2.cvtColor(stack, cv2.COLOR_BGR2GRAY).astype(np.float32).reshape(n, _H, _W)
    lab = cv2.cvtColor(stack, cv2.COLOR_BGR2LAB).reshape(n, _H, _W, 3)
    m = np.stack([_MASKS[s] for s in screens])
    cnt = m.sum((1, 2))
    mu = (gray * m).sum((1, 2)) / cnt
    sd = np.sqrt((((gray - mu[:, None, None]) ** 2) * m).sum((1, 2)) / cnt) + 1e-3
    norm = (gray - mu[:, None, None]) / sd[:, None, None] * 40 + 128
    g8 = np.where(m, norm, 128).clip(0, 255).astype(np.uint8)
    small = _shrink(g8, _HOG_SIZE)
    # Central differences with reflected borders, as cv2.Sobel(ksize=1) computes them.
    px = np.pad(small, ((0, 0), (0, 0), (1, 1)), mode="reflect")
    py = np.pad(small, ((0, 0), (1, 1), (0, 0)), mode="reflect")
    gx = px[:, :, 2:] - px[:, :, :-2]
    gy = py[:, 2:, :] - py[:, :-2, :]
    mag = np.sqrt(gx * gx + gy * gy)
    b = np.minimum(
        ((np.arctan2(gy, gx) % np.pi) / np.pi * _HOG_BINS).astype(np.int64), _HOG_BINS - 1
    )
    per = _NC * _NC * _HOG_BINS
    idx = _CELL_INDEX[None] + b + (np.arange(n) * per)[:, None, None]
    cells = np.bincount(idx.ravel(), mag.ravel(), minlength=n * per).reshape(n, _NC * _NC, -1)
    cells /= np.sqrt((cells * cells).sum(2, keepdims=True)) + 1e-3 * _HOG_CELL * _HOG_CELL
    lab = np.where(m[..., None], lab, 128).astype(np.uint8)
    ab = _shrink(lab, 8)[..., 1:].reshape(n, -1)
    thumb = _shrink(g8, 10).reshape(n, -1) / 255
    feats = np.concatenate([cells.reshape(n, -1), (ab - 128) / 30, thumb], axis=1)
    return feats.astype(np.float32)


# ---------------------------------------------------------------- respawn countdown


def red_mask(crop: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return (((h <= 10) | (h >= 170)) & (s >= 110) & (v >= 120)).astype(np.uint8)


def red_masks(crops: list[np.ndarray]) -> list[np.ndarray]:
    """`red_mask` of each crop, with one colour conversion when the crops share a shape."""
    if len({c.shape for c in crops}) != 1:
        return [red_mask(c) for c in crops]
    h = crops[0].shape[0]
    stacked = red_mask(np.ascontiguousarray(np.concatenate(crops, axis=0)))
    return [stacked[i * h : (i + 1) * h] for i in range(len(crops))]


Component = tuple[int, int, int, int, int]  # x, y, w, h, area in crop pixels


def digit_components(crop: np.ndarray, mask: np.ndarray | None = None) -> list[Component]:
    """Red blobs with the size and place of countdown digits, left to right. Empty when
    nothing fits or the blobs do not form a centred group of one to three."""
    y0, y1, x0, x1 = DIGIT_BAND
    m = np.ascontiguousarray((red_mask(crop) if mask is None else mask)[y0:y1, x0:x1])
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    out: list[Component] = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in stats[i])
        if not (DIGIT_TOP[0] <= y + y0 <= DIGIT_TOP[1] and DIGIT_H[0] <= h <= DIGIT_H[1]):
            continue
        if DIGIT_W[1] < w <= 2 * DIGIT_W[1]:
            # Two digits blurred together: cut at the thinnest column of the middle part.
            blob = (labels[y : y + h, x : x + w] == i).astype(np.uint8)
            cols = blob.sum(0)
            lo, hi = int(w * 0.3), int(w * 0.7) + 1
            cut = lo + int(np.argmin(cols[lo:hi]))
            parts = [(0, blob[:, :cut]), (cut, blob[:, cut:])]
        else:
            parts = [(0, (labels[y : y + h, x : x + w] == i).astype(np.uint8))]
        for dx, part in parts:
            ys, xs = np.nonzero(part)
            if len(xs) == 0:
                continue
            px, py = x + dx + int(xs.min()), y + int(ys.min())
            pw, ph = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
            pa = len(xs)
            if (
                DIGIT_TOP[0] <= py + y0 <= DIGIT_TOP[1]
                and DIGIT_H[0] <= ph <= DIGIT_H[1]
                and DIGIT_W[0] <= pw <= DIGIT_W[1]
                and pa >= DIGIT_MIN_AREA
            ):
                out.append((px + x0, py + y0, pw, ph, pa))
    out.sort()
    if not out or len(out) > 3:
        return []
    centre = (out[0][0] + out[-1][0] + out[-1][2]) / 2
    if not 28 <= centre <= 56:
        return []
    return out


def glyph_features(crop: np.ndarray, comp: Component, mask: np.ndarray | None = None):
    """One digit's red mask scaled to 22 px high on a fixed canvas, plus width and area."""
    x, y, w, h, a = comp
    m = red_mask(crop) if mask is None else mask
    patch = m[y : y + h, x : x + w].astype(np.float32)
    cw, ch = GLYPH_CANVAS
    if h != 22:
        patch = cv2.resize(patch, (max(1, round(w * 22 / h)), 22))
    patch = patch[:, :cw]
    canvas = np.zeros((ch, cw), np.float32)
    o = (cw - patch.shape[1]) // 2
    canvas[1:23, o : o + patch.shape[1]] = patch
    small = cv2.resize(canvas, GLYPH_GRID, interpolation=cv2.INTER_AREA).ravel()
    return np.concatenate([small, [w / 20, a / 300]]).astype(np.float32)


# ---------------------------------------------------------------- Rejuvenator credits


def rejuv_box(layout: LayoutProfile, screen: str) -> Box | None:
    box = layout.extra.get(f"rejuv_{screen}")
    if box is not None:
        return box
    return REJUV_BOXES.get(layout.name, {}).get(screen)


def yellow_mask(crop: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h >= 18) & (h <= 38) & (s >= 110) & (v >= 140)).astype(np.uint8)


def count_rejuv_icons(crop: np.ndarray, screen: str) -> tuple[int | None, float]:
    """(credits shown 0-3 or None when unreadable, confidence) for one icon box crop."""
    m = yellow_mask(crop)
    n, _, stats, cents = cv2.connectedComponentsWithStats(m, connectivity=8)
    icons = 0
    icon_area = stray = 0
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in stats[i])
        if a < 25:
            continue
        cx, cy = x + w / 2, y + h / 2
        shaped = (
            ICON_W[0] <= w <= ICON_W[1]
            and ICON_H[0] <= h <= ICON_H[1]
            and ICON_AREA[0] <= a <= ICON_AREA[1]
            and ICON_FILL[0] <= a / (w * h) <= ICON_FILL[1]
        )
        placed = any(abs(cx - px) <= ICON_TOL and abs(cy - py) <= ICON_TOL
                     for px, py in ICON_CENTRES[screen])  # fmt: skip
        if shaped and placed:
            icons += 1
            icon_area += a
        else:
            stray += a
    if stray > STRAY_YELLOW_MAX and icons == 0:
        return None, 0.0  # a yellow scene behind the box: absence cannot be told
    conf = (icon_area + 1) / (icon_area + stray + 1) if icons else 1 - min(stray, 250) / 500
    return min(icons, 3), round(float(conf), 4)


# ---------------------------------------------------------------- model and entry points


class PortraitModel:
    """Weights of the hero and digit classifiers (numpy only at run time)."""

    def __init__(self, arrays: dict[str, np.ndarray]) -> None:
        self.hero_mean = arrays["hero_mean"].astype(np.float32)
        self.hero_scale = arrays["hero_scale"].astype(np.float32)
        self.hero_coef = arrays["hero_coef"].astype(np.float32)
        self.hero_intercept = arrays["hero_intercept"].astype(np.float32)
        self.hero_classes = arrays["hero_classes"].astype(np.int64)
        self.hero_centroids = arrays["hero_centroids"].astype(np.float32)
        self.digit_coef = arrays["digit_coef"].astype(np.float32)
        self.digit_intercept = arrays["digit_intercept"].astype(np.float32)
        if self.hero_coef.shape[1] != self.hero_mean.shape[0]:
            raise ValueError("hero weights and feature scaling disagree")
        if self.digit_coef.shape[0] != JUNK + 1:
            raise ValueError("digit classifier must have 11 classes")

    @staticmethod
    def _softmax(z: np.ndarray) -> np.ndarray:
        z = z - z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)

    def hero_proba(self, feats: np.ndarray) -> np.ndarray:
        x = (feats - self.hero_mean) / self.hero_scale
        return self._softmax(x @ self.hero_coef.T + self.hero_intercept)

    def hero_scores(self, feats: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(index of the best class, its probability, RMS distance to its centroid)."""
        x = (feats - self.hero_mean) / self.hero_scale
        p = self._softmax(x @ self.hero_coef.T + self.hero_intercept)
        best = p.argmax(1)
        diff = x - self.hero_centroids[best]
        dist = np.sqrt((diff * diff).mean(1))
        return best, p[np.arange(len(best)), best], dist

    def digit_proba(self, feats: np.ndarray) -> np.ndarray:
        return self._softmax(feats @ self.digit_coef.T + self.digit_intercept)

    def read_hero(self, feats: np.ndarray) -> list[tuple[int | None, float]]:
        """(hero_id or None, probability of the best known hero) per portrait."""
        best, conf, dist = self.hero_scores(feats)
        out = []
        for j, c, d in zip(best, conf, dist, strict=True):
            ok = c >= HERO_MIN_CONF and d <= HERO_MAX_DIST
            out.append((int(self.hero_classes[j]) if ok else None, round(float(c), 4)))
        return out

    def read_respawn(
        self, crop: np.ndarray, mask: np.ndarray | None = None
    ) -> tuple[int | None, float]:
        """(seconds or None, confidence). None with confidence 1.0: no red shape where the
        digits go; None with a lower confidence: red shapes the classifier rejected (the
        confidence is then its probability that they are not digits)."""
        mask = red_mask(crop) if mask is None else mask
        comps = digit_components(crop, mask)
        if not comps:
            return None, 1.0
        feats = np.array([glyph_features(crop, c, mask) for c in comps])
        p = self.digit_proba(feats)
        best = p.argmax(1)
        if (best == JUNK).any():
            return None, round(float(p[:, JUNK].max()), 4)
        conf = float(p[np.arange(len(best)), best].min())
        if conf < DIGIT_MIN_CONF:
            return None, round(1 - conf, 4)
        value = int("".join(str(int(d)) for d in best))
        return value, round(conf, 4)

    def save(self, path) -> None:
        np.savez_compressed(
            path,
            hero_mean=self.hero_mean,
            hero_scale=self.hero_scale,
            hero_coef=self.hero_coef,
            hero_intercept=self.hero_intercept,
            hero_classes=self.hero_classes,
            hero_centroids=self.hero_centroids,
            digit_coef=self.digit_coef,
            digit_intercept=self.digit_intercept,
        )

    @classmethod
    def load(cls, path) -> PortraitModel:
        with np.load(path) as z:
            return cls({k: z[k] for k in z.files})

    @classmethod
    def load_default(cls) -> PortraitModel:
        path = resources.files("dlns_live.vision").joinpath(MODEL_FILE)
        with path.open("rb") as fh, np.load(fh) as z:
            return cls({k: z[k] for k in z.files})


_DEFAULT: PortraitModel | None = None


def _default_model() -> PortraitModel:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = PortraitModel.load_default()
    return _DEFAULT


def read_rejuv_credits(image: np.ndarray, layout: LayoutProfile) -> dict:
    """{screen: (credits 0-3 or None, confidence)}; None also when the layout has no box."""
    out: dict[str, tuple[int | None, float]] = {}
    for screen in SCREENS:
        box = rejuv_box(layout, screen)
        if box is None:
            out[screen] = (None, 0.0)
            continue
        x0, y0, x1, y1 = box
        out[screen] = count_rejuv_icons(image[y0:y1, x0:x1], screen)
    return out


def read_portrait_state(
    image: np.ndarray, layout: LayoutProfile, model: PortraitModel | None = None
) -> dict[str, list[PortraitState]]:
    """The state of the twelve portraits, by screen side, in slot order."""
    model = model or _default_model()
    crops: list[np.ndarray] = []
    screens: list[str] = []
    for screen in SCREENS:
        for slot in range(6):
            x0, y0, x1, y1 = layout.portrait_box(screen, slot)
            crops.append(image[y0:y1, x0:x1])
            screens.append(screen)
    heroes = model.read_hero(hero_features_batch(crops, screens))
    masks = red_masks(crops)
    credits = read_rejuv_credits(image, layout)
    out: dict[str, list[PortraitState]] = {}
    for si, screen in enumerate(SCREENS):
        count, rconf = credits[screen]
        rejuv = None if count is None else count > 0
        states = []
        for slot in range(6):
            k = si * 6 + slot
            respawn, sconf = model.read_respawn(crops[k], masks[k])
            hero, hconf = heroes[k]
            states.append(
                PortraitState(hero, hconf, respawn, sconf, rejuv, rconf, has_badge(crops[k]))
            )
        out[screen] = states
    return out

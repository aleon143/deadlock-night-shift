"""Portable glyph reader for the numeric HUD fields (clock, team souls, player souls).

Replaces per-frame Apple Vision OCR for the fields that are digits in a fixed HUD font. The
pipeline is plain numpy + OpenCV, with no state between frames:

1. `field_ink`: find the flat plate behind the text (columns whose margin rows match the
   plate colour), pick the text polarity from the data (dark on gold, white on blue, dark on
   the teal highlight, white on the dark clock box) and scale the text to an "ink" map in 0..1.
2. `split_pieces`: over-segment the text band along columns (the bold digits touch at 1080p,
   so every cut is only a candidate) and render every union of consecutive pieces on a
   fixed canvas.
3. A small MLP (weights in `glyph_model.npz`, trained by `dlns_live.tools.train_glyph`)
   scores every candidate as a digit, `.`, `:`, the small `k` suffix, or junk; `search`
   picks the most probable segmentation that has the shape the field allows.
4. `decode`: the shapes are `m:ss`, `38k`, `8.1k`, `600`; a field that fits none is
   rejected. Confidence is the smallest probability on the chosen path, so one threshold
   trades coverage for precision.

Rejecting is preferred over guessing: an unreadable crop returns `EMPTY`.
See docs/glyph-reader.md for the measured accuracy, coverage and latency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import resources

import cv2
import numpy as np

from dlns_live.vision.reader import EMPTY, Reading

CLASSES = "0123456789.:k?"  # "k": the suffix or edge noise; "?": not one whole glyph
CANVAS_H = 16
CANVAS_W = 14
N_GEOM = 4
N_FEATURES = CANVAS_H * CANVAS_W + N_GEOM
MODEL_FILE = "glyph_model.npz"


@dataclass(frozen=True)
class FieldSpec:
    """Geometry of one kind of field, in crop pixels at 1080p."""

    band: tuple[int, int]  # nominal rows of the digits (top, bottom exclusive)
    pattern: re.Pattern[str]  # allowed glyph string once trailing `k` glyphs are collapsed
    min_plate_w: int  # narrowest believable plate, in columns


SPECS: dict[str, FieldSpec] = {
    "clock": FieldSpec((11, 20), re.compile(r"^\d{1,3}:\d\d$"), 40),
    "team_souls": FieldSpec((10, 24), re.compile(r"^\d{1,3}k?$"), 30),
    "player_souls": FieldSpec((9, 18), re.compile(r"^(\d{3}|\d\.\dk?|\d\dk?)$"), 24),
}

MIN_CONTRAST = 36.0  # grey levels between plate and text below which a field is rejected
PLATE_TOL = 22.0  # grey levels a margin pixel may differ from the plate colour
INK_ON = 0.45  # ink level that counts as text when splitting columns
UPSCALE = 3  # columns are split on an upscaled ink map: glyph gaps are about one pixel wide
VALLEY = 0.8  # a column-mass minimum this far below both neighbours is a candidate cut
MAX_PIECES = 16  # more pieces than this is not a number
MAX_MERGE = 4  # a glyph is at most this many consecutive pieces
MAX_GLYPH_W = 1.1  # ... and at most this wide, as a fraction of the band height
SLANT = 2 * UPSCALE  # columns of overhang handed over at a slanted cut
JUNK = len(CLASSES) - 1


@dataclass
class FieldInk:
    ink: np.ndarray  # float32 rows x columns of the plate region, 0 = plate, 1 = text
    x_offset: int  # crop column of ink[:, 0]
    band: tuple[int, int]  # rows of the digits inside the crop
    contrast: float  # grey levels between plate and text


def spec_for(kind: str | None) -> FieldSpec | None:
    return SPECS.get((kind or "").split(":", 1)[0])


def field_ink(crop: np.ndarray, spec: FieldSpec) -> FieldInk | None:
    """Locate the plate and return the text as ink, or None when there is no readable plate."""
    if crop.ndim == 3:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    else:
        gray = crop.astype(np.float32)
    h, w = gray.shape
    top, bottom = spec.band
    if h < bottom + 3 or top < 4:
        return None
    above = gray[top - 4 : top - 1]
    below = gray[bottom + 1 : min(h, bottom + 5)]
    margin = np.concatenate([above, below], axis=0)
    centre = slice(w // 2 - w // 6, w // 2 + w // 6)
    bg = float(np.median(margin[:, centre]))
    # A column belongs to the plate when its margin pixels have the plate colour.
    on_plate = np.abs(np.median(margin, axis=0) - bg) < PLATE_TOL
    best = (0, 0)
    start = None
    for x in range(w + 1):
        if x < w and on_plate[x]:
            if start is None:
                start = x
        elif start is not None:
            if x - start > best[1] - best[0]:
                best = (start, x)
            start = None
    x0, x1 = best
    if x1 - x0 < spec.min_plate_w:
        return None
    region = gray[:, x0:x1] - bg
    text = region[top - 1 : bottom + 1]
    bright = float(np.percentile(text, 97))
    dark = float(-np.percentile(text, 3))
    sign, contrast = (1.0, bright) if bright >= dark else (-1.0, dark)
    if contrast < MIN_CONTRAST:
        return None
    # The strongest pixels define full ink; the 97th percentile alone would let a field
    # with little text (a lone "5k") saturate on its anti-aliased edges.
    strong = sign * text
    level = float(np.mean(np.sort(strong, axis=None)[-12:]))
    ink = np.clip(sign * region / max(level, 1.0), 0.0, 1.0)
    return FieldInk(ink.astype(np.float32), x0, (top, bottom), contrast)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Half-open [start, end) runs of True in a 1-D mask."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], mask, [False]]).astype(np.int8)))
    return [(int(edges[k]), int(edges[k + 1])) for k in range(0, len(edges), 2)]


@dataclass
class Pieces:
    """A field over-segmented along columns. Glyphs are unions of consecutive pieces: the
    bold HUD digits touch at 1080p, so cuts are only candidates and the classifier chooses."""

    big: np.ndarray  # the text band, upscaled
    bounds: list[tuple[int, int]]  # column range of each piece in `big`
    runs: list[int]  # index of the unbroken ink run each piece belongs to
    spans: list[tuple[int, int]]  # candidate glyphs as piece ranges [i, j)
    features: np.ndarray  # one row of N_FEATURES per span
    x_scale: float  # crop columns per `big` column
    x_offset: float


def split_pieces(field: FieldInk) -> Pieces | None:
    top, bottom = field.band
    rows = field.ink[top - 1 : bottom + 1]
    big = cv2.resize(rows, None, fx=UPSCALE, fy=UPSCALE, interpolation=cv2.INTER_CUBIC)
    band_h = big.shape[0]
    column_max = big.max(axis=0)
    kernel = np.ones(3, dtype=np.float32) / 3.0
    clipped = np.clip(big, 0.0, 1.0)
    # Two profiles: the whole band, and its lowest third, where a decimal point that touches
    # the foot of the next digit ("3.1k") still shows a valley.
    profiles = [
        np.convolve(clipped.sum(axis=0), kernel, mode="same"),
        np.convolve(clipped[-(band_h // 3) :].sum(axis=0), kernel, mode="same"),
    ]
    bounds: list[tuple[int, int]] = []
    runs: list[int] = []
    slanted: set[int] = set()
    upper = int(band_h * 0.6)
    for a, b in _runs(column_max > INK_ON):
        if b - a < 2:
            continue  # a single upscaled column is compression noise
        # Inside a run, cut at local minima of the column mass that are clearly lower than
        # the mass on both sides (the valley where two glyphs touch).
        found: set[int] = set()
        for smooth in profiles:
            seg = smooth[a:b]
            for x in range(2, b - a - 2):
                v = seg[x]
                if v <= seg[x - 1] and v < seg[x + 1]:
                    left = seg[max(0, x - 2 * UPSCALE) : x].max()
                    right = seg[x + 1 : x + 1 + 2 * UPSCALE].max()
                    if v < VALLEY * min(left, right):
                        found.add(a + x)
        cuts = [a]
        for x in sorted(found):
            if x - cuts[-1] >= UPSCALE and b - x >= 2:
                cuts.append(x)
        cuts.append(b)
        # A decimal point sits under the flag of a following "1" or "7": the glyphs overlap
        # in columns. Where the piece left of a cut has ink only low down, apart from its
        # last columns, the cut is slanted: those columns' upper rows go to the right glyph.
        for prev, x in zip(cuts[:-2], cuts[1:-1], strict=True):
            if not SLANT + 2 <= x - prev <= 5 * UPSCALE:
                continue  # not the width of a point
            if not (big[:upper, prev : x - SLANT] > INK_ON).any():
                slanted.add(x)
        bounds.extend(zip(cuts[:-1], cuts[1:], strict=True))
        runs.extend([runs[-1] + 1 if runs else 0] * (len(cuts) - 1))
    if not 1 <= len(bounds) <= MAX_PIECES:
        return None
    spans: list[tuple[int, int]] = []
    feats: list[np.ndarray] = []
    scale = CANVAS_H / band_h
    for i in range(len(bounds)):
        for j in range(i + 1, min(len(bounds), i + MAX_MERGE) + 1):
            a, b = bounds[i][0], bounds[j - 1][1]
            if j - i > 1 and b - a > MAX_GLYPH_W * band_h:
                break
            cell = big[:, a:b]
            if a in slanted or b in slanted:
                lead = min(SLANT, a) if a in slanted else 0
                cell = big[:, a - lead : b].copy()
                if lead:
                    cell[upper:, :lead] = 0.0
                if b in slanted:
                    cell[:upper, -SLANT:] = 0.0
            on = np.flatnonzero(cell.max(axis=1) > INK_ON)
            y_top, y_bottom = (int(on[0]), int(on[-1]) + 1) if len(on) else (0, band_h)
            cw = max(1, min(CANVAS_W, round(cell.shape[1] * scale)))
            small = cv2.resize(cell, (cw, CANVAS_H), interpolation=cv2.INTER_AREA)
            canvas = np.zeros((CANVAS_H, CANVAS_W), dtype=np.float32)
            left_pad = (CANVAS_W - cw) // 2
            canvas[:, left_pad : left_pad + cw] = np.clip(small, 0.0, 1.0)
            geom = np.array(
                [
                    cell.shape[1] / band_h,
                    (y_bottom - y_top) / band_h,
                    y_top / band_h,
                    y_bottom / band_h,
                ],
                dtype=np.float32,
            )
            spans.append((i, j))
            feats.append(np.concatenate([canvas.ravel(), geom]))
    return Pieces(big, bounds, runs, spans, np.stack(feats), 1.0 / UPSCALE, float(field.x_offset))


Automaton = tuple[tuple[tuple[tuple[int, int], ...], ...], frozenset[int]]
# Symbols a span can be read as: a digit, ":", ".", or noise. Noise is the `k` suffix (faint,
# and its presence follows from the number's shape) or junk at the ends of the plate.
SYM_DIGIT, SYM_COLON, SYM_DOT, SYM_NOISE = 0, 1, 2, 3


def _automaton(table: dict[int, list[tuple[int, int]]], accept: set[int]) -> Automaton:
    return tuple(tuple(table.get(s, ())) for s in range(max(table) + 1)), frozenset(accept)


_D, _C, _P, _N = SYM_DIGIT, SYM_COLON, SYM_DOT, SYM_NOISE
# state -> [(symbol, next state)]; state 0 is the start. Noise is allowed only before the
# first digit and after the last one.
GRAMMARS: dict[str, Automaton] = {
    # m:ss, mm:ss, mmm:ss
    "clock": _automaton(
        {
            0: [(_N, 0), (_D, 1)],
            1: [(_D, 2), (_C, 4)],
            2: [(_D, 3), (_C, 4)],
            3: [(_C, 4)],
            4: [(_D, 5)],
            5: [(_D, 6)],
            6: [(_N, 6)],
        },
        {6},
    ),
    # 5k, 38k, 128k
    "team_souls": _automaton(
        {
            0: [(_N, 0), (_D, 1)],
            1: [(_D, 2), (_N, 4)],
            2: [(_D, 3), (_N, 4)],
            3: [(_N, 4)],
            4: [(_N, 4)],
        },
        {1, 2, 3, 4},
    ),
    # 600, 8.1k, 14k
    "player_souls": _automaton(
        {
            0: [(_N, 0), (_D, 1)],
            1: [(_D, 2), (_P, 5)],
            2: [(_D, 3), (_N, 4)],
            3: [(_N, 4)],
            4: [(_N, 4)],
            5: [(_D, 6)],
            6: [(_N, 4)],
        },
        {2, 3, 4, 6},
    ),
}


def search(
    n_pieces: int, spans: list[tuple[int, int]], scores: np.ndarray, automaton: Automaton
) -> tuple[float, list[tuple[int, int]]]:
    """Most probable way to cover all pieces with consecutive spans whose symbols the
    automaton accepts. `scores[k, symbol]` is the probability that span k is that symbol.
    Returns the weakest probability on the path and the path as (span, symbol) pairs; the
    path is empty when no segmentation fits the grammar."""
    transitions, accept = automaton
    n_states = len(transitions)
    logs = np.log(np.maximum(scores, 1e-9)).tolist()
    starts: list[list[int]] = [[] for _ in range(n_pieces)]
    for k, (i, _) in enumerate(spans):
        starts[i].append(k)
    neg = float("-inf")
    total = [[neg] * n_states for _ in range(n_pieces + 1)]
    back: list[list[tuple[int, int, int] | None]] = [[None] * n_states for _ in range(n_pieces + 1)]
    total[0][0] = 0.0
    for i in range(n_pieces):
        row = total[i]
        for state in range(n_states):
            base = row[state]
            if base == neg:
                continue
            for k in starts[i]:
                j = spans[k][1]
                span_logs = logs[k]
                for symbol, nxt in transitions[state]:
                    value = base + span_logs[symbol]
                    if value > total[j][nxt]:
                        total[j][nxt] = value
                        back[j][nxt] = (k, symbol, state)
    end = max(accept, key=lambda s: total[n_pieces][s])
    if total[n_pieces][end] == neg:
        return 0.0, []
    path: list[tuple[int, int]] = []
    j, state = n_pieces, end
    while j > 0:
        step = back[j][state]
        assert step is not None
        k, symbol, state = step
        path.append((k, symbol))
        j = spans[k][0]
    path.reverse()
    return min(float(scores[k, symbol]) for k, symbol in path), path


def noise_scores(pieces: Pieces, proba: np.ndarray) -> np.ndarray:
    """Probability that a span is noise: the `k` class, which stands for the suffix and for
    specks at the ends of the plate. Junk (`?`) is different: it is half a glyph or two
    glyphs in one span, which must not be skipped. Only a single piece can be noise."""
    single = np.array([j - i == 1 for i, j in pieces.spans])
    return np.where(single, proba[:, CLASSES.index("k")], 0.0)


def symbol_scores(pieces: Pieces, proba: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Class probabilities of spans -> (scores per symbol, best digit per span)."""
    digit = proba[:, :10].argmax(axis=1)
    scores = np.stack(
        [
            proba[np.arange(len(digit)), digit],
            proba[:, CLASSES.index(":")],
            proba[:, CLASSES.index(".")],
            noise_scores(pieces, proba),
        ],
        axis=1,
    )
    return scores, digit


def decode(family: str, pieces: Pieces, proba: np.ndarray) -> tuple[str, float] | None:
    """Glyph string (digits, `:`, `.`) and its weakest probability, or None."""
    scores, digit = symbol_scores(pieces, proba)
    weakest, path = search(len(pieces.bounds), pieces.spans, scores, GRAMMARS[family])
    if not path:
        return None
    chars = "".join(
        CLASSES[digit[k]] if symbol == SYM_DIGIT else ":" if symbol == SYM_COLON else "."
        for k, symbol in path
        if symbol != SYM_NOISE
    )
    return chars, weakest


def canonical(chars: str, family: str) -> str | None:
    """Glyph string -> text for `dlns_live.vision.parse`, or None if the shape is not allowed.

    Runs of `k` glyphs collapse (the small suffix often splits in two). The suffix is faint
    and can vanish, so it is restored from the number's shape, as the parser does."""
    spec = SPECS[family]
    chars = re.sub(r"k+", "k", chars)
    if not spec.pattern.match(chars):
        return None
    body = chars.rstrip("k")
    if family == "clock":
        return body
    if family == "team_souls":
        return body + "k"
    return body if len(body) == 3 and "." not in body else body + "k"


class GlyphModel:
    """A one-hidden-layer MLP stored as plain arrays (no pickle, no scikit-learn at runtime)."""

    def __init__(self, arrays: dict[str, np.ndarray]) -> None:
        self.w1 = arrays["w1"].astype(np.float32)
        self.b1 = arrays["b1"].astype(np.float32)
        self.w2 = arrays["w2"].astype(np.float32)
        self.b2 = arrays["b2"].astype(np.float32)
        classes = str(arrays["classes"])
        if classes != CLASSES or self.w1.shape[0] != N_FEATURES:
            raise ValueError("glyph model does not match this reader's classes or features")

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        hidden = np.maximum(x @ self.w1 + self.b1, 0.0)
        logits = hidden @ self.w2 + self.b2
        logits -= logits.max(axis=1, keepdims=True)
        p = np.exp(logits)
        return p / p.sum(axis=1, keepdims=True)


class GlyphReader:
    name = "glyph"

    def __init__(self, model: GlyphModel, *, min_confidence: float = 0.0) -> None:
        self.model = model
        self.min_confidence = min_confidence

    @classmethod
    def load_default(cls, *, min_confidence: float = 0.0) -> GlyphReader:
        path = resources.files("dlns_live.vision").joinpath(MODEL_FILE)
        with resources.as_file(path) as p, np.load(p, allow_pickle=False) as data:
            return cls(GlyphModel({k: data[k] for k in data.files}), min_confidence=min_confidence)

    def read(self, crops: list[np.ndarray], kinds: list[str] | None = None) -> list[Reading]:
        """One reading per crop. Without `kinds` nothing can be read (the field kind sets the
        geometry and the allowed shapes), so every reading is `EMPTY`."""
        out = [EMPTY] * len(crops)
        if kinds is None:
            return out
        pending: list[tuple[int, str, Pieces]] = []
        for i, (image, kind) in enumerate(zip(crops, kinds, strict=True)):
            family = (kind or "").split(":", 1)[0]
            spec = SPECS.get(family)
            if spec is None or image is None or image.size == 0:
                continue
            field = field_ink(image, spec)
            if field is None:
                continue
            pieces = split_pieces(field)
            if pieces is not None:
                pending.append((i, family, pieces))
        if not pending:
            return out
        proba = self.model.predict_proba(np.concatenate([p.features for *_, p in pending]))
        at = 0
        for i, family, pieces in pending:
            n = len(pieces.spans)
            hit = decode(family, pieces, proba[at : at + n])
            at += n
            if hit is None:
                continue
            text = canonical(hit[0], family)
            if text is None:
                continue
            if hit[1] >= self.min_confidence:
                out[i] = Reading(text, round(hit[1], 4))
        return out


class HybridReader:
    """Glyph reader first; kinds it does not support (and, optionally, fields it read with
    low confidence or not at all) go to a fallback reader in one batched call."""

    name = "hybrid"

    def __init__(
        self,
        glyph: GlyphReader,
        fallback,
        *,
        min_confidence: float | None = None,
        fallback_rejected: bool = False,
    ) -> None:
        self.glyph = glyph
        self.fallback = fallback
        self.min_confidence = min_confidence
        self.fallback_rejected = fallback_rejected
        self.fallback_calls = 0
        self.fallback_fields = 0

    def read(self, crops: list[np.ndarray], kinds: list[str] | None = None) -> list[Reading]:
        if kinds is None:
            return self.fallback.read(crops, kinds)
        out = self.glyph.read(crops, kinds)
        redo: list[int] = []
        for i, (reading, kind) in enumerate(zip(out, kinds, strict=True)):
            if spec_for(kind) is None:
                redo.append(i)
            elif not reading.text or (
                self.min_confidence is not None and reading.confidence < self.min_confidence
            ):
                # A low-confidence glyph reading is never returned as is.
                out[i] = EMPTY
                if self.fallback_rejected:
                    redo.append(i)
        if redo:
            self.fallback_calls += 1
            self.fallback_fields += len(redo)
            readings = self.fallback.read([crops[i] for i in redo], [kinds[i] for i in redo])
            for i, reading in zip(redo, readings, strict=True):
                out[i] = reading
        return out

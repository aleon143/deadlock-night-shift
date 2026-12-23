"""Read the pick/ban panel of the broadcast into API `hero_id`s.

The Night Shift production shows picks and bans as a lower-third panel under the caster
cameras ("PICKS & BANS"): per team six tall hero cards with a name tile under each, and two
ban cards beside the team name. Cards fill in as the draft runs.

How a card is recognised: the broadcast shows each hero's official card art (the same art as
the dashboard's `data/assets/heroes/<id>/card.webp`, fetched from the deadlock-api asset
service), zoomed by 0.6 to 0.8 and for many heroes mirrored. The slot's inner region is the
template; it is slid over every hero's card at several scales, both orientations, with
normalised cross-correlation. No footage is used to fit it: the only measured constants are
the panel geometry and the zoom range, both read off one development broadcast.

Which faction a panel belongs to: the name tile under a card turns the faction colour (gold
for amber, blue for sapphire) once that player has locked in; tiles that have not stay dark
teal. The panel's faction is the colour of its coloured tiles. Until any tile is coloured the
faction is unknown, `faction_of_screen` holds None and the faction-keyed lists stay empty
(the screen-keyed lists are always filled).

This module keeps no state between frames.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from dlns_live.vision.images import read_image
from dlns_live.vision.layout import Box, LayoutProfile

SCREENS = ("left", "right")
FACTIONS = ("amber", "sapphire")


@dataclass(frozen=True)
class DraftGeometry:
    """Where the pick/ban panel sits, in the 1920x1080 reference frame."""

    pick_x: dict[str, tuple[int, ...]]  # left edge of each pick card, screen order
    pick_y: tuple[int, int]
    pick_w: int
    ban_boxes: dict[str, tuple[Box, ...]]
    tile_y: tuple[int, int]  # band of the name tile used for its colour
    tile_dx: tuple[int, int]  # x offsets (from the card's left edge) of that band
    logo: Box  # the gold "PICKS & BANS" lettering between the panels
    header: dict[str, Box]  # a plain stretch of each panel's teal header


# Measured on Night Shift #59 NA finals (kSoLtekXbKk, 1080p): empty panel at 100 s, full
# panels at 500 s and 3650 s.
DLNS_2026_DRAFT = DraftGeometry(
    pick_x={
        "left": (44, 171, 298, 424, 551, 678),
        "right": (1117, 1244, 1371, 1498, 1624, 1751),
    },
    pick_y=(828, 1013),
    pick_w=125,
    ban_boxes={
        "left": ((661, 758, 731, 826), (733, 758, 803, 826)),
        "right": ((1117, 758, 1187, 826), (1189, 758, 1259, 826)),
    },
    tile_y=(1018, 1028),
    tile_dx=(5, 20),
    logo=(846, 742, 1076, 812),
    header={"left": (380, 770, 440, 810), "right": (1480, 770, 1540, 810)},
)

GEOMETRY: dict[str, DraftGeometry] = {"dlns_2026": DLNS_2026_DRAFT}

# Inner part of a card used as the template (left, top, right, bottom inset in pixels).
PICK_INSET = (10, 10, 10, 30)
BAN_INSET = (3, 3, 3, 3)
PICK_SCALES = tuple(np.round(np.arange(0.52, 0.89, 0.04), 2))
BAN_SCALES = tuple(np.round(np.arange(0.22, 0.37, 0.02), 2))
COARSE = 0.3  # first pass resolution (fraction of 1080p)
FINE = 0.5  # second pass, on the best few heroes only
SHORTLIST = 5
MIN_SCORE = 0.55  # below this a slot is reported empty (None)
EMPTY_STD = 12.0  # a slot this flat (grey std) holds no card yet
CARD_WIDTH = 280  # cards are normalised to this width before scaling


@dataclass
class DraftState:
    """One frame of the pick/ban panel. Hero lists are in on-screen order (not pick order)."""

    picks: dict[str, list[int | None]]  # by faction; empty dict when factions are unknown
    bans: dict[str, list[int | None]]
    confidence: float
    screen_picks: dict[str, list[int | None]] = field(default_factory=dict)
    screen_bans: dict[str, list[int | None]] = field(default_factory=dict)
    faction_of_screen: dict[str, str | None] = field(default_factory=dict)
    slot_scores: dict[str, list[float]] = field(default_factory=dict)  # "left_pick" etc.

    @property
    def complete(self) -> bool:
        """All 12 picks and 4 bans are filled."""
        return all(
            h is not None
            for s in SCREENS
            for h in self.screen_picks.get(s, [None]) + self.screen_bans.get(s, [None])
        )


def default_card_dir() -> Path:
    env = os.environ.get("DLNS_HERO_CARDS")
    if env:
        return Path(env)
    from dlns_live.config import repo_root

    return repo_root() / "data" / "assets" / "heroes"


def _load_card(path: Path) -> np.ndarray | None:
    """BGR card composited on black (the transparent background carries no information)."""
    im = read_image(path, cv2.IMREAD_UNCHANGED)
    if im is None or im.ndim != 3 or im.shape[1] < 200:
        return None  # placeholder art (unreleased heroes) is 128 px square
    if im.shape[2] == 4:
        alpha = im[:, :, 3:4].astype(np.float32) / 255.0
        im = (im[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)
    if im.shape[1] != CARD_WIDTH:
        h = round(im.shape[0] * CARD_WIDTH / im.shape[1])
        im = cv2.resize(im, (CARD_WIDTH, h), interpolation=cv2.INTER_AREA)
    return im


class HeroMatcher:
    """Matches a card crop from the broadcast against every hero's card art, and against
    exemplar crops cut from earlier broadcasts where the art differs from the asset."""

    def __init__(
        self,
        cards: dict[int, np.ndarray],
        exemplars: dict[str, list[tuple[int, np.ndarray]]] | None = None,
    ) -> None:
        if not cards:
            raise ValueError("no hero cards to match against")
        self.hero_ids = sorted(cards)
        self._cache: dict[tuple, list[np.ndarray]] = {}
        self._cards = {h: cards[h] for h in self.hero_ids}
        self.exemplars = exemplars or {"pick": [], "ban": []}

    @classmethod
    def from_dir(
        cls,
        card_dir: Path,
        hero_ids: list[int] | None = None,
        exemplar_path: Path | None = None,
    ) -> HeroMatcher:
        cards = {}
        for sub in sorted(Path(card_dir).iterdir()):
            if not sub.name.isdigit() or (hero_ids is not None and int(sub.name) not in hero_ids):
                continue
            card = _load_card(sub / "card.webp")
            if card is not None:
                cards[int(sub.name)] = card
        ex = load_exemplars(exemplar_path) if exemplar_path else None
        return cls(cards, ex)

    def _variants(self, hero: int, scales: tuple, res: float, gray: bool) -> list[np.ndarray]:
        key = (hero, scales, res, gray)
        if key not in self._cache:
            card = self._cards[hero]
            out = []
            for s in scales:
                f = float(s) * res
                im = cv2.resize(card, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
                if gray:
                    im = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
                out += [im, np.ascontiguousarray(im[:, ::-1])]
            self._cache[key] = out
        return self._cache[key]

    @staticmethod
    def _best(variants: list[np.ndarray], tpl: np.ndarray) -> float:
        best = -1.0
        for v in variants:
            if v.shape[0] < tpl.shape[0] or v.shape[1] < tpl.shape[1]:
                continue
            r = cv2.matchTemplate(v, tpl, cv2.TM_CCOEFF_NORMED)
            best = max(best, float(np.nan_to_num(r, nan=-1.0).max()))
        return best

    def scores(self, crop: np.ndarray, kind: str) -> dict[int, float]:
        """Score of every hero for one card crop (BGR, 1080p pixels), `kind` pick or ban.
        Asset art: grey at low resolution for all heroes, then the shortlist again at
        higher resolution (in colour for picks; bans are shown dimmed, so grey). Exemplars:
        the crop against each stored crop of the same kind, at nearly the same scale."""
        scales, inset = (PICK_SCALES, PICK_INSET) if kind == "pick" else (BAN_SCALES, BAN_INSET)
        left, top, right, bottom = inset
        inner = crop[top : crop.shape[0] - bottom, left : crop.shape[1] - right]
        coarse_tpl = cv2.cvtColor(
            cv2.resize(inner, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA),
            cv2.COLOR_BGR2GRAY,
        )
        coarse = {
            h: self._best(self._variants(h, scales, COARSE, True), coarse_tpl)
            for h in self.hero_ids
        }
        short = sorted(coarse, key=lambda h: -coarse[h])[:SHORTLIST]
        gray_fine = kind == "ban"
        fine_tpl = cv2.resize(inner, None, fx=FINE, fy=FINE, interpolation=cv2.INTER_AREA)
        if gray_fine:
            fine_tpl = cv2.cvtColor(fine_tpl, cv2.COLOR_BGR2GRAY)
        out = {h: min(coarse[h], 0.5) for h in self.hero_ids}  # off-shortlist: capped
        for h in short:
            out[h] = self._best(self._variants(h, scales, FINE, gray_fine), fine_tpl)
        for h, ex in self.exemplars.get(kind, []):
            if h not in out:
                continue
            e = cv2.cvtColor(ex, cv2.COLOR_BGR2GRAY) if gray_fine else ex
            # Both orientations: the same hero's art is mirrored on the other panel.
            variants = []
            for f in EXEMPLAR_SCALES:
                v = cv2.resize(e, None, fx=f, fy=f, interpolation=cv2.INTER_LINEAR)
                variants += [v, np.ascontiguousarray(v[:, ::-1])]
            out[h] = max(out[h], self._best(variants, fine_tpl))
        return out


def load_exemplars(path: Path) -> dict[str, list[tuple[int, np.ndarray]]]:
    """Exemplar crops (stored at the FINE resolution) by kind: [(hero_id, image)]."""
    out: dict[str, list[tuple[int, np.ndarray]]] = {"pick": [], "ban": []}
    if not Path(path).exists():
        return out
    z = np.load(path)
    for kind in ("pick", "ban"):
        if f"{kind}_ids" in z:
            out[kind] = [(int(h), z[f"{kind}_img"][i]) for i, h in enumerate(z[f"{kind}_ids"])]
    return out


def save_exemplars(path: Path, exemplars: dict[str, list[tuple[int, np.ndarray]]]) -> None:
    arrays = {}
    for kind, items in exemplars.items():
        if items:
            arrays[f"{kind}_ids"] = np.array([h for h, _ in items], dtype=np.int32)
            arrays[f"{kind}_img"] = np.stack([im for _, im in items])
    np.savez_compressed(path, **arrays)


def exemplar_from_crop(crop: np.ndarray) -> np.ndarray:
    return cv2.resize(crop, None, fx=FINE, fy=FINE, interpolation=cv2.INTER_AREA)


EXEMPLAR_PATH = Path(__file__).with_name("draft_exemplars.npz")
EXEMPLAR_SCALES = (0.97, 1.0, 1.03)


@lru_cache(maxsize=4)
def default_matcher(card_dir: str | None = None, exemplars: bool = True) -> HeroMatcher:
    return HeroMatcher.from_dir(
        Path(card_dir) if card_dir else default_card_dir(),
        exemplar_path=EXEMPLAR_PATH if exemplars else None,
    )


def _crop(image: np.ndarray, box: Box) -> np.ndarray:
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]


def panel_present(image: np.ndarray, geo: DraftGeometry = DLNS_2026_DRAFT) -> float:
    """Evidence (0..1) that the pick/ban panel is on screen: gold lettering in the logo box
    on a dark ground, and both headers in the panel's dark teal."""
    hsv = cv2.cvtColor(_crop(image, geo.logo), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    gold = ((hsv[:, 0] >= 12) & (hsv[:, 0] <= 32) & (hsv[:, 1] >= 80) & (hsv[:, 2] >= 110)).mean()
    dark = (hsv[:, 2] < 60).mean()
    teal = []
    for s in SCREENS:
        h, sat, v = np.median(
            cv2.cvtColor(_crop(image, geo.header[s]), cv2.COLOR_BGR2HSV).reshape(-1, 3), axis=0
        )
        teal.append(85 <= h <= 105 and sat >= 150 and 30 <= v <= 90)
    # The lettering covers about a quarter of its box; the rest is near-black ground.
    gold_ok = min(1.0, gold / 0.12) if gold < 0.6 else 0.0
    dark_ok = min(1.0, dark / 0.4)
    return float(gold_ok * dark_ok * (sum(teal) / 2.0))


def tile_faction(image: np.ndarray, x: int, geo: DraftGeometry) -> str | None:
    x0, x1 = geo.tile_dx
    y0, y1 = geo.tile_y
    patch = cv2.cvtColor(image[y0:y1, x + x0 : x + x1], cv2.COLOR_BGR2HSV)
    h, s, v = (float(q) for q in np.median(patch.reshape(-1, 3), axis=0))
    if 20 <= h <= 40 and 50 <= s <= 130 and v >= 80:
        return "amber"
    if 98 <= h <= 110 and s >= 150 and v >= 80:
        return "sapphire"
    return None  # dark teal: not locked yet


def _slot_conf(scores: dict[int, float], hero: int) -> float:
    s1 = scores[hero]
    s2 = max((v for h, v in scores.items() if h != hero), default=0.0)
    return float(np.clip(s1, 0, 1) * np.clip((s1 - s2) / 0.15, 0, 1))


def read_draft(
    image: np.ndarray,
    layout: LayoutProfile | str = "dlns_2026",
    *,
    matcher: HeroMatcher | None = None,
    min_presence: float = 0.5,
) -> DraftState | None:
    """Read picks and bans from a 1920x1080 BGR frame; None when the panel is not shown."""
    name = layout if isinstance(layout, str) else layout.name
    geo = GEOMETRY.get(name)
    if geo is None:
        return None  # no draft geometry measured for this layout
    if panel_present(image, geo) < min_presence:
        return None
    matcher = matcher or default_matcher()

    slots: list[tuple[str, str, np.ndarray]] = []  # (screen, kind, crop)
    for s in SCREENS:
        for x in geo.pick_x[s]:
            box = (x, geo.pick_y[0], x + geo.pick_w, geo.pick_y[1])
            slots.append((s, "pick", _crop(image, box)))
        for box in geo.ban_boxes[s]:
            slots.append((s, "ban", _crop(image, box)))

    rows: list[dict[int, float] | None] = []
    for _, kind, c in slots:
        if float(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).std()) < EMPTY_STD:
            rows.append(None)
            continue
        rows.append(matcher.scores(c, kind))

    heroes = _assign(rows, matcher.hero_ids)
    screen_picks: dict[str, list[int | None]] = {s: [] for s in SCREENS}
    screen_bans: dict[str, list[int | None]] = {s: [] for s in SCREENS}
    slot_scores: dict[str, list[float]] = {f"{s}_{k}": [] for s in SCREENS for k in ("pick", "ban")}
    confs = []
    for (s, kind, _), row, hero in zip(slots, rows, heroes, strict=True):
        score = row[hero] if (row is not None and hero is not None) else 0.0
        if hero is not None and score < MIN_SCORE:
            hero = None
        (screen_picks if kind == "pick" else screen_bans)[s].append(hero)
        slot_scores[f"{s}_{kind}"].append(round(float(score), 3))
        if hero is not None and row is not None:
            confs.append(_slot_conf(row, hero))

    faction_of_screen: dict[str, str | None] = {}
    for s in SCREENS:
        votes = [tile_faction(image, x, geo) for x in geo.pick_x[s]]
        amber, sapph = votes.count("amber"), votes.count("sapphire")
        faction_of_screen[s] = "amber" if amber > sapph else "sapphire" if sapph > amber else None
    fl, fr = faction_of_screen["left"], faction_of_screen["right"]
    if fl is None and fr is not None:
        faction_of_screen["left"] = "amber" if fr == "sapphire" else "sapphire"
    elif fr is None and fl is not None:
        faction_of_screen["right"] = "amber" if fl == "sapphire" else "sapphire"
    elif fl == fr:
        faction_of_screen = {"left": None, "right": None}  # contradictory: say so

    picks: dict[str, list[int | None]] = {}
    bans: dict[str, list[int | None]] = {}
    for s in SCREENS:
        f = faction_of_screen[s]
        if f is not None:
            picks[f] = screen_picks[s]
            bans[f] = screen_bans[s]
    return DraftState(
        picks=picks,
        bans=bans,
        confidence=round(float(np.mean(confs)) if confs else 0.0, 3),
        screen_picks=screen_picks,
        screen_bans=screen_bans,
        faction_of_screen=faction_of_screen,
        slot_scores=slot_scores,
    )


def _assign(rows: list[dict[int, float] | None], hero_ids: list[int]) -> list[int | None]:
    """One hero per slot, no hero twice in a draft (a hero is picked or banned once)."""
    from scipy.optimize import linear_sum_assignment

    idx = [i for i, r in enumerate(rows) if r is not None]
    out: list[int | None] = [None] * len(rows)
    if not idx:
        return out
    cost = np.array([[-rows[i][h] for h in hero_ids] for i in idx])  # type: ignore[index]
    r, c = linear_sum_assignment(cost)
    for ri, ci in zip(r, c, strict=True):
        out[idx[ri]] = hero_ids[ci]
    return out


def draft_to_dict(d: DraftState | None) -> dict | None:
    if d is None:
        return None
    from dataclasses import asdict

    return asdict(d)

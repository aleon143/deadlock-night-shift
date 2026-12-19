"""Fit the portrait-state readers (hero identity, respawn digits) on scanned games.

    uv run python -m dlns_live.tools.train_portraits \\
        --game data/scans/kSoLtekXbKk:112691800 --game data/scans/kSoLtekXbKk_g3:112714806 \\
        [--validate <scan dir>:<match id>] [--out <npz>] [--report <json>]

Each game is `<scan dir>:<match id>`; frames are the ones the engine assigns to that match
with a trusted clock (`tools.labels.match_frames`), read from the scan's cached top-bar strips.
Labels are `label_source = api`, through the HUD-slot-to-player mapping (`slot_map`):

- hero: the API `hero_id` of the player in each HUD slot, on every frame (alive or dead);
- respawn: seconds left at the frame's game clock from `death_details`
  (`game_time_s + death_duration_s - t`). HUD and API disagree by about a second, so each
  dead portrait carries the candidates {r-1, r, r+1} with the right digit count, and the
  digit classifier picks among them over a few refits (the API decides which numbers are
  possible; the image picks the one shown). Red shapes on portraits the API calls alive
  (3 s away from any death) are the "not a digit" class.

The Rejuvenator icon counter has no fitted weights (see `vision.portrait_state`).
A match may not be both a training game and the validation game.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import writable_path
from dlns_live.tools import scanio
from dlns_live.tools.labels import (
    STRIP_ORIGIN,
    death_intervals,
    load_match,
    match_frames,
    slot_map,
    souls_at_snapshots,
    strip_layout,
)
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait_state import (
    JUNK,
    MODEL_FILE,
    SCREENS,
    PortraitModel,
    digit_components,
    glyph_features,
    hero_features,
    red_mask,
    rejuv_box,
)

SLOTS = [(s, i) for s in SCREENS for i in range(6)]
LAYOUT_NAME = "dlns_2026"


@dataclass
class Game:
    spec: str
    scan_dir: Path
    match_id: int
    match: dict
    amber_screen: str
    slots: dict[str, list[int]]
    frames: list[tuple[float, int]]  # (video time, game time) with a strip on disk
    hero: np.ndarray  # API hero_id per HUD slot, SLOTS order
    deaths: dict[int, list[tuple[int, int]]]

    def remaining(self, t: int) -> np.ndarray:
        """API respawn seconds left at game time `t` per HUD slot (0 = alive)."""
        out = np.zeros(12, int)
        for k, (s, i) in enumerate(SLOTS):
            for a, b in self.deaths[self.slots[s][i]]:
                if a <= t < b:
                    out[k] = b - t
        return out

    def near_death(self, t: int, k: int, margin: int = 3) -> bool:
        s, i = SLOTS[k]
        return any(a - margin <= t < b + margin for a, b in self.deaths[self.slots[s][i]])


def load_game(spec: str) -> Game:
    scan, match_id = spec.split(":")[:2]
    scan_dir = Path(scan)
    match = load_match(int(match_id))
    frames = match_frames(scanio.observations(scan_dir, enriched=False), int(match_id))
    if not frames:
        raise SystemExit(f"{spec}: no frame of match {match_id} with a trusted clock")
    screens = {screen for _, _, screen in frames}
    if len(screens) != 1:
        raise SystemExit(f"{spec}: amber changes screen side within the match")
    amber_screen = screens.pop()
    slots, _ = slot_map(match, souls_at_snapshots(frames), amber_screen)
    if None in slots.values():
        raise SystemExit(f"{spec}: HUD slots could not be mapped to players; no labels made")
    heroes = {p["player_slot"]: p["hero_id"] for p in match["players"]}
    kept = [
        (row["video_time_s"], t)
        for row, t, _ in frames
        if (scan_dir / "top" / f"{row['video_time_s']:09.2f}.jpg").exists()
    ]
    return Game(
        spec=spec,
        scan_dir=scan_dir,
        match_id=int(match_id),
        match=match,
        amber_screen=amber_screen,
        slots=slots,  # type: ignore[arg-type]
        frames=kept,
        hero=np.array([heroes[slots[s][i]] for s, i in SLOTS]),  # type: ignore[index]
        deaths=death_intervals(match),
    )


def strip_rejuv_box(screen: str):
    """The Rejuvenator icon box in the coordinates of a cached top-bar strip."""
    x0, y0, x1, y1 = rejuv_box(PROFILES[LAYOUT_NAME], screen)  # type: ignore[misc]
    ox, oy = STRIP_ORIGIN
    return x0 - ox, y0 - oy, x1 - ox, y1 - oy


def iter_frames(game: Game, step: int = 1) -> Iterator[tuple[float, int, list, dict]]:
    """(video time, game time, 12 portrait crops, {screen: icon box crop})."""
    layout = strip_layout(PROFILES[LAYOUT_NAME])
    boxes = {s: strip_rejuv_box(s) for s in SCREENS}
    for vt, t in game.frames[::step]:
        img = cv2.imread(str(game.scan_dir / "top" / f"{vt:09.2f}.jpg"))
        if img is None:
            continue
        crops = []
        for s, i in SLOTS:
            x0, y0, x1, y1 = layout.portrait_box(s, i)
            crops.append(img[y0:y1, x0:x1])
        icons = {s: img[b[1] : b[3], b[0] : b[2]] for s, b in boxes.items()}
        yield vt, t, crops, icons


# ---------------------------------------------------------------- hero


def _jitter(crop: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    dx, dy = rng.integers(-2, 3, size=2)
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(crop, m, (crop.shape[1], crop.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def _as_dead(crop: np.ndarray) -> np.ndarray:
    """A live portrait made to look like a dead one: grey and darker."""
    g = cv2.cvtColor(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    return (g * 0.6).astype(np.uint8)


def hero_samples(game: Game, step: int, rng: np.random.Generator, augment: bool = True):
    feats, labels, orig = [], [], []
    for _, t, crops, _ in iter_frames(game, step):
        dead = game.remaining(t) > 0
        for k, crop in enumerate(crops):
            screen = SLOTS[k][0]
            variants = [crop]
            if augment:
                variants.append(_jitter(crop, rng))
                if not dead[k] and rng.random() < 0.3:
                    variants.append(_as_dead(crop))
            for j, v in enumerate(variants):
                feats.append(hero_features(v, screen))
                labels.append(game.hero[k])
                orig.append(j == 0)
    return np.array(feats, np.float32), np.array(labels), np.array(orig)


def fit_hero(feats: np.ndarray, labels: np.ndarray, orig: np.ndarray):
    from sklearn.linear_model import LogisticRegression

    mean = feats.mean(0)
    scale = feats.std(0)
    scale[scale < 1e-6] = 1.0
    clf = LogisticRegression(alpha=20.0, max_iter=3000)  # alpha = 1/C, C = 0.05
    z = (feats - mean) / scale
    clf.fit(z, labels)
    # Centroid of each hero's unaugmented portraits, for the distance gate.
    centroids = np.array([z[orig & (labels == h)].mean(0) for h in clf.classes_])
    return {
        "hero_centroids": centroids,
        "hero_mean": mean,
        "hero_scale": scale,
        "hero_coef": clf.coef_,
        "hero_intercept": clf.intercept_,
        "hero_classes": clf.classes_,
    }


# ---------------------------------------------------------------- respawn digits


def digit_samples(game: Game, junk_every: int = 4):
    """([(API seconds left, [glyph features per component])], [junk glyph features])."""
    dead, junk = [], []
    for n, (_, t, crops, _) in enumerate(iter_frames(game)):
        rem = game.remaining(t)
        for k, crop in enumerate(crops):
            if rem[k] > 1:
                comps = digit_components(crop)
                if 0 < len(comps) <= 2:
                    mask = red_mask(crop)
                    dead.append((int(rem[k]), [glyph_features(crop, c, mask) for c in comps]))
            elif rem[k] == 0 and n % junk_every == 0 and not game.near_death(t, k):
                comps = digit_components(crop)
                if comps:
                    mask = red_mask(crop)
                    junk += [glyph_features(crop, c, mask) for c in comps]
    return dead, junk


def fit_digits(dead: list, junk: list, rounds: int = 4):
    from sklearn.linear_model import LogisticRegression

    clf = None
    picks: dict[int, int] = {}
    for _ in range(rounds):
        x = list(junk)
        y = [JUNK] * len(junk)
        for r, glyphs in dead:
            cands = [c for c in (r - 1, r, r + 1) if c >= 0 and len(str(c)) == len(glyphs)]
            if not cands:
                continue
            if clf is None:
                pick = r if r in cands else cands[0]
            else:
                lp = np.log(clf.predict_proba(np.array(glyphs)) + 1e-9)
                pick = max(cands, key=lambda c: sum(lp[i, int(ch)] for i, ch in enumerate(str(c))))
            picks[pick - r] = picks.get(pick - r, 0) + 1
            for g, ch in zip(glyphs, str(pick), strict=True):
                x.append(g)
                y.append(int(ch))
        clf = LogisticRegression(alpha=1.0, max_iter=3000)
        clf.fit(np.array(x), np.array(y))
        last = dict(picks)
        picks = {}
    assert clf is not None
    if list(clf.classes_) != list(range(JUNK + 1)):
        raise SystemExit(f"digit training data lacks classes: {sorted(clf.classes_)}")
    return {"digit_coef": clf.coef_, "digit_intercept": clf.intercept_}, last


# ---------------------------------------------------------------- main


def train(specs: list[str], seed: int = 7):
    rng = np.random.default_rng(seed)
    games = [load_game(s) for s in specs]
    hx, hy, ho, dead, junk = [], [], [], [], []
    for g in games:
        x, y, o = hero_samples(g, step=2, rng=rng)
        hx.append(x)
        hy.append(y)
        ho.append(o)
        d, j = digit_samples(g)
        dead += d
        junk += j
    arrays = fit_hero(np.vstack(hx), np.concatenate(hy), np.concatenate(ho))
    digits, offsets = fit_digits(dead, junk)
    arrays.update(digits)
    info = {
        "label_source": "api",
        "games": [
            {"spec": g.spec, "match_id": g.match_id, "frames": len(g.frames), "slot_map": g.slots}
            for g in games
        ],
        "heroes": sorted(int(h) for h in np.unique(np.concatenate(hy))),
        "hero_samples": int(sum(len(y) for y in hy)),
        "digit_numbers": len(dead),
        "digit_junk": len(junk),
        "digit_label_offsets_chosen": {str(k): v for k, v in sorted(offsets.items())},
    }
    return PortraitModel(arrays), info


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", action="append", required=True)
    ap.add_argument("--validate", action="append", default=[])
    ap.add_argument("--out", default=str(Path(__file__).parents[1] / "vision" / MODEL_FILE))
    ap.add_argument("--report", default=None)
    args = ap.parse_args(argv)

    def match_of(spec: str) -> int:
        return int(spec.split(":")[1])

    both = {match_of(g) for g in args.game} & {match_of(g) for g in args.validate}
    if both:
        raise SystemExit(f"match {sorted(both)} is in both --game and --validate")
    out_path = writable_path(args.out)
    model, info = train(args.game)
    print(json.dumps(info, indent=1))
    model.save(out_path)
    print("wrote", out_path)
    report = {"train": info, "validate": []}
    if args.validate:
        from dlns_live.tools.eval_portraits import evaluate_game

        for spec in args.validate:
            result = evaluate_game(load_game(spec), model, known=set(info["heroes"]))
            print(json.dumps(result, indent=1))
            report["validate"].append(result)
    if args.report:
        writable_path(args.report).write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

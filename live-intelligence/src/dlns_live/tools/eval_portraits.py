"""Score the portrait-state readers on scanned games.

    uv run python -m dlns_live.tools.eval_portraits \\
        --game data/scans/qp0mpcj7qYs:109111762 --game data/scans/qp0mpcj7qYs:109130915 \\
        [--model <npz>] [--json <out>] [--latency 200]

Truth is kept apart by provenance (docs/how-it-works/contracts.md §5), one metric per source:

- hero, respawn: `api` (player hero per HUD slot via `slot_map`; seconds left from
  `death_details` at the frame's game clock);
- Rejuvenator, `weak` (claim-time proxy, NOT credit state): a side is taken to hold
  credits from 10 s after a Mid Boss kill it claimed (API `mid_boss`) until 175 s after it,
  and none when it claimed no kill in the last 200 s. The API gives claimants and kill
  times, not whether credits remain unspent: credits spent on revives end the icons early
  (112691800: icons gone 28 s after the first claim), so agreement with this window is
  agreement with a fixed-duration proxy, never with actual remaining credits;
- Rejuvenator, `manual`: icon presence read by eye on a montage of the icon box every 3 s
  around each Mid Boss kill (`MANUAL_REJUV`); frames between the last tile with icons and
  the first without are not scored. This is the only truth for icon presence.

An unreadable icon box (count None) is an abstention: it is left out of precision and
recall and reported as coverage (scored frames / labelled frames).
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import writable_path
from dlns_live.tools.labels import STRIP_ORIGIN
from dlns_live.tools.train_portraits import SLOTS, Game, iter_frames, load_game
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait_state import (
    HERO_MAX_DIST,
    HERO_MIN_CONF,
    SCREENS,
    PortraitModel,
    count_rejuv_icons,
    hero_features,
    read_portrait_state,
)

# Icon presence read by eye, label_source = manual. Per match: (screen, last tile without
# icons, first tile with, last tile with, first tile without or None at game end), game
# seconds, tiles every 3 s. Read on 2026-12-19 from montages of the icon boxes.
MANUAL_REJUV: dict[int, list[tuple[str, int, int, int, int | None]]] = {
    112691800: [("left", 983, 986, 1010, 1013), ("right", 1460, 1463, 1637, 1640)],
    112714806: [("left", 1075, 1078, 1255, 1258), ("left", 1565, 1568, 1712, None)],
    109111762: [("left", 877, 880, 1012, 1015), ("left", 1340, 1343, 1517, 1520)],
    109130915: [("left", 1105, 1108, 1285, 1288), ("left", 1566, 1569, 1692, None)],
}
MANUAL_WINDOW = (-3, 200)  # seconds around each kill covered by the montages
PROXY_ON = (10, 175)  # claim-time proxy window (label_source weak), not credit state
PROXY_QUIET_S = 200
VOTE_MIN_SHARE = 0.5


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def manual_rejuv_label(match: dict, match_id: int, screen: str, t: int) -> int:
    """1 icons shown, 0 none, -1 not labelled. Only the box that was looked at (the
    claimant's, in the window around its kill) is labelled."""
    for b in match["mid_boss"]:
        k = b["destroyed_time_s"]
        if not k + MANUAL_WINDOW[0] <= t <= k + MANUAL_WINDOW[1]:
            continue
        for s, before, first, last, after in MANUAL_REJUV.get(match_id, []):
            if s != screen or not k <= first <= k + MANUAL_WINDOW[1]:
                continue
            if first <= t <= last:
                return 1
            if before < t < first or (last < t and (after is None or t < after)):
                return -1  # between looked-at tiles, or after the last one (review r3 #4)
            return 0
    return -1


def proxy_rejuv_label(match: dict, team: int, t: int) -> int:
    """Claim-time proxy (`label_source = weak`): 1 inside the fixed window after a claim of
    this team, 0 with no claim in the last `PROXY_QUIET_S`, -1 not labelled (window edges).
    Inferred from API claim times; says nothing about credits spent early."""
    claims = [b["destroyed_time_s"] for b in match["mid_boss"] if b["team_claimed"] == team]
    if any(k + PROXY_ON[0] <= t <= k + PROXY_ON[1] for k in claims):
        return 1
    if any(0 <= t - k <= PROXY_QUIET_S for k in claims):
        return -1
    return 0


def _prf(pred: list[bool | None], label: list[int], label_source: str) -> dict:
    """Precision / recall of icon presence; `None` predictions are abstentions (unreadable
    box), excluded from the rates and reported through `coverage`."""
    read = [(p, y) for p, y in zip(pred, label, strict=True) if p is not None]
    p = np.array([a for a, _ in read], bool)
    y = np.array([b for _, b in read], int)
    tp = int((p & (y == 1)).sum())
    fp = int((p & (y == 0)).sum())
    fn = int((~p & (y == 1)).sum())
    return {
        "label_source": label_source,
        "labelled": len(label),
        "abstained": len(label) - len(read),
        "coverage": _rate(len(read), len(label)),
        "n_pos": int((y == 1).sum()),
        "n_neg": int((y == 0).sum()),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": _rate(tp, tp + fp),
        "recall": _rate(tp, tp + fn),
    }


def evaluate_game(game: Game, model: PortraitModel, known: set[int] | None = None) -> dict:
    known = set(int(h) for h in model.hero_classes) if known is None else known
    hero_rows = []  # (k, true, best known hero, reported (passes both gates), dead)
    resp_dead = []  # (api seconds, read, conf)
    resp_alive = []  # read on a portrait the API calls alive (3 s from any death)
    rejuv: dict[str, list] = {s: [] for s in SCREENS}  # (t, credits, conf)
    for _, t, crops, icons in iter_frames(game):
        rem = game.remaining(t)
        feats = np.array([hero_features(c, SLOTS[k][0]) for k, c in enumerate(crops)])
        best, hconf, hdist = model.hero_scores(feats)
        for k in range(12):
            reported = hconf[k] >= HERO_MIN_CONF and hdist[k] <= HERO_MAX_DIST
            hero_rows.append(
                (k, int(game.hero[k]), int(model.hero_classes[best[k]]), bool(reported),
                 bool(rem[k] > 0))
            )  # fmt: skip
            value, conf = model.read_respawn(crops[k])
            if rem[k] > 1:
                resp_dead.append((int(rem[k]), value, conf))
            elif rem[k] == 0 and not game.near_death(t, k):
                resp_alive.append(value)
        for s in SCREENS:
            count, conf = count_rejuv_icons(icons[s], s)
            rejuv[s].append((t, count, conf))

    out: dict = {
        "match_id": game.match_id,
        "spec": game.spec,
        "frames": len(game.frames),
        "label_source": {"hero": "api", "respawn": "api", "rejuv_proxy": "weak",
                         "rejuv_manual": "manual"},
    }  # fmt: skip

    # Hero, per frame.
    rows = hero_rows
    is_known = [r[1] in known for r in rows]
    kn = [r for r, k in zip(rows, is_known, strict=True) if k]
    unk = [r for r, k in zip(rows, is_known, strict=True) if not k]

    def acc(sel):
        return _rate(sum(r[1] == r[2] for r in sel), len(sel))

    accepted = [r for r in kn if r[3]]
    heroes_in_game = sorted(set(int(h) for h in game.hero))
    out["hero"] = {
        "heroes_in_game": heroes_in_game,
        "unknown_heroes_in_game": sorted(h for h in heroes_in_game if h not in known),
        "crops_known_hero": len(kn),
        "argmax_accuracy": acc(kn),
        "argmax_accuracy_alive": acc([r for r in kn if not r[4]]),
        "argmax_accuracy_dead": acc([r for r in kn if r[4]]),
        "min_conf": HERO_MIN_CONF,
        "max_dist": HERO_MAX_DIST,
        "coverage": _rate(len(accepted), len(kn)),
        "precision_when_reported": acc(accepted),
        "coverage_dead": _rate(sum(r[4] for r in accepted), sum(r[4] for r in kn)),
        "crops_unknown_hero": len(unk),
        "unknown_reported_as_a_hero": _rate(sum(r[3] for r in unk), len(unk)),
    }
    # Hero, per HUD slot over the game: the hero reported most often, kept only if it was
    # reported on at least `VOTE_MIN_SHARE` of all the slot's frames.
    per_slot = []
    for k in range(12):
        n_slot = sum(r[0] == k for r in rows)
        sel = [r for r in rows if r[0] == k and r[3]]
        vote = Counter(r[2] for r in sel).most_common(1)
        share = round(vote[0][1] / n_slot, 4) if vote else 0.0
        guess = vote[0][0] if vote and share >= VOTE_MIN_SHARE else None
        truth = int(game.hero[k])
        per_slot.append(
            {"slot": f"{SLOTS[k][0]}:{SLOTS[k][1]}", "api": truth, "known": truth in known,
             "vote": guess, "top_hero": vote[0][0] if vote else None, "share": share}
        )  # fmt: skip
    out["hero"]["per_slot"] = per_slot
    out["hero"]["slots_known_correct"] = sum(p["known"] and p["vote"] == p["api"] for p in per_slot)
    out["hero"]["slots_known"] = sum(p["known"] for p in per_slot)
    out["hero"]["slots_known_wrong"] = sum(
        p["known"] and p["vote"] is not None and p["vote"] != p["api"] for p in per_slot
    )
    out["hero"]["vote_min_share"] = VOTE_MIN_SHARE
    out["hero"]["slots_unknown_given_a_hero"] = sum(
        (not p["known"]) and p["vote"] is not None for p in per_slot
    )
    confusions = Counter((r[1], r[2]) for r in accepted if r[1] != r[2])
    out["hero"]["top_confusions"] = [[a, b, n] for (a, b), n in confusions.most_common(5)]

    # Respawn.
    read = [(r, v, c) for r, v, c in resp_dead if v is not None]
    err = np.array([v - r for r, v, _ in read])
    values, counts = np.unique(err.clip(-9, 9), return_counts=True)
    out["respawn"] = {
        "dead_portraits": len(resp_dead),
        "read": len(read),
        "coverage": _rate(len(read), len(resp_dead)),
        "exact": _rate(int((err == 0).sum()), len(read)),
        "within_1s": _rate(int((np.abs(err) <= 1).sum()), len(read)),
        "error_histogram": {int(k): int(v) for k, v in zip(values, counts, strict=True)},
        "alive_portraits": len(resp_alive),
        "alive_with_a_number": sum(v is not None for v in resp_alive),
    }

    # Rejuvenator.
    proxy_pred: list[bool | None] = []
    man_pred: list[bool | None] = []
    proxy_lab: list[int] = []
    man_lab: list[int] = []
    unreadable = 0
    for s in SCREENS:
        team = 0 if s == game.amber_screen else 1
        for t, count, _ in rejuv[s]:
            if count is None:
                unreadable += 1
            present = None if count is None else bool(count)  # None = abstain
            a = proxy_rejuv_label(game.match, team, t)
            if a >= 0:
                proxy_pred.append(present)
                proxy_lab.append(a)
            m = manual_rejuv_label(game.match, game.match_id, s, t)
            if m >= 0:
                man_pred.append(present)
                man_lab.append(m)
    # Measured icon lifetime per claim: first and last detection within 200 s of the kill.
    spans = []
    for b in game.match["mid_boss"]:
        k = b["destroyed_time_s"]
        for s in SCREENS:
            seen = [(t, c) for t, c, _ in rejuv[s] if c and 0 <= t - k <= 200]
            if len(seen) >= 5:
                ts = [t for t, _ in seen]
                spans.append(
                    {"kill": k, "screen": s, "first": min(ts), "last": max(ts),
                     "max_credits": max(c for _, c in seen)}
                )  # fmt: skip
    out["rejuv"] = {
        "frames_unreadable": unreadable,
        # Agreement with the claim-time proxy (weak): NOT agreement with credit state.
        "proxy": _prf(proxy_pred, proxy_lab, "weak"),
        # Icon presence read by eye: the only measurement of the icons themselves.
        "manual": _prf(man_pred, man_lab, "manual") if man_lab else None,
        "detected_spans": spans,
        "api_mid_boss": game.match["mid_boss"],
    }
    return out


def full_frame(strip: np.ndarray) -> np.ndarray:
    """A 1920x1080 frame with a cached top-bar strip pasted where it was cut from."""
    frame = np.zeros((1080, 1920, 3), np.uint8)
    ox, oy = STRIP_ORIGIN
    frame[oy : oy + strip.shape[0], ox : ox + strip.shape[1]] = strip
    return frame


def latency(game: Game, model: PortraitModel, n: int = 200) -> dict:
    """Wall and CPU time of `read_portrait_state` (12 portraits, both icon boxes) per frame,
    with the machine's load average: on a busy machine the wall-time tail is contention."""
    import os

    layout = PROFILES["dlns_2026"]
    frames = []
    for vt, _ in game.frames[:: max(1, len(game.frames) // n)][:n]:
        img = cv2.imread(str(game.scan_dir / "top" / f"{vt:09.2f}.jpg"))
        if img is not None:
            frames.append(full_frame(img))
    read_portrait_state(frames[0], layout, model)  # warm-up
    times, cpu = [], []
    for f in frames:
        t0, c0 = time.perf_counter(), time.process_time()
        read_portrait_state(f, layout, model)
        times.append((time.perf_counter() - t0) * 1000)
        cpu.append((time.process_time() - c0) * 1000)
    a, c = np.array(times), np.array(cpu)
    return {
        "frames": len(a),
        "ms_median": round(float(np.median(a)), 3),
        "ms_p95": round(float(np.percentile(a, 95)), 3),
        "ms_max": round(float(a.max()), 3),
        "cpu_ms_median": round(float(np.median(c)), 3),
        "cpu_ms_p95": round(float(np.percentile(c, 95)), 3),
        "load_average_1min": round(os.getloadavg()[0], 1),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", action="append", required=True)
    ap.add_argument("--model", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--latency", type=int, default=0, help="frames to time (0: skip)")
    args = ap.parse_args(argv)
    model = PortraitModel.load(args.model) if args.model else PortraitModel.load_default()
    results = []
    for spec in args.game:
        game = load_game(spec)
        r = evaluate_game(game, model)
        if args.latency:
            r["latency"] = latency(game, model, args.latency)
        brief = {k: v for k, v in r.items()}
        brief["hero"] = {k: v for k, v in r["hero"].items() if k != "per_slot"}
        print(json.dumps(brief, indent=1))
        results.append(r)
    if args.json:
        writable_path(Path(args.json)).write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

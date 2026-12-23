"""Fit the dead-portrait classifier on scanned games, labelled from API death intervals.

    uv run python -m dlns_live.tools.train_dead \\
        --game data/scans/kSoLtekXbKk:112691800 [--test <scan dir>:<match id>]

Each game is `<scan dir>:<match id>` (older four-part specs are accepted; the extra parts are
ignored). The frames used are the ones the engine assigns to that match with a trusted game
clock, so a scan that holds several games, pauses or replays labels each frame against the
right game and time. A game whose HUD-slot-to-player mapping cannot be established is
refused. The same match may not appear in both `--game` and `--test`.

Left out of both fitting and scoring, because their label is not known: frames within 2 s of
a death or respawn (HUD and API differ by about a second), and red-marked portraits of a team
holding a Rejuvenator credit (a credit revives in 3 s and such deaths are missing from the
API's `death_details`, though the HUD shows them).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import lightgbm as lgb
import numpy as np

from dlns_live.config import writable_path
from dlns_live.tools import scanio
from dlns_live.tools.labels import (
    death_intervals,
    load_match,
    match_frames,
    slot_map,
    souls_at_snapshots,
    strip_layout,
)
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import FEATURES, MODEL_FILE, DeadClassifier, portrait_features


def game_samples(spec: str, layout_name: str = "dlns_2026"):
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
    slots, cost = slot_map(match, souls_at_snapshots(frames), amber_screen)
    if None in slots.values():
        raise SystemExit(f"{spec}: HUD slots could not be mapped to players; no labels made")
    deaths = death_intervals(match)
    layout = strip_layout(PROFILES[layout_name])
    feats, labels, meta = [], [], []
    for row, t, _ in frames:
        path = scan_dir / "top" / f"{row['video_time_s']:09.2f}.jpg"
        if t < 5 or t > match["duration_s"] - 5 or not path.exists():
            continue
        image = cv2.imread(str(path))
        for screen in ("left", "right"):
            for i in range(6):
                state = "alive"
                for a, b in deaths[slots[screen][i]]:
                    if a + 1 <= t <= b - 2:
                        state = "dead"
                    elif a - 2 < t < b + 3:
                        state = "edge"
                if state == "edge":
                    continue
                f = portrait_features(image, layout, screen, i)
                team = 0 if screen == amber_screen else 1
                if (
                    state == "alive"
                    and f[0] > 0.04
                    and any(
                        b["team_claimed"] == team and 0 <= t - b["destroyed_time_s"] <= 200
                        for b in match["mid_boss"]
                    )
                ):
                    continue
                feats.append(f)
                labels.append(state == "dead")
                meta.append((row["video_time_s"], screen, i))
    info = {
        "scan": scan,
        "match_id": int(match_id),
        "amber_screen": amber_screen,
        "frames": len(frames),
        "slot_map": slots,
        "slot_cost": cost,
        "n": len(labels),
        "n_dead": int(sum(labels)),
    }
    return np.array(feats), np.array(labels), meta, info


def score(model: DeadClassifier, feats, labels, threshold: float = 0.5) -> dict:
    pred = model.predict_many(feats) >= threshold
    tp = int((pred & labels).sum())
    return {
        "n": len(labels),
        "n_dead": int(labels.sum()),
        "precision": round(tp / max(int(pred.sum()), 1), 4),
        "recall": round(tp / max(int(labels.sum()), 1), 4),
    }


def fit(feats, labels) -> DeadClassifier:
    params = {
        "objective": "binary",
        "learning_rate": 0.08,
        "num_leaves": 8,
        "max_depth": 4,
        "min_data_in_leaf": 20,
        "feature_fraction": 0.8,
        "seed": 7,
        "verbose": -1,
        "deterministic": True,
        "force_row_wise": True,
    }
    data = lgb.Dataset(feats, label=labels.astype(int), feature_name=list(FEATURES))
    return DeadClassifier(lgb.train(params, data, num_boost_round=150))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", action="append", required=True)
    ap.add_argument("--test", action="append", default=[])
    ap.add_argument("--out", default=str(Path(__file__).parents[1] / "vision" / MODEL_FILE))
    ap.add_argument("--report", default=None, help="write training and held-out scores as JSON")
    args = ap.parse_args(argv)

    def match_of(spec: str) -> int:
        return int(spec.split(":")[1])

    both = {match_of(g) for g in args.game} & {match_of(g) for g in args.test}
    if both:
        raise SystemExit(f"match {sorted(both)} is in both --game and --test: not held out")
    out_path = writable_path(args.out)
    report_path = writable_path(args.report) if args.report else None
    parts = [game_samples(g) for g in args.game]
    feats = np.vstack([p[0] for p in parts])
    labels = np.concatenate([p[1] for p in parts])
    model = fit(feats, labels)
    report = {
        "label_source": "api",
        "trained_on": [p[3] for p in parts],
        "split": "by match: no match is in both sets; frames chosen by the engine's match "
        "segment and trusted clock",
        "train": score(model, feats, labels),
        "held_out": [],
    }
    print("train", report["train"])
    for spec in args.test:
        f, y, _, info = game_samples(spec)
        result = score(model, f, y)
        print("test", info["match_id"], "slot_cost", info["slot_cost"], result)
        report["held_out"].append({**info, **result})
    out_path.write_text(model.booster.model_to_string())
    print("wrote", out_path)
    if report_path:
        report_path.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

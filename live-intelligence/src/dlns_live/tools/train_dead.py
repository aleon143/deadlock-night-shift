"""Fit the dead-portrait classifier on scanned games, labelled from API death intervals.

    uv run python -m dlns_live.tools.train_dead \\
        --game data/scans/kSoLtekXbKk:112691800:928:left [--test <game>]

Each game is `<scan dir>:<match id>:<video time of clock 0:00>:<screen side of amber>`.
The offset is used only to find the API snapshot frames for the slot mapping; labels use the
clock read on each frame. Left out of both fitting and scoring, because their label is not
known: frames within 2 s of a death or respawn (HUD and API differ by about a second), and
red-marked portraits of a team holding a Rejuvenator credit (a credit revives in 3 s and such
deaths are missing from the API's `death_details`, though the HUD shows them).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import lightgbm as lgb
import numpy as np

from dlns_live.tools.labels import death_intervals, load_match, slot_map, strip_layout
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import FEATURES, MODEL_FILE, DeadClassifier, portrait_features


def game_samples(spec: str, layout_name: str = "dlns_2026"):
    scan, match_id, offset, amber_screen = spec.split(":")
    scan_dir, offset_s = Path(scan), float(offset)
    match = load_match(int(match_id))
    lines = (scan_dir / "obs.jsonl").read_text().splitlines()
    obs = [json.loads(line) for line in lines]
    by_t = {round(o["video_time_s"] - offset_s): o for o in obs if o["in_game"]}
    snaps = {
        t: {s: [x["value"] for x in by_t[t]["player_souls"][s]] for s in ("left", "right")}
        for t in (180, 360, 540, 720, 900)
        if t in by_t
    }
    slots, cost = slot_map(match, snaps, amber_screen)
    deaths = death_intervals(match)
    layout = strip_layout(PROFILES[layout_name])
    feats, labels, meta = [], [], []
    # Label by the clock read on the frame itself: a pause shifts video time against game
    # time, so a fixed offset is only right until the first pause.
    clock = {
        round(o["video_time_s"], 2): o["clock"]["value"]
        for o in obs
        if o["in_game"] and o.get("clock")
    }
    for path in sorted((scan_dir / "top").glob("*.jpg")):
        t = clock.get(round(float(path.stem), 2))
        if t is None or t < 5 or t > match["duration_s"] - 5:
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
                meta.append((float(path.stem), screen, i))
    info = {
        "scan": scan,
        "match_id": int(match_id),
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

    parts = [game_samples(g) for g in args.game]
    feats = np.vstack([p[0] for p in parts])
    labels = np.concatenate([p[1] for p in parts])
    model = fit(feats, labels)
    report = {
        "label_source": "api",
        "trained_on": [p[3] for p in parts],
        "train": score(model, feats, labels),
        "held_out": [],
    }
    print("train", report["train"])
    for spec in args.test:
        f, y, _, info = game_samples(spec)
        result = score(model, f, y)
        print("test", info["match_id"], "slot_cost", info["slot_cost"], result)
        report["held_out"].append({**info, **result})
    Path(args.out).write_text(model.booster.model_to_string())
    print("wrote", args.out)
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

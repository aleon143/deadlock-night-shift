"""Tier 3 on video: the model fed from the replay with and without the minimap reader,
against the same model on the API's values (label_source = api; nothing hand-verified).

For every game in `eval_killfeed.GAMES` (plus any `--extra scan:match`), reports the tier the
video side reached, the probability difference from the API, and how often each objective
count read off the minimap equals the API's count at the same snapshot.

    uv run python scripts/tier3_on_video.py --out data/eval/tier3_on_video.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dlns_live.config import DATA_ROOT, MODELS_ROOT, writable_path
from dlns_live.eval.model_on_video import compare
from dlns_live.ml.inference import load_model
from dlns_live.tools.eval_killfeed import GAMES

OBJECTIVES = ("guardians_lost", "walkers_lost", "base_lost", "mid_boss")


def objective_agreement(rows: list[dict]) -> dict:
    out: dict = {}
    for key in OBJECTIVES:
        pairs = [
            (r["video"].get(f"{s}_{key}"), r["api"].get(f"{s}_{key}"))
            for r in rows
            if r["video"] is not None
            for s in ("amber", "sapphire")
        ]
        read = [(v, a) for v, a in pairs if v is not None and a is not None]
        out[key] = {
            "side_snapshots": len(pairs),
            "read": len(read),
            "equal": sum(v == a for v, a in read),
            "off": sorted({(a, v) for v, a in read if v != a}),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(MODELS_ROOT / "current"))
    ap.add_argument("--extra", nargs="*", default=[], help="scan:match pairs")
    ap.add_argument("--out", default=None)
    ap.add_argument("--only-extra", action="store_true", help="skip the GAMES list")
    args = ap.parse_args()
    model = load_model(args.model)
    games = [] if args.only_extra else [(scan, mid) for mid, (scan, _, _) in GAMES.items()]
    games += [(e.split(":")[0], int(e.split(":")[1])) for e in args.extra]
    result = []
    for scan, mid in games:
        scan_dir = Path(DATA_ROOT) / "scans" / scan
        entry: dict = {"scan": scan, "match_id": mid}
        for mm in (False, True):
            r = compare(scan_dir, mid, model, minimap=mm)
            entry["minimap" if mm else "no_minimap"] = r["summary"]
            if mm:
                entry["objectives"] = objective_agreement(r["rows"])
        result.append(entry)
        s0, s1 = entry["no_minimap"], entry["minimap"]
        print(
            mid,
            "tiers",
            s0["tier_video_counts"],
            "->",
            s1["tier_video_counts"],
            "median",
            s0["abs_diff_p"]["median"],
            "->",
            s1["abs_diff_p"]["median"],
            "ll video",
            s0["log_loss_same_snapshots"]["video"],
            "->",
            s1["log_loss_same_snapshots"]["video"],
            "api",
            s1["log_loss_same_snapshots"]["api"],
            flush=True,
        )
        for k, v in entry["objectives"].items():
            print("   ", k, f"{v['equal']}/{v['read']} of {v['side_snapshots']}", v["off"])
    if args.out:
        writable_path(args.out).write_text(json.dumps(result, indent=1, default=list))


if __name__ == "__main__":
    main()

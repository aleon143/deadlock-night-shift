"""The win model fed with what the engine read from video, against the same model fed with
the API's values for the same moments (label_source = api).

The model was only ever scored on API values. This measures how much reading the inputs off
the broadcast changes its output: at each API stats snapshot of a match, the engine's
features on the frame at that game time are put next to the API features of that snapshot,
and both are run through one model. A handful of matches cannot measure accuracy; the
per-snapshot difference in probability is the useful number.

    uv run python -m dlns_live.eval.model_on_video data/scans/qp0mpcj7qYs --match 109111762
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

from dlns_live.config import MODELS_ROOT, writable_path
from dlns_live.eval.cv_eval import run_engine
from dlns_live.eval.no_early_death import check
from dlns_live.ml.features import (
    ALL_FEATURE_KEYS,
    extra_state_at,
    normalize_match,
    snapshot_indices,
    snapshot_rows,
)
from dlns_live.ml.inference import load_model
from dlns_live.tools.labels import load_match

NEAREST_S = 2  # the engine's frame may sit up to this far before the snapshot time
COMPARED = (
    "souls",
    "kills",
    "alive",
    "souls_180s",
    "kills_180s",
    "guardians_lost",
    "walkers_lost",
    "base_lost",
    "mid_boss",
    "souls_top_share",
    "souls_spread",
    "dead_s",
    "rejuv_active",
)


def _log_loss(p: float, label: int) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -math.log(p if label == 1 else 1 - p)


def compare(scan_dir: Path, match_id: int, model, *, minimap: bool = False) -> dict:
    _, ticks = run_engine(scan_dir, minimap=minimap)
    live = {
        t.clock.game_time_s: t
        for t in ticks
        if t.match is not None
        and t.match.match_id == match_id
        and t.clock.game_time_s is not None
        and t.phase == "in_game"
        and t.features is not None  # usable frames only (Codex extras r1 #12)
    }
    payload = load_match(match_id)
    state = next(
        (t.match for t in reversed(ticks) if t.match is not None and t.match.match_id == match_id),
        None,
    )
    rows = snapshot_rows(payload)
    norm = normalize_match(payload)
    extra = {int(norm.snapshot_times[i]): extra_state_at(norm, i) for i in snapshot_indices(norm)}
    out_rows = []
    for row in rows:
        ts = int(row["game_time_s"])
        # Never a frame after the snapshot: a death in between would reach the video early.
        tick = next((live[ts - d] for d in range(NEAREST_S + 1) if ts - d in live), None)
        api_features = {k: v for k, v in row.items() if k in ALL_FEATURE_KEYS}
        api_pred = model.predict(api_features)
        entry: dict = {
            "game_time_s": ts,
            "label": row["label"],
            "p_api": round(api_pred.p_amber, 4),
            "tier_api": api_pred.tier,
            "p_video": None,
            "tier_video": None,
            "video": None,
            "api": {
                f"{s}_{k}": (row | extra.get(ts, {})).get(f"{s}_{k}")
                for s in ("amber", "sapphire")
                for k in COMPARED
            },
        }
        if tick is not None:
            vid = model.predict(tick.features)
            # The same API values through the tier the video side could use: separates
            # measurement error from the fallback to a lower tier (Codex extras r1 #13).
            same = model.predict(api_features, max_tier=vid.tier)
            entry |= {
                "frame_game_time_s": tick.clock.game_time_s,
                "frame_video_time_s": tick.video_time_s,
                "offset_s": tick.clock.game_time_s - ts,
                "p_video": round(vid.p_amber, 4),
                "p_api_same_tier": round(same.p_amber, 4),
                "tier_video": vid.tier,
                "video": {
                    f"{s}_{k}": tick.features.get(f"{s}_{k}")
                    for s in ("amber", "sapphire")
                    for k in COMPARED
                },
            }
        out_rows.append(entry)

    both = [r for r in out_rows if r["p_video"] is not None]
    diffs = [abs(r["p_video"] - r["p_api"]) for r in both]
    same = [abs(r["p_video"] - r["p_api_same_tier"]) for r in both]
    summary = {
        "match_id": match_id,
        "label_source": "api",
        "minimap": minimap,
        "no_early_death": check(bool(state and state.assumes_no_early_death), payload),
        "model_version": model.model_version,
        "snapshots": len(out_rows),
        "with_video_prediction": len(both),
        "abs_diff_p": {
            "median": round(statistics.median(diffs), 4) if diffs else None,
            "max": round(max(diffs), 4) if diffs else None,
            "over_0.10": sum(d > 0.10 for d in diffs),
        },
        "abs_diff_p_same_tier": {
            "median": round(statistics.median(same), 4) if same else None,
            "max": round(max(same), 4) if same else None,
        },
        "frame_offsets_s": sorted({r["offset_s"] for r in both}),
        "tier_video_counts": {
            str(k): sum(r["tier_video"] == k for r in both)
            for k in sorted({r["tier_video"] for r in both})
        },
        "log_loss_same_snapshots": {
            "api": round(statistics.mean(_log_loss(r["p_api"], r["label"]) for r in both), 4)
            if both
            else None,
            "video": round(statistics.mean(_log_loss(r["p_video"], r["label"]) for r in both), 4)
            if both
            else None,
        },
    }
    return {"summary": summary, "rows": out_rows}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("scan")
    ap.add_argument("--match", type=int, required=True)
    ap.add_argument("--model", default=str(MODELS_ROOT / "current"))
    ap.add_argument("--json", default=None)
    ap.add_argument("--minimap", action="store_true", help="read the saved minimap crops (tier 3)")
    args = ap.parse_args(argv)
    result = compare(Path(args.scan), args.match, load_model(args.model), minimap=args.minimap)
    print(json.dumps(result["summary"], indent=1))
    if args.json:
        writable_path(args.json).write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()

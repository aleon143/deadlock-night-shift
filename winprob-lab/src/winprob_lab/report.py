"""What a candidate would change on the site, and where it is better or worse than v5.

    uv run python -m winprob_lab.report C3

Reads ``models/<name>.json`` and the Night Shift dataset; writes ``results/report-<name>.json``.
Charts are compared as the site would draw them: v5 with its frozen slope against the candidate
with its Night Shift slope, the 0:00 prior of 50 % included. Accuracy by minute and reliability
come from the walk-forward (slopes fitted on the past only).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import numpy as np
import pandas as pd

from winprob_lab import evaluate, model
from winprob_lab.dataset import load
from winprob_lab.paths import LAB_ROOT, REPO_ROOT

V5_JSON = REPO_ROOT / "src" / "dlns" / "winprob" / "v5.json"
KEY_MOMENT_MIN = 0.10  # the site lists swings of at least 10 points
COMEBACK_MAX = 25  # team pages: a comeback is a win after the chance fell to 25 % or less


def load_candidate(name: str) -> tuple[model.Logistic, float]:
    data = json.loads((LAB_ROOT / "models" / f"{name}.json").read_text())
    fitted = model.Logistic(
        tuple(data["advantage"]), np.asarray(data["coef"], float), np.asarray(data["scale"], float)
    )
    return fitted, float(data["calibration"]["a"])


def curves(frame: pd.DataFrame, p: np.ndarray) -> dict[int, np.ndarray]:
    """Per match: amber's chance at 0:00 (the prior) and at every snapshot, in time order."""
    out = {}
    ordered = frame.assign(p=p).sort_values(["match_id", "game_time_s"])
    for match_id, rows in ordered.groupby("match_id", sort=False):
        out[int(match_id)] = np.concatenate([[0.5], rows["p"].to_numpy()])
    return out


def key_moments(curve: np.ndarray) -> list[int]:
    """Start indices of the up to three largest swings of at least 10 points, largest first."""
    swings = np.abs(np.diff(curve))
    order = sorted(range(len(swings)), key=lambda i: (-swings[i], i))
    return [i for i in order if swings[i] >= KEY_MOMENT_MIN][:3]


def winner_low(curve: np.ndarray, amber_won: bool) -> int:
    """The winner's lowest chance in whole percent, with the site's rounding."""
    amber = np.round(np.round(curve, 4) * 100).astype(int)
    return int(amber.min() if amber_won else (100 - amber).min())


def compare_charts(frame: pd.DataFrame, p_old: np.ndarray, p_new: np.ndarray) -> dict[str, Any]:
    old, new = curves(frame, p_old), curves(frame, p_new)
    label = frame.groupby("match_id")["label"].first()
    status = frame.groupby("match_id")["status"].first()
    diff = np.abs(p_new - p_old)
    per_match = pd.Series(diff).groupby(frame["match_id"].to_numpy()).max()
    same_top, same_set, swing_old, swing_new, rough_old, rough_new = [], [], [], [], [], []
    comeback: dict[str, list[int]] = {"old": [], "new": []}
    for match_id, curve in old.items():
        other = new[match_id]
        a, b = key_moments(curve), key_moments(other)
        same_top.append(a[:1] == b[:1])
        same_set.append(set(a) == set(b))
        swing_old.append(np.abs(np.diff(curve)).max())
        swing_new.append(np.abs(np.diff(other)).max())
        rough_old.append(np.abs(np.diff(curve)).mean())
        rough_new.append(np.abs(np.diff(other)).mean())
        if status[match_id] == "eligible":
            won = bool(label[match_id] == 1)
            comeback["old"].append(winner_low(curve, won))
            comeback["new"].append(winner_low(other, won))
    low_old, low_new = np.array(comeback["old"]), np.array(comeback["new"])
    was, now = low_old <= COMEBACK_MAX, low_new <= COMEBACK_MAX
    top20_old = set(np.argsort(low_old, kind="stable")[:20])
    top20_new = set(np.argsort(low_new, kind="stable")[:20])
    swing_rank = pd.Series(swing_old).corr(pd.Series(swing_new), method="spearman")
    return {
        "matches": len(old),
        "points": len(diff),
        "rms_shift_points": float(np.sqrt(np.mean(diff**2)) * 100),
        "median_shift_points": float(np.median(diff) * 100),
        "p95_shift_points": float(np.percentile(diff, 95) * 100),
        "max_shift_points": float(diff.max() * 100),
        "share_points_moving_5": float((diff >= 0.05).mean()),
        "share_points_moving_10": float((diff >= 0.10).mean()),
        "share_matches_with_a_point_moving_5": float((per_match >= 0.05).mean()),
        "share_matches_with_a_point_moving_10": float((per_match >= 0.10).mean()),
        "share_points_changing_favourite": float(((p_old > 0.5) != (p_new > 0.5)).mean()),
        "same_largest_key_moment": float(np.mean(same_top)),
        "same_key_moment_set": float(np.mean(same_set)),
        "biggest_swing_mean_points": [
            float(np.mean(swing_old) * 100),
            float(np.mean(swing_new) * 100),
        ],
        "biggest_swing_rank_correlation": float(swing_rank),
        "biggest_swing_top10_shared": len(
            set(np.argsort(swing_old)[-10:]) & set(np.argsort(swing_new)[-10:])
        ),
        "mean_step_points": [float(np.mean(rough_old) * 100), float(np.mean(rough_new) * 100)],
        "eligible_matches": len(low_old),
        "comebacks_old": int(was.sum()),
        "comebacks_new": int(now.sum()),
        "comebacks_gained": int((~was & now).sum()),
        "comebacks_lost": int((was & ~now).sum()),
        "biggest_comeback_top20_shared": len(top20_old & top20_new),
        "winner_low_mean_abs_change_points": float(np.abs(low_new - low_old).mean()),
    }


def reliability(y: np.ndarray, p: np.ndarray) -> list[dict[str, Any]]:
    index = np.minimum((p * 10).astype(int), 9)
    return [
        {
            "bin": f"{b / 10:.1f}-{(b + 1) / 10:.1f}",
            "rows": int((index == b).sum()),
            "predicted": float(p[index == b].mean()),
            "amber_won": float(y[index == b].mean()),
        }
        for b in range(10)
        if (index == b).any()
    ]


def examples(frame: pd.DataFrame, p_old: np.ndarray, p_new: np.ndarray, names: tuple[str, ...],
             count: int = 4) -> list[dict[str, Any]]:  # fmt: skip
    """The points where the two models disagree most, one per match, with the inputs behind
    the candidate's new advantages."""
    table = frame.assign(old=p_old, new=p_new, shift=np.abs(p_new - p_old))
    picks = table.sort_values("shift", ascending=False).drop_duplicates("match_id").head(count)
    extra = [n for n in names if n not in model.V5]
    out = []
    for _, row in picks.iterrows():
        get = lambda key, row=row: np.asarray([row[key]], dtype=float)  # noqa: E731
        shown = {n: float(model.ADVANTAGES[n][0](get)[0]) for n in ("soul_lr", *extra)}
        out.append(
            {
                "match_id": int(row["match_id"]),
                "minute": round(float(row["game_time_s"]) / 60, 1),
                "amber_souls": int(row["amber_souls"]),
                "sapphire_souls": int(row["sapphire_souls"]),
                "v5": round(float(row["old"]), 3),
                "candidate": round(float(row["new"]), 3),
                "amber_won": bool(row["label"] == 1),
                "advantages": {k: round(v, 3) for k, v in shown.items()},
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("name")
    args = parser.parse_args(argv)
    ns = load("nightshift")
    v5, v5_slope = model.load_v5(V5_JSON)
    cand, cand_slope = load_candidate(args.name)
    z_old, z_new = v5.score(ns), cand.score(ns)
    p_old, p_new = model.sigmoid(v5_slope * z_old), model.sigmoid(cand_slope * z_new)
    out: dict[str, Any] = {
        "candidate": args.name,
        "slopes": {"v5_frozen": v5_slope, "candidate_all_night_shift": cand_slope},
        "charts": compare_charts(ns, p_old, p_new),
        "examples": examples(ns, p_old, p_new, cand.names),
    }
    scored, _ = evaluate.walk_forward(ns, {"B0": z_old, args.name: z_new})
    y = scored["label"].to_numpy(dtype=float)
    probs = {"B0": scored["p_B0"].to_numpy(), args.name: scored[f"p_{args.name}"].to_numpy()}
    out["walk_forward_by_minute"] = evaluate.by_minute(scored, probs)
    out["walk_forward_reliability"] = {k: reliability(y, p) for k, p in probs.items()}
    # Coefficients as effects: logit per unit of each advantage at 5, 20 and 35 minutes.
    effects = {}
    for i, name in enumerate(cand.names):
        per_time = {}
        for minute in (5, 20, 35):
            w = model.time_weights(minute * 60.0)
            per_time[str(minute)] = float(
                cand_slope
                * sum(w[k] * cand.coef[3 * i + k] / cand.scale[3 * i + k] for k in range(3))
            )
        effects[name] = per_time
    out["logit_per_unit"] = effects
    path = LAB_ROOT / "results" / f"report-{args.name}.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

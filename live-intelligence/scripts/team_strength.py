"""Walk-forward test of team strength (docs/reports/team-strength.md, plan in section 1).

uv run python scripts/team_strength.py --out data/eval/team_strength.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from dlns_live.config import MODELS_ROOT, writable_path
from dlns_live.ml.context import ContextModel, TeamRatings, games_from_context_frame, with_end_times
from dlns_live.ml.context_fit import context_arrays, match_context, tune_elo_games
from dlns_live.ml.evaluate import auc, ece
from dlns_live.ml.inference import load_model
from dlns_live.ml.model import _sigmoid, fit_context_head
from dlns_live.ml.splits import chrono_split
from dlns_live.ml.train import load_dataset

BLOCKS, BURN_IN, C, N_BOOT, SEED = 10, 2, 10.0, 10_000, 7
NAMES = ("elo_diff",)
MINUTES = ((0, 5), (5, 10), (10, 16), (16, 26), (26, 999))


def losses(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def blocks_of(frame: pd.DataFrame) -> np.ndarray:
    order = frame.groupby("group")["start_time"].min().sort_values(kind="stable").index
    return frame["group"].map({g: i * BLOCKS // len(order) for i, g in enumerate(order)}).to_numpy()


def walk(
    frame: pd.DataFrame, ctx: pd.DataFrame, tiers: dict, *, refresh: str = "game",
    cap: float | None = None, burn_in: int = BURN_IN,
) -> tuple[pd.DataFrame, list[dict]]:  # fmt: skip
    """Held-out predictions of both arms for blocks ``burn_in`` and later. ``refresh``: held
    ratings know every result before the game, or before its series, or before its block.
    ``cap``: largest rating gap used, in Elo points. The planned test has the defaults."""
    games = games_from_context_frame(ctx)
    teams = {t for g in games for t in (g.amber_team, g.sapphire_team) if t}
    block = blocks_of(frame)
    ends = frame["start_time"] + frame["duration_s"]
    out, info = [], []
    first = frame.groupby("group")["start_time"].min()
    series_of = frame.groupby("match_id")["group"].first()
    for b in range(burn_in, BLOCKS):
        held = frame[block == b]
        cutoff = int(held["start_time"].min())
        fit = frame[(block < b) & (ends < cutoff)]
        past = [g for g in games if g.available_at < cutoff]
        elo, _ = tune_elo_games(past)

        def features(source, rows, elo=elo):
            ratings = TeamRatings(source, elo["k"], elo["half_life_days"])
            model = ContextModel(ratings=ratings, heroes=None, ranked=None, known_teams=teams)
            wanted = ctx[ctx["match_id"].isin(rows["match_id"])]
            if refresh == "series":
                wanted = wanted.assign(start_time=wanted["match_id"].map(series_of).map(first))
            return rows[["match_id"]].merge(match_context(model, wanted), on="match_id", how="left")

        c_fit = context_arrays(features(past, fit), NAMES)
        c_held = context_arrays(features(past if refresh == "block" else games, held), NAMES)
        if cap is not None:
            c_fit, c_held = (
                {k: np.clip(v, -cap / 400, cap / 400) for k, v in c.items()}
                for c in (c_fit, c_held)
            )
        kept = held[["match_id", "group", "start_time", "game_time_s", "label"]].copy()
        kept["elo_diff"], kept["block"] = c_held["elo_diff"], b
        weights = {}
        for t, model in tiers.items():
            d, h = model.derive_frame(fit), model.derive_frame(held)
            z, tmin = model.score(d), np.asarray(d["tmin"], float)
            zh, th = model.score(h), np.asarray(h["tmin"], float)
            y = fit["label"].to_numpy(float)
            base = fit_context_head(z, tmin, {}, y, (), C)
            head = fit_context_head(z, tmin, c_fit, y, NAMES, C)
            kept[f"without_{t}"] = _sigmoid(base.logit(zh, th, {}))
            kept[f"with_{t}"] = _sigmoid(head.logit(zh, th, c_held))
            weights[t] = {"a_without": base.a, "a_with": head.a, "elo": list(map(float, head.coef))}
        out.append(kept)
        info.append(
            {"block": b, "fit_matches": int(fit["match_id"].nunique()),
             "held_matches": int(held["match_id"].nunique()), "k": elo["k"],
             "half_life_days": elo["half_life_days"], "weights": weights}
        )  # fmt: skip
    return pd.concat(out, ignore_index=True), info


def paired(rows: pd.DataFrame, a: str, b: str) -> dict:
    """Mean log loss of ``a`` minus ``b`` and its interval over resampled series."""
    y = rows["label"].to_numpy(float)
    la, lb = losses(y, rows[a].to_numpy()), losses(y, rows[b].to_numpy())
    g = pd.DataFrame({"g": rows["group"].to_numpy(), "d": la - lb, "n": 1}).groupby("g").sum()
    d, n = g["d"].to_numpy(), g["n"].to_numpy()
    pick = np.random.default_rng(SEED).integers(0, len(g), (N_BOOT, len(g)))
    boot = d[pick].sum(1) / n[pick].sum(1)
    return {
        "matches": int(rows["match_id"].nunique()), "series": len(g), "rows": len(rows),
        "log_loss": [float(la.mean()), float(lb.mean())], "diff": float((la - lb).mean()),
        "ci95": [float(x) for x in np.quantile(boot, [0.025, 0.975])],
        "auc": [auc(y, rows[a].to_numpy()), auc(y, rows[b].to_numpy())],
        "ece": [ece(y, rows[a].to_numpy()), ece(y, rows[b].to_numpy())],
    }  # fmt: skip


def variants(frame: pd.DataFrame, ctx: pd.DataFrame, tiers: dict, reported: set) -> None:
    """Chosen after the result was known (independent check): these decide nothing."""
    two = {2: tiers[2]}
    teams = ctx.set_index("match_id")[["amber_team", "sapphire_team"]]
    for name, kw in {
        "as planned": {},
        "ratings before the series": {"refresh": "series"},
        "ratings before the block": {"refresh": "block"},
        "gap at most 300": {"cap": 300.0},
        "before the series, at most 300": {"refresh": "series", "cap": 300.0},
        "learn from 3 blocks": {"burn_in": 3},
        "learn from 4 blocks": {"burn_in": 4},
    }.items():
        rows, _ = walk(frame, ctx, two, **kw)
        cloud9 = rows["match_id"].map((teams == "cloud9").any(axis=1))
        for part, x in {
            "all": rows,
            "not reported before": rows[~rows["match_id"].isin(reported)],
            "without cloud9": rows[~cloud9],
        }.items():
            r = paired(x, "with_2", "without_2")
            print(f"{name:32} {part:20} n={r['matches']:3} {r['diff']:+.4f} "
                  f"[{r['ci95'][0]:+.4f}, {r['ci95'][1]:+.4f}]")  # fmt: skip
        f = rows.sort_values("game_time_s").groupby("match_id").first()
        p = np.maximum(f["with_2"], 1 - f["with_2"])
        won = np.where(f["with_2"] > 0.5, f["label"], 1 - f["label"])
        for lo in (0.8, 0.85):
            k = (p > lo).to_numpy()
            print(f"    first snapshot over {lo}: {k.sum()} matches, shown {p[k].mean():.2f}, "
                  f"won {won[k].mean():.2f}, highest {p.max():.2f}")  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="dlns_f4")
    ap.add_argument("--out", required=True)
    ap.add_argument("--variants", action="store_true", help="after the planned test: section 3")
    args = ap.parse_args()
    frame = load_dataset(args.data)[0]
    ctx = load_dataset(args.data.replace("dlns", "dlns_context"))[0]
    ctx = with_end_times(ctx, frame)
    old = load_dataset("dlns_f3")[0]
    split = chrono_split(old, (0.6, 0.2))
    reported = set(split.val["match_id"]) | set(split.test["match_id"])
    shipped = load_model(MODELS_ROOT / "v6")
    tiers = {t: shipped.bundle.tiers[t] for t in (1, 2, 3)}
    if args.variants:
        variants(frame, ctx, tiers, reported)
        return
    rows, info = walk(frame, ctx, tiers)
    rows["v6_2"] = [
        shipped.predict(r, max_tier=2).p_amber
        for r in frame.set_index(["match_id", "game_time_s"])
        .loc[list(zip(rows["match_id"], rows["game_time_s"], strict=True))]
        .reset_index()
        .to_dict("records")
    ]
    new = ~rows["match_id"].isin(set(old["match_id"]))
    minute = rows["game_time_s"] / 60
    parts = {
        "all": rows,
        "not reported before": rows[~rows["match_id"].isin(reported)],
        "old validation": rows[rows["match_id"].isin(set(split.val["match_id"]))],
        "old test": rows[rows["match_id"].isin(set(split.test["match_id"]))],
        "new": rows[new],
        "ratings differ": rows[rows["elo_diff"] != 0],
    } | {f"minute {a}-{b}": rows[(minute >= a) & (minute < b)] for a, b in MINUTES}
    result = {
        "folds": info,
        "with minus without": {
            name: {t: paired(part, f"with_{t}", f"without_{t}") for t in tiers}
            for name, part in parts.items()
        },
        "new, with minus v6": paired(rows[new], "with_2", "v6_2"),
    }
    d = result["with minus without"]
    result["rule"] = {
        "interval below 0 at tiers 1 and 2": all(d["all"][t]["ci95"][1] < 0 for t in (1, 2)),
        "below 0 where not reported before": all(
            d["not reported before"][t]["diff"] < 0 for t in (1, 2)
        ),
    }
    out = writable_path(Path(args.out))
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    rows.to_parquet(out.with_suffix(".parquet"), index=False)
    for f in info:
        print({k: v for k, v in f.items() if k != "weights"}, f["weights"][2])
    for name, by_tier in d.items():
        for t, r in by_tier.items():
            lo, hi = r["ci95"]
            print(f"{name:20} tier {t} n={r['matches']:3} ({r['series']} series) "
                  f"{r['log_loss'][1]:.4f} -> {r['log_loss'][0]:.4f}  {r['diff']:+.4f} "
                  f"[{lo:+.4f}, {hi:+.4f}]  AUC {r['auc'][1]:.3f} -> {r['auc'][0]:.3f}  "
                  f"ECE {r['ece'][1]:.3f} -> {r['ece'][0]:.3f}")  # fmt: skip
    print("new against v6:", result["new, with minus v6"])
    print("rule:", result["rule"])


if __name__ == "__main__":
    main()

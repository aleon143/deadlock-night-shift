"""Steps 2 to 5 of the plan (docs/research/winprob-next.md): everything except the fresh test.

    uv run python -m winprob_lab.run_dev            # logistic candidates, Night Shift walk-forward
    uv run --group gbm python -m winprob_lab.run_dev --tree   # plus the tree diagnostic

Writes ``results/dev.json`` and the final coefficients ``models/<name>.json``. Reads the
development days of the ranked download and the Night Shift archive, never the fresh days.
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

# v5's own cut times (first start in its tune and test splits; checked in the copied dataset).
CUT_TUNE = 1793707640  # 2026-11-03 12:07:20 UTC
CUT_CHECK = 1796443753  # 2026-12-05 04:09:13 UTC
C_GRID = (0.01, 0.1, 1.0, 10.0, 100.0)
HALF_LIFE_S = 30 * 86400.0
V5_JSON = REPO_ROOT / "src" / "dlns" / "winprob" / "v5.json"
RESULTS = LAB_ROOT / "results"
MODELS = LAB_ROOT / "models"
SCHEMES = ("rows", "matches", "rows+recent", "matches+recent")

RICH_COLUMNS = tuple(
    f"{side}_{key}"
    for side in ("amber", "sapphire")
    for key in ("levels", "health", "boss_damage", "hero_damage", "damage_taken", "healing",
                "farm", "denies", "assists")
)  # fmt: skip


def prepare_ranked(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Drop games with a leaver (v5's rule) and games with an unknown rich value."""
    matches = frame["match_id"].nunique()
    kept = frame[frame["abandons"] == 0]
    after_leavers = kept["match_id"].nunique()
    incomplete = kept.loc[kept[list(RICH_COLUMNS)].isna().any(axis=1), "match_id"].unique()
    kept = kept[~kept["match_id"].isin(incomplete)].reset_index(drop=True)
    return kept, {
        "downloaded": int(matches),
        "with_leaver": int(matches - after_leavers),
        "rich_value_missing": len(incomplete),
        "used": int(kept["match_id"].nunique()),
    }


def row_weights(frame: pd.DataFrame, scheme: str) -> np.ndarray | None:
    """``rows`` (v5), ``matches``, ``rows+recent`` or ``matches+recent``."""
    weights = np.ones(len(frame))
    if scheme.startswith("matches"):
        weights = weights / frame.groupby("match_id")["match_id"].transform("size").to_numpy()
    if scheme.endswith("recent"):
        age = frame["start_time"].max() - frame["start_time"].to_numpy()
        weights = weights * 0.5 ** (age / HALF_LIFE_S)
    return None if scheme == "rows" else weights


def y_of(frame: pd.DataFrame) -> np.ndarray:
    return frame["label"].to_numpy(dtype=float)


def tune_c(
    fit: pd.DataFrame, tune: pd.DataFrame, names: tuple[str, ...], scheme: str
) -> tuple[float, dict[str, float]]:
    losses = {}
    for c in C_GRID:
        z = model.fit(fit, names, c, row_weights(fit, scheme)).score(tune)
        losses[str(c)] = evaluate.log_loss(y_of(tune), model.sigmoid(z))
    best = min(C_GRID, key=lambda c: losses[str(c)])
    return best, losses


def ci(frame: pd.DataFrame, p: np.ndarray) -> dict[str, float]:
    return evaluate.mean_ci(frame["group"].to_numpy(), evaluate.row_loss(y_of(frame), p))


def tree_scores(
    fit: pd.DataFrame, tune: pd.DataFrame, others: list[pd.DataFrame]
) -> tuple[list[np.ndarray], dict[str, Any]]:
    """LightGBM on the advantages plus symmetric context, original and mirrored rows, monotone
    where the logistic is constrained; scored as ``(f(x) - f(mirror x)) / 2`` (research design).
    """
    import lightgbm as lgb

    names = model.TREE

    def matrix(frame: pd.DataFrame, mirror: bool = False) -> np.ndarray:
        get = model.frame_getter(frame)
        sign = -1.0 if mirror else 1.0
        sym = [
            get("game_time_s") / 60.0,
            (get("amber_souls") + get("sapphire_souls")) / 1000.0,
            get("amber_kills") + get("sapphire_kills"),
            sum(get(f"{s}_{k}") for s in ("amber", "sapphire")
                for k in ("guardians_lost", "walkers_lost", "base_lost", "patron_lost")),
            get("amber_levels") + get("sapphire_levels"),
        ]  # fmt: skip
        return np.column_stack([sign * model.advantages(get, names), *sym])

    def both(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        y = y_of(frame)
        return np.vstack([matrix(frame), matrix(frame, True)]), np.concatenate([y, 1 - y])

    params = {
        "objective": "binary", "learning_rate": 0.05, "num_leaves": 15, "feature_fraction": 0.9,
        "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 10.0, "verbosity": -1,
        "deterministic": True, "force_row_wise": True, "num_threads": 4, "seed": 7,
        "min_data_in_leaf": 400,
        "monotone_constraints": [int(model.ADVANTAGES[n][1]) for n in names] + [0] * 5,
    }  # fmt: skip
    x_fit, y_fit = both(fit)
    x_tune, y_tune = both(tune)
    booster = lgb.train(
        params,
        lgb.Dataset(x_fit, y_fit),
        num_boost_round=2000,
        valid_sets=[lgb.Dataset(x_tune, y_tune)],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )

    def score(frame: pd.DataFrame) -> np.ndarray:
        plain = booster.predict(matrix(frame), raw_score=True)
        mirrored = booster.predict(matrix(frame, True), raw_score=True)
        return (np.asarray(plain) - np.asarray(mirrored)) / 2.0

    gain = booster.feature_importance("gain")
    labels = [*names, "tmin", "soul_total_k", "kill_total", "structures_total", "level_total"]
    top = sorted(
        zip(labels, (gain / gain.sum()).round(4).tolist(), strict=True), key=lambda item: -item[1]
    )
    info = {"trees": int(booster.best_iteration), "gain_share": dict(top)}
    return [score(frame) for frame in (tune, *others)], info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tree", action="store_true", help="also run the LightGBM diagnostic")
    args = parser.parse_args(argv)
    out: dict[str, Any] = {}

    ranked, counts = prepare_ranked(load("ranked"))
    fit = ranked[ranked["start_time"] < CUT_TUNE]
    tune = ranked[(ranked["start_time"] >= CUT_TUNE) & (ranked["start_time"] < CUT_CHECK)]
    check = ranked[ranked["start_time"] >= CUT_CHECK]
    fit_tune = ranked[ranked["start_time"] < CUT_CHECK]
    out["ranked"] = counts | {
        name: {"matches": int(part["match_id"].nunique()), "rows": len(part)}
        for name, part in (("fit", fit), ("tune", tune), ("check", check))
    }
    print("ranked", json.dumps(out["ranked"]))

    v5, v5_ns_slope = model.load_v5(V5_JSON)

    # -- sanity: the research recipe on this download reproduces v5 ---------------------------
    c_repro, _ = tune_c(fit, tune, model.V5, "rows")
    repro = model.fit(fit, model.V5, c_repro, None)
    out["v5_reproduction"] = {
        "C": c_repro,
        "max_abs_coef_difference": float(np.abs(repro.coef - v5.coef).max()),
        "max_abs_scale_relative_difference": float(np.abs(repro.scale / v5.scale - 1).max()),
        "max_abs_probability_difference_on_check": float(
            np.abs(model.sigmoid(repro.score(check)) - model.sigmoid(v5.score(check))).max()
        ),
    }
    print("v5 reproduction", json.dumps(out["v5_reproduction"]))

    # -- step 2a: weights, settled on C1 with the tune window ---------------------------------
    weights: dict[str, Any] = {}
    for scheme in SCHEMES:
        c, losses = tune_c(fit, tune, model.V5, scheme)
        weights[scheme] = {"C": c, "tune_log_loss": losses[str(c)]}
    best = min(SCHEMES, key=lambda s: weights[s]["tune_log_loss"])
    gain = weights["rows"]["tune_log_loss"] - weights[best]["tune_log_loss"]
    scheme = best if gain > 0.0005 else "rows"
    out["weights"] = {"tried": weights, "chosen": scheme}
    print("weights", json.dumps(out["weights"]))

    # -- step 2b: per candidate, L2 on tune; fit+tune coefficients scored on check -------------
    y_tune, y_check = y_of(tune), y_of(check)
    z_tune: dict[str, np.ndarray] = {"B0": v5.score(tune)}
    z_check: dict[str, np.ndarray] = {"B0": v5.score(check)}
    z_check_fit_only: dict[str, np.ndarray] = {}
    chosen_c: dict[str, float] = {}
    out["tune"] = {}
    for name, names in model.CANDIDATES.items():
        c, losses = tune_c(fit, tune, names, scheme)
        chosen_c[name] = c
        out["tune"][name] = {"C": c, "tune_log_loss_by_C": losses}
        fit_only = model.fit(fit, names, c, row_weights(fit, scheme))
        z_tune[name] = fit_only.score(tune)
        z_check_fit_only[name] = fit_only.score(check)
        z_check[name] = model.fit(fit_tune, names, c, row_weights(fit_tune, scheme)).score(check)
    tree_info: dict[str, Any] = {}
    if args.tree:
        # The tree is scored on check as fitted on the fit window (the tune window is its
        # early-stopping set); it is compared with the logistic fits on the same window.
        (z_tune["T"], z_check["T"]), tree_info = tree_scores(fit, tune, [check])
    ranked_slope_dev = {name: model.platt_slope(z_tune[name], y_tune) for name in z_tune}
    p_check = {name: model.sigmoid(ranked_slope_dev[name] * z_check[name]) for name in z_check}
    out["check"] = {
        name: {
            "ranked_slope_from_tune": ranked_slope_dev[name],
            "log_loss": ci(check, p),
            "metrics": evaluate.metrics(y_check, p),
            "minus_B0": evaluate.paired(check, p, p_check["B0"]),
        }
        for name, p in p_check.items()
    }
    for a, b in (("C2", "C1"), ("C3", "C2"), ("C3", "C1")):
        out["check"][f"{a}_minus_{b}"] = evaluate.paired(check, p_check[a], p_check[b])
    if args.tree:
        fit_only_p = {
            name: model.sigmoid(ranked_slope_dev[name] * z) for name, z in z_check_fit_only.items()
        }
        best_logistic = min(fit_only_p, key=lambda n: evaluate.log_loss(y_check, fit_only_p[n]))
        out["tree"] = tree_info | {
            "best_logistic_fit_only": best_logistic,
            "logistic_fit_only_log_loss": {
                n: evaluate.log_loss(y_check, p) for n, p in fit_only_p.items()
            },
            "tree_log_loss": evaluate.log_loss(y_check, p_check["T"]),
            "tree_minus_best_logistic": evaluate.paired(
                check, p_check["T"], fit_only_p[best_logistic]
            ),
        }
        print("tree", json.dumps(out["tree"], indent=1))
    for name in p_check:
        row = out["check"][name]
        print(
            f"check {name}: {row['log_loss']['mean']:.4f} [{row['log_loss']['lo']:.4f}, "
            f"{row['log_loss']['hi']:.4f}]  minus B0 {row['minus_B0']['mean']:+.4f} "
            f"[{row['minus_B0']['lo']:+.4f}, {row['minus_B0']['hi']:+.4f}]  "
            f"auc {row['metrics']['auc']:.4f} ece {row['metrics']['ece']:.4f}"
        )

    # -- step 3: the finalist, from the check window only -------------------------------------
    order = list(model.CANDIDATES)
    losses_check = {name: out["check"][name]["log_loss"]["mean"] for name in order}
    best_name = min(order, key=lambda n: losses_check[n])
    finalist = next(n for n in order if losses_check[n] <= losses_check[best_name] + 0.001)
    out["finalist"] = {"best_on_check": best_name, "finalist": finalist, "check": losses_check}
    print("finalist", json.dumps(out["finalist"]))

    # -- step 4: final coefficients (fit + tune + check) and ranked slopes for the fresh test --
    final: dict[str, model.Logistic] = {"B0": v5}
    ranked_slope = {"B0": model.platt_slope(z_check["B0"], y_check)}
    for name, names in model.CANDIDATES.items():
        final[name] = model.fit(ranked, names, chosen_c[name], row_weights(ranked, scheme))
        ranked_slope[name] = model.platt_slope(z_check[name], y_check)
    out["ranked_slope_for_fresh"] = ranked_slope

    # -- step 5: Night Shift walk-forward -------------------------------------------------------
    ns = load("nightshift")
    scores = {name: m.score(ns) for name, m in final.items()}
    scored, slopes = evaluate.walk_forward(ns, scores)
    y_ns = y_of(scored)
    p_b0 = scored["p_B0"].to_numpy()
    out["nightshift"] = {
        "matches": int(ns["match_id"].nunique()),
        "series": int(ns["group"].nunique()),
        "scored_matches": int(scored["match_id"].nunique()),
        "scored_series": int(scored["group"].nunique()),
        "scored_rows": len(scored),
        "slopes": slopes,
        "models": {},
    }
    for name in final:
        p = scored[f"p_{name}"].to_numpy()
        row: dict[str, Any] = {"log_loss": ci(scored, p), "metrics": evaluate.metrics(y_ns, p)}
        extra = ""
        if name != "B0":
            delta = evaluate.row_loss(y_ns, p) - evaluate.row_loss(y_ns, p_b0)
            per_block = pd.Series(delta).groupby(scored["block"].to_numpy()).mean()
            per_match = pd.Series(delta).groupby(scored["match_id"].to_numpy()).mean()
            lobo = evaluate.leave_one_block_out(scored, name, "B0")
            row |= {
                "minus_B0": evaluate.paired(scored, p, p_b0),
                "minus_B0_leaving_one_block_out": lobo,
                "minus_B0_by_block": {int(k): float(v) for k, v in per_block.items()},
                "minus_B0_mean_per_match": float(per_match.mean()),
            }
            d = row["minus_B0"]
            extra = (
                f"  minus B0 {d['mean']:+.4f} [{d['lo']:+.4f}, {d['hi']:+.4f}]"
                f"  leave-one-block-out {min(lobo.values()):+.4f} to {max(lobo.values()):+.4f}"
            )
        out["nightshift"]["models"][name] = row
        m = row["metrics"]
        print(
            f"night shift {name}: {row['log_loss']['mean']:.4f} auc {m['auc']:.4f} "
            f"ece {m['ece']:.4f} slope {m['cal_slope']:.3f}{extra}"
        )
    # The shipped numbers for reference: v5 with its frozen slope on the same rows.
    shipped = model.sigmoid(v5_ns_slope * v5.score(scored))
    out["nightshift"]["B0_frozen_slope"] = {
        "slope": v5_ns_slope,
        "log_loss": ci(scored, shipped),
        "metrics": evaluate.metrics(y_ns, shipped),
    }

    # -- files ----------------------------------------------------------------------------------
    RESULTS.mkdir(exist_ok=True)
    MODELS.mkdir(exist_ok=True)
    for name in model.CANDIDATES:
        payload = final[name].to_json(
            model.platt_slope(scores[name], y_of(ns)),
            {
                "candidate": name,
                "weights": scheme,
                "ranked_slope": ranked_slope[name],
                "calibration_note": "Platt slope fitted on all 582 Night Shift matches",
                "fitted_on": "ranked Eternus 2026-09-21 to 2026-12-18, no leaver",
            },
        )
        (MODELS / f"{name}.json").write_text(json.dumps(payload, indent=1) + "\n")
    (RESULTS / "dev.json").write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

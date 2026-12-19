"""Reproducible training of the tiered win-probability model.

    uv run python -m dlns_live.ml.dataset dlns
    uv run python -m dlns_live.ml.train --recipe dlns --name v0-dlns --seed 7

Recipes (fit set / tuning set / calibration set). "DLNS fit" and "DLNS cal" are the first
70 % and last 30 % of the DLNS training split, by series in time order:

* ``dlns``              DLNS fit / DLNS cal / DLNS cal
* ``highrank``          high-rank train / high-rank val / high-rank val
* ``highrank-dlnscal``  high-rank train / high-rank val / all of DLNS train (Platt only)
* ``mixed``             high-rank train + weighted DLNS fit / DLNS cal / DLNS cal

The model family per tier is chosen on DLNS validation (high-rank validation for
``highrank``). No recipe fits, tunes or calibrates on DLNS validation, so it can also be used
to choose between recipes; no recipe touches a test split.

All splits are chronological and by group (DLNS series, ranked match). Test splits are never
used for fitting, tuning, calibration or selection.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.paths import PROJECT_DIR, data_root, models_root
from dlns_live.ml.context import CONTEXT_FEATURES, with_end_times
from dlns_live.ml.context_fit import build_context_model, fit_head, match_context
from dlns_live.ml.evaluate import evaluate_frame, log_loss
from dlns_live.ml.features import ALL_FEATURE_KEYS, MAX_TIER
from dlns_live.ml.model import (
    Bundle,
    TierModel,
    calibrate,
    fit_lgbm,
    fit_logistic,
    side_advantage,
)
from dlns_live.ml.splits import Split, assert_no_leakage, chrono_split

RECIPES = ("dlns", "highrank", "highrank-dlnscal", "mixed")
DLNS_FRACTIONS = (0.6, 0.2)
HIGHRANK_FRACTIONS = (0.7, 0.15)
DLNS_FIT_SHARE = 0.7
SIDE_PRIOR_P = 0.01
LGBM_MARGIN = 0.002  # log loss LightGBM must gain on the selection split to be chosen
MIXED_DLNS_SHARE = 0.5  # share of the total training weight given to DLNS rows


@dataclass
class Data:
    """Datasets and their chronological splits."""

    dlns: pd.DataFrame
    dlns_split: Split
    highrank: pd.DataFrame | None = None
    highrank_split: Split | None = None
    manifests: dict[str, Any] | None = None
    context: pd.DataFrame | None = None  # one row per DLNS match (dataset ``dlns_context``)


def load_dataset(name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    directory = data_root() / "datasets"
    frame = pd.read_parquet(directory / f"{name}.parquet")
    manifest = json.loads((directory / f"{name}.manifest.json").read_text())
    return frame, manifest


def prepare_highrank(frame: pd.DataFrame, before: int | None = None) -> pd.DataFrame:
    """Training filter for ranked games: drop matches with a leaver (5v6 is not the pro setting).

    ``before`` keeps only games that started before that epoch.
    """
    frame = frame[frame["abandons"] == 0]
    if before is not None:
        frame = frame[frame["start_time"] < before]
    return frame.reset_index(drop=True)


def load_data(stratum: str | None = "eternus", suffix: str = "") -> Data:
    """Datasets ``dlns{suffix}`` (+ ``dlns_context{suffix}`` when present) and
    ``highrank_{stratum}{suffix}``."""
    dlns, dlns_manifest = load_dataset(f"dlns{suffix}")
    dlns_split = chrono_split(dlns, DLNS_FRACTIONS)
    assert_no_leakage(dlns_split)
    data = Data(dlns, dlns_split, manifests={"dlns": dlns_manifest})
    if (data_root() / "datasets" / f"dlns_context{suffix}.parquet").exists():
        context, context_manifest = load_dataset(f"dlns_context{suffix}")
        # Result availability (end = start + duration) from the snapshot rows when the context
        # table predates the end_time column; the dataset hashes are unchanged.
        data.context = with_end_times(context, dlns)
        data.manifests["dlns_context"] = context_manifest  # type: ignore[index]
    if stratum:
        raw, manifest = load_dataset(f"highrank_{stratum}{suffix}")
        highrank = prepare_highrank(raw)
        data.highrank = highrank
        data.highrank_split = chrono_split(highrank, HIGHRANK_FRACTIONS)
        assert_no_leakage(data.highrank_split)
        data.manifests[f"highrank_{stratum}"] = manifest  # type: ignore[index]
    return data


def dlns_fit_cal(train: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cut the DLNS training split, in time order by series, into a fit part (first 70 %) and
    a tuning/calibration part (last 30 %), so that the DLNS validation split stays untouched
    by every recipe and can be used to choose between recipes."""
    first = train.groupby("group")["start_time"].min().sort_values(kind="stable")
    fit_groups = first.index[: int(len(first) * DLNS_FIT_SHARE)]
    is_fit = train["group"].isin(fit_groups)
    return train[is_fit], train[~is_fit]


def _sets(recipe: str, data: Data) -> dict[str, pd.DataFrame]:
    d = data.dlns_split
    d_fit, d_cal = dlns_fit_cal(d.train)
    if recipe == "dlns":
        return {"fit": d_fit, "tune": d_cal, "cal": d_cal, "select": d.val}
    h = data.highrank_split
    if h is None:
        raise ValueError(f"recipe {recipe!r} needs the high-rank dataset")
    if recipe == "highrank":
        return {"fit": h.train, "tune": h.val, "cal": h.val, "select": h.val}
    if recipe == "highrank-dlnscal":
        return {"fit": h.train, "tune": h.val, "cal": d.train, "select": d.val}
    if recipe == "mixed":
        share = MIXED_DLNS_SHARE
        weight = share / (1 - share) * len(h.train) / len(d_fit)
        fit = pd.concat(
            [h.train.assign(weight=1.0), d_fit.assign(weight=weight)], ignore_index=True
        )
        return {"fit": fit, "tune": d_cal, "cal": d_cal, "select": d.val}
    raise ValueError(f"unknown recipe {recipe!r}")


def run_recipe(recipe: str, data: Data, seed: int = 7) -> tuple[Bundle, dict[str, Any]]:
    """Fit both model families per tier, calibrate, and keep the better one per tier."""
    sets = _sets(recipe, data)
    side = side_advantage(sets["cal"] if recipe == "highrank-dlnscal" else sets["fit"])
    use_prior = side["p_value"] < SIDE_PRIOR_P
    tiers: dict[int, TierModel] = {}
    candidates: dict[str, Any] = {}
    y_select = sets["select"]["label"].to_numpy()
    for tier in range(1, MAX_TIER + 1):
        fitted = {
            "logistic": fit_logistic(sets["fit"], sets["tune"], tier),
            "lgbm": fit_lgbm(sets["fit"], sets["tune"], tier, seed),
        }
        losses = {}
        for kind, model in fitted.items():
            calibrate(model, sets["cal"], use_prior)
            losses[kind] = log_loss(y_select, model.predict_frame(sets["select"]))
        # Prefer the logistic model unless LightGBM is clearly better: it is smooth between
        # the 3-5 minute snapshot times it was trained on, simpler, and faster.
        chosen = "lgbm" if losses["lgbm"] < losses["logistic"] - LGBM_MARGIN else "logistic"
        tiers[tier] = fitted[chosen]
        candidates[str(tier)] = {
            "select_log_loss": losses,
            "chosen": chosen,
            "all": fitted,
        }
    bundle = Bundle(tiers, prior_amber=side["amber_win_rate"] if use_prior else 0.5)
    report = {
        "recipe": recipe,
        "seed": seed,
        "side_advantage": side | {"side_prior_used": use_prior},
        "sizes": {
            name: {"rows": len(f), "matches": int(f["match_id"].nunique())}
            for name, f in sets.items()
        },
        "candidates": candidates,
    }
    return bundle, report


def attach_context(
    bundle: Bundle, data: Data, features: tuple[str, ...], report: dict[str, Any]
) -> Bundle:
    """Add pre-game context: ratings/priors tuned on DLNS train and one context head per tier,
    fitted on DLNS train. Only the components ``features`` need are kept in the bundle."""
    if data.context is None:
        raise ValueError("context needs the dlns_context dataset (dataset dlns --suffix ...)")
    cut_val = data.dlns_split.cut_val
    cmodel, tuning = build_context_model(data.context, cut_val)
    if "elo_diff" not in features:
        cmodel.ratings = None
    if "draft_league" not in features:
        cmodel.heroes = None
    if not {"draft_ranked", "draft_scaling"} & set(features):
        cmodel.ranked = None
    bundle.context = cmodel
    train = with_context(bundle, data.dlns_split.train, data)
    heads = {}
    for tier, model in bundle.tiers.items():
        model.head = fit_head(model, train, features, False, cmodel, data.context)
        heads[str(tier)] = model.head.to_json()
    bundle.context = cmodel
    report["context"] = {
        "features": list(features),
        "elo": tuning["elo"] if cmodel.ratings is not None else None,
        "hero_shrink": tuning["hero_shrink"] if cmodel.heroes is not None else None,
        "heads": heads,
    }
    return bundle


def with_context(bundle: Bundle, frame: pd.DataFrame, data: Data) -> pd.DataFrame:
    """``frame`` plus the bundle's context features per match (NaN when unavailable)."""
    if bundle.context is None or data.context is None:
        return frame
    per_match = match_context(bundle.context, data.context)
    out = frame.drop(columns=[c for c in CONTEXT_FEATURES if c in frame.columns])
    return out.merge(per_match, on="match_id", how="left").set_axis(frame.index)


def test_metrics(bundle: Bundle, data: Data, n_boot: int = 500) -> dict[str, Any]:
    """Metrics per tier on the untouched test splits (DLNS, and high-rank when present)."""
    frames = {
        "dlns_test": with_context(bundle, data.dlns_split.test, data),
        "dlns_val": with_context(bundle, data.dlns_split.val, data),
    }
    if data.highrank_split is not None:
        frames["highrank_test"] = data.highrank_split.test
    out: dict[str, Any] = {}
    for name, frame in frames.items():
        out[name] = {
            str(tier): evaluate_frame(frame, bundle.predict_frame(frame, tier), n_boot)
            for tier in range(MAX_TIER + 1)
        }
    return out


def _git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_DIR,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items() if k != "all"}
    if isinstance(value, list | tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def save_model(
    bundle: Bundle, report: dict[str, Any], data: Data, name: str, metrics: dict[str, Any]
) -> Path:
    manifests = data.manifests or {}
    data_hashes = {key: m.get("content_sha256") for key, m in sorted(manifests.items())}
    used = ["dlns"] if report["recipe"] == "dlns" else sorted(data_hashes)
    if bundle.context is None:  # the context table is loaded when present, but not used
        used = [k for k in used if k != "dlns_context"]
    data_hashes = {k: v for k, v in data_hashes.items() if k in used}
    version_hash = "-".join(str(v)[:8] for v in data_hashes.values())
    bundle.meta = {
        "model_version": f"{name}+{version_hash}",
        "name": name,
        "recipe": report["recipe"],
        "seed": report["seed"],
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "training_data": {
            key: {
                "content_sha256": manifests[key].get("content_sha256"),
                "file_sha256": manifests[key].get("file_sha256"),
                "matches": manifests[key].get("matches"),
                "source_manifest_content_sha256": manifests[key].get(
                    "source_manifest_content_sha256"
                ),
            }
            for key in used
        },
        "training_data_manifest_hash": version_hash,
        "contract_features": list(ALL_FEATURE_KEYS),
        "splits": {
            "dlns": {
                "fractions": DLNS_FRACTIONS,
                "cut_val": data.dlns_split.cut_val,
                "cut_test": data.dlns_split.cut_test,
                "purged_series": data.dlns_split.purged_groups,
            }
        }
        | (
            {
                "highrank": {
                    "fractions": HIGHRANK_FRACTIONS,
                    "cut_val": data.highrank_split.cut_val,
                    "cut_test": data.highrank_split.cut_test,
                }
            }
            if data.highrank_split is not None and report["recipe"] != "dlns"
            else {}
        ),
        "training_report": _json_safe(report),
        "metrics": _json_safe(metrics),
    }
    directory = models_root() / name
    bundle.save(directory)
    return directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train the tiered win-probability model.")
    parser.add_argument("--recipe", choices=RECIPES, default="dlns")
    parser.add_argument("--name", required=True, help="model directory name under the models root")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--stratum", default="eternus", help="high-rank stratum (never mixed)")
    parser.add_argument("--suffix", default="", help="dataset suffix, e.g. _f3")
    parser.add_argument(
        "--context",
        default="",
        help=f"comma-separated context head features from {CONTEXT_FEATURES}, e.g. elo_diff",
    )
    args = parser.parse_args(argv)
    data = load_data(None if args.recipe == "dlns" else args.stratum, args.suffix)
    bundle, report = run_recipe(args.recipe, data, args.seed)
    features = tuple(f for f in args.context.split(",") if f)
    if features:
        unknown = set(features) - set(CONTEXT_FEATURES)
        if unknown:
            parser.error(f"unknown context features {sorted(unknown)}")
        attach_context(bundle, data, features, report)
    metrics = test_metrics(bundle, data)
    directory = save_model(bundle, report, data, args.name, metrics)
    print(json.dumps(_json_safe(report), indent=1))
    for name, tiers in metrics.items():
        for tier, m in tiers.items():
            print(
                f"{name} tier {tier}: n={m['n_matches']} matches / {m['n_rows']} rows "
                f"log_loss={m['log_loss']:.4f} brier={m['brier']:.4f} ece={m['ece']:.4f} "
                f"auc={m['auc']:.4f} acc={m['accuracy']:.4f}"
            )
    print(f"saved {directory}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

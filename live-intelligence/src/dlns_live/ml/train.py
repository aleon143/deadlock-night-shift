"""Reproducible training of the tiered win-probability model.

    uv run python -m dlns_live.ml.dataset dlns
    uv run python -m dlns_live.ml.train --recipe dlns --name v0-dlns --seed 7

Recipes (fit set / tuning set / calibration set / selection set):

* ``dlns``              DLNS train / DLNS val / DLNS val / DLNS val
* ``highrank``          high-rank train / high-rank val / high-rank val / high-rank val
* ``highrank-dlnscal``  high-rank train / high-rank val / DLNS train (Platt only) / DLNS val
* ``mixed``             high-rank train + weighted DLNS train / DLNS val / DLNS val / DLNS val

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
SIDE_PRIOR_P = 0.01
MIXED_DLNS_SHARE = 0.5  # share of the total training weight given to DLNS rows


@dataclass
class Data:
    """Datasets and their chronological splits."""

    dlns: pd.DataFrame
    dlns_split: Split
    highrank: pd.DataFrame | None = None
    highrank_split: Split | None = None
    manifests: dict[str, Any] | None = None


def load_dataset(name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    directory = data_root() / "datasets"
    frame = pd.read_parquet(directory / f"{name}.parquet")
    manifest = json.loads((directory / f"{name}.manifest.json").read_text())
    return frame, manifest


def prepare_highrank(frame: pd.DataFrame, before: int | None = None) -> pd.DataFrame:
    """Training filter for ranked games: drop matches with a leaver (5v6 is not the pro setting).

    ``before`` keeps only games that started before that epoch (strict chronology against a
    DLNS test window).
    """
    frame = frame[frame["abandons"] == 0]
    if before is not None:
        frame = frame[frame["start_time"] < before]
    return frame.reset_index(drop=True)


def load_data(stratum: str | None = "eternus", strict: bool = False) -> Data:
    dlns, dlns_manifest = load_dataset("dlns")
    dlns_split = chrono_split(dlns, DLNS_FRACTIONS)
    assert_no_leakage(dlns_split)
    data = Data(dlns, dlns_split, manifests={"dlns": dlns_manifest})
    if stratum:
        raw, manifest = load_dataset(f"highrank_{stratum}")
        highrank = prepare_highrank(raw, dlns_split.cut_test if strict else None)
        data.highrank = highrank
        data.highrank_split = chrono_split(highrank, HIGHRANK_FRACTIONS)
        assert_no_leakage(data.highrank_split)
        data.manifests[f"highrank_{stratum}"] = manifest  # type: ignore[index]
    return data


def _sets(recipe: str, data: Data) -> dict[str, pd.DataFrame]:
    d = data.dlns_split
    if recipe == "dlns":
        return {"fit": d.train, "tune": d.val, "cal": d.val, "select": d.val}
    h = data.highrank_split
    if h is None:
        raise ValueError(f"recipe {recipe!r} needs the high-rank dataset")
    if recipe == "highrank":
        return {"fit": h.train, "tune": h.val, "cal": h.val, "select": h.val}
    if recipe == "highrank-dlnscal":
        return {"fit": h.train, "tune": h.val, "cal": d.train, "select": d.val}
    if recipe == "mixed":
        share = MIXED_DLNS_SHARE
        weight = share / (1 - share) * len(h.train) / len(d.train)
        fit = pd.concat(
            [h.train.assign(weight=1.0), d.train.assign(weight=weight)], ignore_index=True
        )
        return {"fit": fit, "tune": d.val, "cal": d.val, "select": d.val}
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
        chosen = min(losses, key=losses.get)  # type: ignore[arg-type]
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


def test_metrics(bundle: Bundle, data: Data, n_boot: int = 500) -> dict[str, Any]:
    """Metrics per tier on the untouched test splits (DLNS, and high-rank when present)."""
    frames = {"dlns_test": data.dlns_split.test, "dlns_val": data.dlns_split.val}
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
    parser.add_argument(
        "--strict-chrono",
        action="store_true",
        help="use only high-rank games that started before the DLNS test window",
    )
    args = parser.parse_args(argv)
    data = load_data(None if args.recipe == "dlns" else args.stratum, args.strict_chrono)
    bundle, report = run_recipe(args.recipe, data, args.seed)
    report["strict_chrono"] = args.strict_chrono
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

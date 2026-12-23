# ruff: noqa: E501  (report tables are clearer as long lines)
"""Feature ablations for the context model (v3 work, refitted for v4), scored on the DLNS
**validation** split only.

    uv run python -m dlns_live.ml.ablation

Every candidate is compared, paired by match, with the v2 recipe on DLNS validation. Nothing
here reads the DLNS test split. Writes ``docs/reports/model-eval-ablation.{md,json}``.

* Context (team strength, draft, side prior): a :class:`~dlns_live.ml.model.ContextHead` on
  top of the v2 tier score, fitted on DLNS train; its L2 strength is chosen by forward-chaining
  grouped cross-validation inside DLNS train, each fold's fitting inputs built only from results
  available before that fold. A league result is available from its game's end (start +
  duration), never from kickoff.
* State (§6.2): tier models refitted on ranked Eternus with the extra features, Platt on DLNS
  train (the v2 recipe), and a monotone mirrored LightGBM with all of them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.paths import PROJECT_DIR
from dlns_live.ml import evaluate as ev
from dlns_live.ml.context import CONTEXT_FEATURES, with_end_times
from dlns_live.ml.context_fit import build_context_model, fit_head, head_predict, match_context
from dlns_live.ml.model import TierModel, _log_loss, calibrate, fit_lgbm, fit_logistic
from dlns_live.ml.splits import Split, assert_no_leakage, chrono_split
from dlns_live.ml.train import (
    DLNS_FRACTIONS,
    HIGHRANK_FRACTIONS,
    load_dataset,
    prepare_highrank,
)

SUFFIX = "_f3"
SEED = 7
N_BOOT = 1000
EARLY_MINUTES = (3, 6, 9, 12, 15)
REPORTS = PROJECT_DIR / "docs" / "reports"


def summarise(frame: pd.DataFrame, p: np.ndarray, p_base: np.ndarray) -> dict[str, Any]:
    y, ids = frame["label"].to_numpy(), frame["match_id"].to_numpy()
    out = ev.evaluate_frame(frame, p, N_BOOT)
    out["paired_vs_base"] = ev.paired_bootstrap(ids, y, p, p_base, N_BOOT)
    minutes = (frame["game_time_s"].to_numpy() / 60).round().astype(int)
    early = {}
    for minute in EARLY_MINUTES:
        mask = minutes == minute
        if mask.any():
            early[str(minute)] = {"n_rows": int(mask.sum())} | ev.metrics(y[mask], p[mask])
    out["by_minute"] = early
    first = minutes <= 9
    out["paired_vs_base_first_9min"] = ev.paired_bootstrap(
        ids[first], y[first], p[first], p_base[first], N_BOOT
    )
    return out


def load_f3() -> dict[str, Any]:
    dlns, dlns_manifest = load_dataset(f"dlns{SUFFIX}")
    ctx, ctx_manifest = load_dataset(f"dlns_context{SUFFIX}")
    ctx = with_end_times(ctx, dlns)  # result availability: start + duration
    raw, hr_manifest = load_dataset(f"highrank_eternus{SUFFIX}")
    split = chrono_split(dlns, DLNS_FRACTIONS)
    assert_no_leakage(split)
    highrank = prepare_highrank(raw)
    hsplit = chrono_split(highrank, HIGHRANK_FRACTIONS)
    assert_no_leakage(hsplit)
    return {
        "dlns": dlns,
        "ctx": ctx,
        "split": split,
        "hsplit": hsplit,
        "manifests": {
            "dlns": dlns_manifest,
            "dlns_context": ctx_manifest,
            "highrank_eternus": hr_manifest,
        },
    }


def coverage(frame: pd.DataFrame, names: tuple[str, ...]) -> dict[str, int]:
    per_match = frame.groupby("match_id")[list(names)].first()
    return {n: int(per_match[n].notna().sum()) for n in names} | {"matches": len(per_match)}


def run(out_dir: Path = REPORTS) -> dict[str, Any]:
    data = load_f3()
    split: Split = data["split"]
    hsplit: Split = data["hsplit"]
    cmodel, tuning = build_context_model(data["ctx"], split.cut_val)
    per_match = match_context(cmodel, data["ctx"])
    train = split.train.merge(per_match, on="match_id", how="left")
    val = split.val.merge(per_match, on="match_id", how="left")
    results: dict[str, Any] = {
        "tuning": tuning,
        "coverage": {
            "train": coverage(train, CONTEXT_FEATURES),
            "val": coverage(val, CONTEXT_FEATURES),
        },
        "context": {},
        "state": {},
        "sizes": {
            "dlns_train_matches": int(train["match_id"].nunique()),
            "dlns_val_matches": int(val["match_id"].nunique()),
            "dlns_val_rows": len(val),
        },
    }

    # Base tier models: the v2 recipe refitted (logistic on Eternus, Platt on DLNS train).
    base: dict[int, TierModel] = {}
    for tier in (1, 2, 3):
        base[tier] = calibrate(fit_logistic(hsplit.train, hsplit.val, tier), split.train, False)
    p_base = {tier: base[tier].predict_frame(val) for tier in base}
    results["base"] = {str(t): summarise(val, p_base[t], p_base[t]) for t in base}

    # -- context ablations ----------------------------------------------------------------
    variants: list[tuple[str, tuple[str, ...], bool]] = [
        ("side prior", (), True),
        ("elo", ("elo_diff",), False),
        ("draft_league", ("draft_league",), False),
        ("elo + draft_league", ("elo_diff", "draft_league"), False),
        ("elo + draft_league + side prior", ("elo_diff", "draft_league"), True),
    ]
    if results["coverage"]["train"]["draft_ranked"] >= 50:
        variants.append(("draft_ranked + scaling", ("draft_ranked", "draft_scaling"), False))
    for tier in (1, 2, 3):
        for label, names, prior in variants:
            head = fit_head(base[tier], train, names, prior, cmodel, data["ctx"])
            p = head_predict(base[tier], head, val)
            results["context"].setdefault(str(tier), {})[label] = summarise(
                val, p, p_base[tier]
            ) | {"head": head.to_json()}

    # -- state ablations (refit on Eternus, Platt on DLNS train) ----------------------------
    state_variants: list[tuple[int, tuple[str, ...]]] = [
        (1, ("top_share_diff", "spread_diff_k")),
        (2, ("top_share_diff", "spread_diff_k")),
        (2, ("dead_adv",)),
        (2, ("rejuv_diff",)),
        (2, ("top_share_diff", "spread_diff_k", "dead_adv", "rejuv_diff")),
        (3, ("rejuv_diff",)),
        (3, ("top_share_diff", "spread_diff_k", "dead_adv", "rejuv_diff")),
    ]
    hval_base = {t: base[t].predict_frame(hsplit.val) for t in base}
    for tier, extras in state_variants:
        model = calibrate(fit_logistic(hsplit.train, hsplit.val, tier, extras), split.train, False)
        p = model.predict_frame(val)
        entry = summarise(val, p, p_base[tier])
        entry["eternus_val_log_loss_diff_uncalibrated_scale"] = _log_loss(
            hsplit.val["label"].to_numpy(), model.predict_frame(hsplit.val)
        ) - _log_loss(hsplit.val["label"].to_numpy(), hval_base[tier])
        entry["coef"] = [float(c) for c in model.coef] if model.coef is not None else None
        entry["C"] = model.info.get("C")
        results["state"][f"tier {tier} + {', '.join(extras)}"] = entry

    # -- non-linear: LightGBM with every extra, against the logistic with the same inputs ---
    all_extras = ("top_share_diff", "spread_diff_k", "dead_adv", "rejuv_diff")
    for tier in (2, 3):
        lgbm = calibrate(
            fit_lgbm(hsplit.train, hsplit.val, tier, SEED, all_extras), split.train, False
        )
        lgbm_plain = calibrate(fit_lgbm(hsplit.train, hsplit.val, tier, SEED), split.train, False)
        results["state"][f"tier {tier} LightGBM + all extras"] = summarise(
            val, lgbm.predict_frame(val), p_base[tier]
        ) | {"best_iteration": lgbm.info.get("best_iteration")}
        results["state"][f"tier {tier} LightGBM (v2 inputs)"] = summarise(
            val, lgbm_plain.predict_frame(val), p_base[tier]
        ) | {"best_iteration": lgbm_plain.info.get("best_iteration")}

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "model-eval-ablation.json").write_text(json.dumps(results, indent=1, default=float))
    (out_dir / "model-eval-ablation.md").write_text(render(results))
    return results


def _f(x: float, d: int = 4) -> str:
    return (
        "n/a"
        if x is None or (isinstance(x, float) and np.isnan(x))
        else f"{x:+.{d}f}"
        if d < 0
        else f"{x:.{d}f}"
    )


def _diff(entry: dict[str, Any], key: str = "paired_vs_base", metric: str = "log_loss") -> str:
    d = entry[key][metric]
    return f"{d['diff']:+.4f} [{d['lo']:+.4f}, {d['hi']:+.4f}]"


def render(results: dict[str, Any]) -> str:
    s = results["sizes"]
    lines = [
        "# Feature ablations on DLNS validation (results available at game end, Elo tuned per CV fold)",
        "",
        "Generated by `uv run python -m dlns_live.ml.ablation`. **Validation split only**: "
        f"{s['dlns_val_matches']} DLNS matches, {s['dlns_val_rows']} rows (label source `api`). "
        "Differences are paired by match (candidate minus the v2 recipe at the same tier), "
        f"95 % intervals from {N_BOOT} match-level bootstrap resamples. Negative log-loss "
        "differences and positive AUC differences favour the candidate. DLNS match data originates "
        "from the dlns-stats community project.",
        "",
        "Leakage rules (extras review round 2, findings 2-3): a league result enters the Elo "
        "history and the league hero prior only once its game has **ended** (start + duration, "
        "strictly before the predicted match's start); the context head's L2 strength is chosen "
        "by **forward-chaining** grouped CV (fold f predicted by a head fitted on folds < f), "
        "with the fitting rows' context features rebuilt from results available before fold f. "
        "Since v5 (extras review round 3, verdict 3) Elo's K and half-life are also re-tuned per "
        "fold, on the results that ended before fold f's first kickoff, and both the fitting and "
        "the held rows of fold f use those parameters; the final K and half-life below are tuned "
        "once on the whole training period, for the head fitted on all of DLNS train.",
        "",
        "## Tuning (DLNS train only)",
        "",
        f"- Elo: K = {results['tuning']['elo']['k']}, half-life = {results['tuning']['elo']['half_life_days']} days "
        f"(pre-game log loss of Elo itself on training-period games {results['tuning']['elo']['train_log_loss']:.4f}; "
        f"grid of {len(results['tuning']['elo_grid'])}).",
        f"- League hero prior shrinkage: {results['tuning']['hero_shrink']} pseudo-games per side "
        "(tuned once on DLNS train, not per fold).",
        f"- Coverage (matches with the feature): train {results['coverage']['train']}, val {results['coverage']['val']}.",
    ]
    elo_heads = {t: v["elo"]["head"]["info"] for t, v in results["context"].items() if "elo" in v}
    if elo_heads:
        lines += [
            "- `elo` head, L2 strength chosen by CV: "
            + ", ".join(f"tier {t} C = {info['C']}" for t, info in elo_heads.items())
            + ".",
            "",
            "Per-fold Elo choice (the same for every tier and variant: it depends only on the fold "
            "cutoff):",
            "",
            "| fold | fit matches | held matches | cutoff (first held kickoff, UTC) | results before cutoff | K | half-life (days) | Elo pre-game log loss |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for d in next(iter(elo_heads.values())).get("cv_folds", []):
            e = d["elo"]
            when = pd.Timestamp(d["cutoff"], unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M")
            half_life = "none" if e["half_life_days"] is None else e["half_life_days"]
            lines.append(
                f"| {d['fold']} | {d['fit_matches']} | {d['held_matches']} | {when} | "
                f"{e['n_results']} | {e['k']} | {half_life} | {e['train_log_loss']:.4f} |"
            )
    lines += [
        "",
        "## Base (v2 recipe refitted)",
        "",
        "| tier | log loss [95 %] | AUC | ECE |",
        "|---|---|---|---|",
    ]
    for tier, e in results["base"].items():
        lo, hi = e["ci95"]["log_loss"]
        lines.append(
            f"| {tier} | {e['log_loss']:.4f} [{lo:.4f}, {hi:.4f}] | {e['auc']:.4f} | {e['ece']:.4f} |"
        )
    lines += [
        "",
        "## Context (pre-game) heads",
        "",
        "| tier | variant | log loss | Δ log loss [95 %] | Δ AUC [95 %] | Δ log loss, minutes 3-9 [95 %] |",
        "|---|---|---|---|---|---|",
    ]
    for tier, variants in results["context"].items():
        for label, e in variants.items():
            lines.append(
                f"| {tier} | {label} | {e['log_loss']:.4f} | {_diff(e)} | {_diff(e, metric='auc')} | "
                f"{_diff(e, 'paired_vs_base_first_9min')} |"
            )
    lines += [
        "",
        "## State features (§6.2) and LightGBM",
        "",
        "| variant | log loss | Δ log loss [95 %] | Δ AUC [95 %] | Eternus val Δ log loss |",
        "|---|---|---|---|---|",
    ]
    for label, e in results["state"].items():
        hv = e.get("eternus_val_log_loss_diff_uncalibrated_scale")
        lines.append(
            f"| {label} | {e['log_loss']:.4f} | {_diff(e)} | {_diff(e, metric='auc')} | "
            f"{'' if hv is None else f'{hv:+.4f}'} |"
        )
    lines += ["", "## By minute (first 15 minutes, tier 2)", ""]
    lines.append("| variant | " + " | ".join(f"{m} min LL / AUC" for m in EARLY_MINUTES) + " |")
    lines.append("|---|" + "---|" * len(EARLY_MINUTES))
    rows = [("v2 recipe", results["base"]["2"])] + list(results["context"]["2"].items())
    for label, e in rows:
        cells = []
        for m in EARLY_MINUTES:
            b = e["by_minute"].get(str(m))
            cells.append("" if b is None else f"{b['log_loss']:.3f} / {b['auc']:.3f}")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v3 feature ablations on DLNS validation.")
    parser.parse_args(argv)
    results = run()
    print(render(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())

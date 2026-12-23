"""What to predict with when the kill count is incomplete (docs/reports/kill-gap.md).

Simulated on API features and outcomes (label_source = api) of the DLNS matches of `dlns_f3`:
a gap in coverage or a late start removes deaths from the cumulative kill count, and the
other inputs are known or unknown as the engine's rules say (see `scenario_rows`). Options:

  A     today: v5 tier 1
  B     v5 tiers fed the short counts as if complete (tier 2 when Mid Boss is unknown)
  B+    the same, also fed the short Mid Boss count (always tier 3)
  Bh    as B, but only deaths that also respawned inside the gap are missing (gaps only)
  C-*   refits by the v5 recipe without cumulative kills (min: souls, alive, structures;
        k: plus the 180 s kills where known; km: plus Mid Boss claims where known)
  D-*   v5 tier 3 with the unknown terms left out, no refit (min / k / km as for C)
  C2/D2 the same idea without structures (souls and alive only), for an unusable minimap

    uv run python scripts/kill_gap.py                       # train + validation
    uv run python scripts/kill_gap.py --split test --options A,C-min   # once, after deciding

Deterministic (seed 7). Writes `data/eval/kill_gap/kill_gap_<splits>.json` (git-ignored).
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.paths import dlns_archive_dir
from dlns_live.config import DATA_ROOT, MODELS_ROOT, writable_path
from dlns_live.ml import evaluate as ev
from dlns_live.ml.features import (
    MID_BOSS_CLAIM_DELAY_S,
    SIDES,
    WINDOW_S,
    normalize_match,
    snapshot_indices,
    state_at,
)
from dlns_live.ml.kills_unknown import VARIANTS, fit_variant, variant_for
from dlns_live.ml.model import Bundle, anti_names
from dlns_live.ml.train import _sets, load_data

SEED = 7
DRAWS = 20
GAPS_S = (15, 30, 60, 180)
STARTS_S = (300, 600, 900, 1200, 1800)
NO_DEATH_BEFORE_S = 30
CREDIT_GAP_S = 30  # engine.extras: credit boxes unread this long may hide a claim
FEED_KNOWN_FROM_S = 300  # engine.extras: claims are stated only if watched from this early
N_BOOT = 1000
KILL_TERMS = ("kill_diff", "kill180_diff")
ALL_OPTIONS = (
    "A", "B", "B+", "Bh", "C-min", "C-k", "C-km", "D-min", "D-k", "D-km", "C2", "D2",
)  # fmt: skip


# -- scenarios -----------------------------------------------------------------------------


def _missing(deaths, lo: float, hi: float, after: float, t: float, hidden: bool) -> int:
    """Enemy deaths in `[lo, hi)` dated in `(after, t]`. `hidden`: only those whose respawn
    also ended inside the interval (the engine counts a player found dead after a gap)."""
    return sum(
        1
        for dt, dur, _ in deaths
        if lo <= dt < hi and after < dt <= t and (not hidden or dt + dur <= hi)
    )


def scenario_rows(match, label: int, kind: str, lo: int, hi: int, draw: int) -> list[dict]:
    """Rows after an interruption `[lo, hi)` of game time: the API features at every later
    snapshot, plus what the engine would not know. `kind` is `gap` or `start` (lo = 0)."""
    rows = []
    times = match.snapshot_times
    for i in snapshot_indices(match):
        t = times[i]
        if t < hi or (kind == "start" and t <= hi):
            continue
        row: dict[str, Any] = state_at(match, i)
        row |= {"match_id": match.match_id, "label": label, "kind": kind, "draw": draw}
        row |= {"length_s": hi - lo, "end_s": hi, "since_s": t - hi}
        for team, side in enumerate(SIDES):
            enemy = match.deaths[1 - team]
            for name, hidden in (("all", False), ("hidden", kind == "gap")):
                row[f"miss_{name}_{side}"] = _missing(enemy, lo, hi, -1, t, hidden)
                row[f"miss180_{name}_{side}"] = _missing(enemy, lo, hi, t - WINDOW_S, t, hidden)
            row[f"miss_mb_{side}"] = sum(
                1
                for claimed, dt in match.mid_boss
                if claimed == team and lo <= dt + MID_BOSS_CLAIM_DELAY_S < hi
            )
        row["k180_known"] = t - hi >= WINDOW_S
        prev_t = times[i - 1] if i > 0 else 0
        row["s180_known"] = kind == "gap" or prev_t >= hi
        row["mb_known"] = (hi - lo) < CREDIT_GAP_S if kind == "gap" else hi <= FEED_KNOWN_FROM_S
        rows.append(row)
    return rows


def simulate(matches: dict[int, Any], labels: dict[int, int]) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    rows: list[dict] = []
    for match_id in sorted(matches):
        match = matches[match_id]
        for length in GAPS_S:
            latest = match.duration_s - length
            for draw in range(DRAWS):
                if latest <= NO_DEATH_BEFORE_S:
                    continue
                lo = int(rng.integers(NO_DEATH_BEFORE_S, latest))
                rows += scenario_rows(match, labels[match_id], "gap", lo, lo + length, draw)
        for start in STARTS_S:
            rows += scenario_rows(match, labels[match_id], "start", 0, start, 0)
    return pd.DataFrame(rows)


def load_matches(ids: set[int]) -> dict[int, Any]:
    archive = dlns_archive_dir()
    out = {}
    for match_id in sorted(ids):
        with gzip.open(archive / f"{match_id}.json.gz", "rt") as fh:
            out[match_id] = normalize_match(json.load(fh))
    return out


# -- options ---------------------------------------------------------------------------------


def _short(frame: pd.DataFrame, which: str, mid_boss: bool) -> pd.DataFrame:
    out = frame.copy()
    for side in SIDES:
        out[f"{side}_kills"] -= out[f"miss_{which}_{side}"]
        out[f"{side}_kills_180s"] -= out[f"miss180_{which}_{side}"]
        if mid_boss:
            out[f"{side}_mid_boss"] -= np.where(out["mb_known"], 0, out[f"miss_mb_{side}"])
    return out


def _drop_terms(bundle: Bundle, frame: pd.DataFrame, tier: int, k180: Any, mb: Any) -> np.ndarray:
    """v5 tier `tier` with cumulative kills left out, and the 180 s kills and Mid Boss terms
    left out where `k180` / `mb` (row masks) are False."""
    model = bundle.tiers[tier]
    derived = dict(model.derive_frame(frame))
    derived["kill_diff"] = np.zeros(len(frame))
    derived["kill180_diff"] = np.where(k180, derived["kill180_diff"], 0.0)
    if tier >= 3:
        derived["mid_boss_diff"] = np.where(mb, derived["mid_boss_diff"], 0.0)
    return model.predict(derived)


def predictions(
    bundle: Bundle, fits: dict[str, Any], frame: pd.DataFrame, options: tuple[str, ...]
) -> dict[str, np.ndarray]:
    k180 = frame["k180_known"].to_numpy(dtype=bool)
    mb = frame["mb_known"].to_numpy(dtype=bool)
    s180 = frame["s180_known"].to_numpy(dtype=bool)
    none = np.zeros(len(frame), dtype=bool)
    tier1 = bundle.predict_frame(frame, 1)
    out = {"full": bundle.predict_frame(frame, 3), "A": tier1}

    def nested(which: str, plus: bool) -> np.ndarray:
        short = _short(frame, which, plus)
        t3, t2 = bundle.predict_frame(short, 3), bundle.predict_frame(short, 2)
        p = t3 if plus else np.where(mb, t3, t2)
        return np.where(s180, p, tier1)  # tiers 2-3 need souls per 180 s as an input

    def refit(structures: bool, use_k: bool, use_mb: bool) -> np.ndarray:
        p = np.empty(len(frame))
        has_k, has_mb = k180 & use_k, mb & use_mb
        for a in (False, True):
            for b in (False, True):
                mask = (has_k == a) & (has_mb == b)
                if mask.any():
                    name = variant_for(structures, a, b and structures)
                    p[mask] = fits[name].predict_frame(frame[mask])
        return p

    table = {
        "B": lambda: nested("all", False),
        "B+": lambda: nested("all", True),
        "Bh": lambda: nested("hidden", False),
        "C-min": lambda: refit(True, False, False),
        "C-k": lambda: refit(True, True, False),
        "C-km": lambda: refit(True, True, True),
        "C2": lambda: refit(False, False, False),
        "D-min": lambda: _drop_terms(bundle, frame, 3, none, none),
        "D-k": lambda: _drop_terms(bundle, frame, 3, k180, none),
        "D-km": lambda: _drop_terms(bundle, frame, 3, k180, mb),
        "D2": lambda: _drop_terms(bundle, frame, 2, none, none),
    }
    for name in options:
        if name != "A":
            out[name] = table[name]()
    return out


# -- measures --------------------------------------------------------------------------------


def _resamples(n_matches: int) -> np.ndarray:
    """How often each match is drawn in each of `N_BOOT` resamples: the same draws, in the
    same order, as `evaluate.bootstrap_ci` and `evaluate.paired_bootstrap` with seed 0."""
    rng = np.random.default_rng(0)
    return np.stack(
        [
            np.bincount(rng.integers(0, n_matches, n_matches), minlength=n_matches)
            for _ in range(N_BOOT)
        ]
    ).astype(float)


def _boot(index: np.ndarray, n: int, y: np.ndarray, p: np.ndarray, w: np.ndarray) -> dict:
    """Point value and resampled values of log loss, Brier and ECE (10 bins), from per-match
    sums: the same numbers as `evaluate.METRICS` on the resampled rows, without building them."""

    def per_match(values: np.ndarray) -> np.ndarray:
        return np.bincount(index, weights=values, minlength=n)

    clipped = np.clip(p, ev.EPS, 1 - ev.EPS)
    rows = per_match(np.ones(len(y)))
    sums = {
        "log_loss": per_match(-(y * np.log(clipped) + (1 - y) * np.log(1 - clipped))),
        "brier": per_match((p - y) ** 2),
    }
    out = {k: (float(v.sum() / rows.sum()), (w @ v) / (w @ rows)) for k, v in sums.items()}
    bins = np.minimum((p * 10).astype(int), 9)
    gap_point, gap_boot = 0.0, np.zeros(len(w))
    for b in range(10):
        diff = per_match(np.where(bins == b, p - y, 0.0))
        gap_point += abs(diff.sum())
        gap_boot += np.abs(w @ diff)
    out["ece"] = (float(gap_point / rows.sum()), gap_boot / (w @ rows))
    return out


def measure(frame: pd.DataFrame, preds: dict[str, np.ndarray], mask: np.ndarray) -> dict:
    y = frame["label"].to_numpy(dtype=float)[mask]
    ids, index = np.unique(frame["match_id"].to_numpy()[mask], return_inverse=True)
    w = _resamples(len(ids))
    full = preds["full"][mask]
    base = _boot(index, len(ids), y, preds["A"][mask], w)
    out: dict[str, Any] = {"rows": int(mask.sum()), "matches": int(len(ids))}
    for name, p_all in preds.items():
        p = p_all[mask]
        dist = np.abs(p - full) * 100.0
        own = _boot(index, len(ids), y, p, w)
        entry: dict[str, Any] = {k: v[0] for k, v in own.items()}
        entry["ci95"] = {
            k: (float(np.percentile(v[1], 2.5)), float(np.percentile(v[1], 97.5)))
            for k, v in own.items()
        }
        entry["distance_points"] = {
            "median": float(np.median(dist)),
            "p95": float(np.percentile(dist, 95)),
            "max": float(dist.max()),
        }
        if name != "A":
            entry["vs_A"] = {
                k: {
                    "diff": own[k][0] - base[k][0],
                    "lo": float(np.percentile(own[k][1] - base[k][1], 2.5)),
                    "hi": float(np.percentile(own[k][1] - base[k][1], 97.5)),
                }
                for k in own
            }
        out[name] = entry
    return out


def pools(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    kind = frame["kind"].to_numpy()
    length = frame["length_s"].to_numpy()
    since = frame["since_s"].to_numpy()
    out = {"gaps": kind == "gap", "starts": kind == "start"}
    for g in GAPS_S:
        out[f"gap_{g}s"] = (kind == "gap") & (length == g)
    for s in STARTS_S:
        out[f"start_{s}s"] = (kind == "start") & (length == s)
    out["gaps_first_180s"] = (kind == "gap") & (since < WINDOW_S)
    out["gaps_after_180s"] = (kind == "gap") & (since >= WINDOW_S)
    return out


def table(result: dict, pool: str) -> str:
    block = result[pool]
    lines = [
        f"{pool}: {block['rows']} rows, {block['matches']} matches",
        "| option | log loss [95 %] | minus A [95 %] | Brier | minus A [95 %] | ECE | "
        "distance median / p95 / max |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, e in block.items():
        if not isinstance(e, dict):
            continue
        lo, hi = e["ci95"]["log_loss"]
        d = e["distance_points"]
        row = f"| {name} | {e['log_loss']:.4f} [{lo:.4f}, {hi:.4f}] | "
        if "vs_A" in e:
            v = e["vs_A"]
            row += f"{v['log_loss']['diff']:+.4f} [{v['log_loss']['lo']:+.4f}, "
            row += f"{v['log_loss']['hi']:+.4f}] | {e['brier']:.4f} | "
            row += f"{v['brier']['diff']:+.4f} [{v['brier']['lo']:+.4f}, {v['brier']['hi']:+.4f}]"
        else:
            row += f"| {e['brier']:.4f} | "
        row += f" | {e['ece']:.3f} | {d['median']:.1f} / {d['p95']:.1f} / {d['max']:.1f} |"
        lines.append(row)
    return "\n".join(lines)


# -- main ------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default=str(MODELS_ROOT / "v5"))
    parser.add_argument("--split", default="val,train", help="comma-separated: train, val, test")
    parser.add_argument("--options", default=",".join(ALL_OPTIONS))
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    splits = tuple(args.split.split(","))
    options = tuple(args.options.split(","))
    unknown = set(options) - set(ALL_OPTIONS)
    if unknown or set(splits) - {"train", "val", "test"}:
        parser.error(f"unknown option or split: {sorted(unknown)} {splits}")

    bundle = Bundle.load(Path(args.model))
    data = load_data("eternus", "_f3")
    sets = _sets("highrank-dlnscal", data)
    result: dict[str, Any] = {
        "model_version": bundle.meta.get("model_version"),
        "seed": SEED,
        "draws": DRAWS,
        "label_source": "api",
    }

    # The recipe, checked: refitting tier 3's own feature set must give v5's tier 3 back.
    check = fit_variant(sets["fit"], sets["tune"], sets["cal"], anti_names(3))
    same = np.allclose(check.coef, bundle.tiers[3].coef, rtol=0, atol=1e-9) and np.isclose(
        check.cal_a, bundle.tiers[3].cal_a, rtol=0, atol=1e-9
    )
    result["recipe_reproduces_v5_tier3"] = bool(same)
    print(f"recipe reproduces v5 tier 3: {same}")
    if not same:
        return 1
    fits = {
        name: fit_variant(sets["fit"], sets["tune"], sets["cal"], names)
        for name, names in VARIANTS.items()
    }
    result["fits"] = {name: fit.to_json() for name, fit in fits.items()}
    for name, fit in fits.items():
        print(name, fit.names, "C", fit.info["C"], "Platt", round(fit.cal_a, 4))
        print("   coef", [round(float(c), 4) for c in fit.coef])

    parts = data.dlns_split.parts()
    for split in splits:
        part = parts[split]
        labels = {int(k): int(v) for k, v in part.groupby("match_id")["label"].first().items()}
        matches = load_matches(set(labels))
        frame = simulate(matches, labels)
        # The simulated rows carry the dataset's own features: checked on one column set.
        merged = frame.merge(
            part[["match_id", "game_time_s", "amber_kills", "sapphire_alive", "amber_base_lost"]],
            on=["match_id", "game_time_s"],
            suffixes=("", "_ds"),
            validate="many_to_one",
        )
        for col in ("amber_kills", "sapphire_alive", "amber_base_lost"):
            if not np.array_equal(merged[col], merged[f"{col}_ds"]) or len(merged) != len(frame):
                raise RuntimeError(f"simulated rows differ from the dataset in {col}")
        frame["label_source"] = "api"
        preds = predictions(bundle, fits, frame, options)
        result[split] = {}
        for pool, mask in pools(frame).items():
            result[split][pool] = measure(frame, preds, mask)
        missed = frame[[f"miss_all_{s}" for s in SIDES]].sum(axis=1)
        hidden = frame[[f"miss_hidden_{s}" for s in SIDES]].sum(axis=1)
        result[split]["missed_kills"] = {
            f"gap_{g}s": {
                "all_mean": float(missed[(frame.kind == "gap") & (frame.length_s == g)].mean()),
                "all_p95": float(
                    missed[(frame.kind == "gap") & (frame.length_s == g)].quantile(0.95)
                ),
                "hidden_mean": float(hidden[(frame.kind == "gap") & (frame.length_s == g)].mean()),
            }
            for g in GAPS_S
        }
        print(f"\n## {split}")
        print(json.dumps(result[split]["missed_kills"], indent=1))
        for pool in result[split]:
            if pool != "missed_kills":
                print()
                print(table(result[split], pool))
    out = writable_path(
        args.out or DATA_ROOT / "eval" / "kill_gap" / f"kill_gap_{'_'.join(splits)}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, default=float))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

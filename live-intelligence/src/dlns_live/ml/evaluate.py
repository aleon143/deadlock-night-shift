"""Metrics, match-level bootstrap intervals, breakdowns and broadcast-noise simulation."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from dlns_live.ml.features import TIER_KEYS

EPS = 1e-12


def log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error with equal-width bins on p(amber)."""
    index = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        mask = index == b
        if mask.any():
            total += mask.mean() * abs(p[mask].mean() - y[mask].mean())
    return float(total)


def auc(y: np.ndarray, p: np.ndarray) -> float:
    if y.min() == y.max():
        return float("nan")
    return float(roc_auc_score(y, p))


def accuracy(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p > 0.5) == (y == 1)))


METRICS: dict[str, Callable[[np.ndarray, np.ndarray], float]] = {
    "log_loss": log_loss,
    "brier": brier,
    "ece": ece,
    "auc": auc,
    "accuracy": accuracy,
}


def metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {name: fn(y, p) for name, fn in METRICS.items()}


def reliability(y: np.ndarray, p: np.ndarray, bins: int = 10) -> pd.DataFrame:
    index = np.minimum((p * bins).astype(int), bins - 1)
    rows = []
    for b in range(bins):
        mask = index == b
        if mask.any():
            rows.append(
                {
                    "bin": f"{b / bins:.1f}-{(b + 1) / bins:.1f}",
                    "n": int(mask.sum()),
                    "mean_predicted": float(p[mask].mean()),
                    "observed_amber_win": float(y[mask].mean()),
                }
            )
    return pd.DataFrame(rows)


def bootstrap_ci(
    match_ids: np.ndarray,
    y: np.ndarray,
    p: np.ndarray,
    n_boot: int = 500,
    seed: int = 0,
    names: tuple[str, ...] = ("log_loss", "brier", "ece", "auc", "accuracy"),
) -> dict[str, tuple[float, float]]:
    """95 % percentile intervals, resampling whole matches with replacement."""
    rng = np.random.default_rng(seed)
    order = np.argsort(match_ids, kind="stable")
    ids, y, p = match_ids[order], y[order], p[order]
    _, starts, counts = np.unique(ids, return_index=True, return_counts=True)
    row_blocks = [np.arange(s, s + c) for s, c in zip(starts, counts, strict=True)]
    samples: dict[str, list[float]] = {name: [] for name in names}
    for _ in range(n_boot):
        chosen = rng.integers(0, len(row_blocks), len(row_blocks))
        rows = np.concatenate([row_blocks[i] for i in chosen])
        for name in names:
            samples[name].append(METRICS[name](y[rows], p[rows]))
    return {
        name: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5)))
        for name, v in samples.items()
    }


def single_label_source(frame: pd.DataFrame) -> str:
    """Contract §5: label sources are never mixed in one reported metric."""
    if "label_source" not in frame.columns:
        raise ValueError("evaluation rows carry no label_source")
    sources = set(frame["label_source"])
    if len(sources) != 1:
        raise ValueError(f"metric would mix label sources: {sorted(map(str, sources))}")
    return str(next(iter(sources)))


def evaluate_frame(
    frame: pd.DataFrame, p: np.ndarray, n_boot: int = 500, seed: int = 0
) -> dict[str, Any]:
    """Point metrics, bootstrap intervals and sizes for predictions ``p`` on ``frame``."""
    y = frame["label"].to_numpy()
    out: dict[str, Any] = metrics(y, p)
    out["label_source"] = single_label_source(frame)
    out["n_rows"] = len(frame)
    out["n_matches"] = int(frame["match_id"].nunique())
    if n_boot:
        out["ci95"] = bootstrap_ci(frame["match_id"].to_numpy(), y, p, n_boot, seed)
    return out


def by_minute(frame: pd.DataFrame, p: np.ndarray) -> pd.DataFrame:
    """Metrics per snapshot time (the API samples at 3, 6, 9, 12, 15, 20, 25, ... minutes)."""
    y = frame["label"].to_numpy()
    minutes = (frame["game_time_s"].to_numpy() / 60).round().astype(int)
    rows = []
    for minute in sorted(set(minutes)):
        mask = minutes == minute
        rows.append({"minute": int(minute), "n_rows": int(mask.sum())} | metrics(y[mask], p[mask]))
    return pd.DataFrame(rows)


def by_column(frame: pd.DataFrame, p: np.ndarray, column: str) -> pd.DataFrame:
    y = frame["label"].to_numpy()
    values = frame[column].to_numpy()
    rows = []
    for value in sorted(set(values)):
        mask = values == value
        rows.append(
            {
                column: value,
                "n_matches": int(
                    frame["match_id"].to_numpy()[mask].size
                    and len(set(frame["match_id"].to_numpy()[mask]))
                ),
                "n_rows": int(mask.sum()),
            }
            | metrics(y[mask], p[mask])
        )
    return pd.DataFrame(rows)


# -- broadcast noise ----------------------------------------------------------------------


def _previous_gap(frame: pd.DataFrame) -> np.ndarray:
    """Seconds since the previous snapshot of the same match (the snapshot time for the first)."""
    previous = frame.groupby("match_id")["game_time_s"].shift(1).fillna(0.0)
    return (frame["game_time_s"] - previous).to_numpy()


def perturb(frame: pd.DataFrame, scenario: str, seed: int = 0) -> pd.DataFrame:
    """Return a copy of ``frame`` with one simulated broadcast degradation applied.

    * ``souls_round_1k``: team souls read as whole thousands (and the 180 s gain derived from
      two such readings).
    * ``souls_pm5``: every soul reading off by an independent uniform +-5 %; the 180 s gain is
      recomputed from two noisy readings, as a live engine would.
    * ``kills_pm1``: each team's kill count off by -1, 0 or +1 (equal chance), never negative.
    * ``alive_unknown_6``: respawn timers not read; everyone assumed alive.
    """
    rng = np.random.default_rng(seed)
    out = frame.copy()
    gap = _previous_gap(frame)
    if scenario in ("souls_round_1k", "souls_pm5"):
        for side in ("amber", "sapphire"):
            now = frame[f"{side}_souls"].to_numpy(dtype=float)
            before = now - frame[f"{side}_souls_180s"].to_numpy(dtype=float) * gap / 180.0
            if scenario == "souls_round_1k":
                noisy_now, noisy_before = np.round(now, -3), np.round(before, -3)
            else:
                noisy_now = now * (1 + rng.uniform(-0.05, 0.05, len(now)))
                noisy_before = before * (1 + rng.uniform(-0.05, 0.05, len(now)))
            out[f"{side}_souls"] = np.maximum(noisy_now, 1.0)
            out[f"{side}_souls_180s"] = (noisy_now - noisy_before) * 180.0 / gap
    elif scenario == "kills_pm1":
        for side in ("amber", "sapphire"):
            delta = rng.integers(-1, 2, len(frame))
            out[f"{side}_kills"] = np.maximum(frame[f"{side}_kills"].to_numpy() + delta, 0)
    elif scenario == "alive_unknown_6":
        out["amber_alive"] = 6.0
        out["sapphire_alive"] = 6.0
    else:
        raise ValueError(f"unknown scenario {scenario!r}")
    return out


SCENARIOS = ("souls_round_1k", "souls_pm5", "kills_pm1", "alive_unknown_6")


def latency(
    model: Any, rows: list[dict[str, float]], repeats: int = 3
) -> dict[str, dict[str, float]]:
    """Per-call latency of ``model.predict`` in milliseconds, per tier actually used."""
    out: dict[str, dict[str, float]] = {}
    for tier in (0, 1, 2, 3):
        keep = {k for t in range(tier + 1) for k in TIER_KEYS[t]}
        inputs = [{k: (v if k in keep else None) for k, v in row.items()} for row in rows]
        for features in inputs[:50]:
            model.predict(features)  # warm-up
        timings = []
        for _ in range(repeats):
            for features in inputs:
                start = time.perf_counter()
                model.predict(features)
                timings.append((time.perf_counter() - start) * 1000)
        out[str(tier)] = {
            "calls": len(timings),
            "median_ms": float(np.median(timings)),
            "p99_ms": float(np.percentile(timings, 99)),
            "max_ms": float(np.max(timings)),
        }
    return out


def paired_bootstrap(
    match_ids: np.ndarray,
    y: np.ndarray,
    p_new: np.ndarray,
    p_base: np.ndarray,
    n_boot: int = 1000,
    seed: int = 0,
    names: tuple[str, ...] = ("log_loss", "brier", "auc"),
) -> dict[str, dict[str, float]]:
    """``metric(p_new) - metric(p_base)`` with a 95 % interval from one shared match-level
    resample per replicate (paired: both models see the same matches)."""
    rng = np.random.default_rng(seed)
    order = np.argsort(match_ids, kind="stable")
    ids, y, p_new, p_base = match_ids[order], y[order], p_new[order], p_base[order]
    _, starts, counts = np.unique(ids, return_index=True, return_counts=True)
    blocks = [np.arange(s, s + c) for s, c in zip(starts, counts, strict=True)]
    diffs: dict[str, list[float]] = {name: [] for name in names}
    for _ in range(n_boot):
        rows = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        for name in names:
            fn = METRICS[name]
            diffs[name].append(fn(y[rows], p_new[rows]) - fn(y[rows], p_base[rows]))
    return {
        name: {
            "diff": METRICS[name](y, p_new) - METRICS[name](y, p_base),
            "lo": float(np.nanpercentile(v, 2.5)),
            "hi": float(np.nanpercentile(v, 97.5)),
        }
        for name, v in diffs.items()
    }


def row_losses(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def paired(
    rows: pd.DataFrame, a: str, b: str, level: float = 0.95, n_boot: int = 10_000, seed: int = 7
) -> dict[str, Any]:
    """Mean log loss of column ``a`` minus ``b`` and its interval over resampled **series**
    (``group``): games of one series share the teams, so this is stricter than matches."""
    y = rows["label"].to_numpy(float)
    la, lb = row_losses(y, rows[a].to_numpy()), row_losses(y, rows[b].to_numpy())
    g = pd.DataFrame({"g": rows["group"].to_numpy(), "d": la - lb, "n": 1}).groupby("g").sum()
    d, n = g["d"].to_numpy(), g["n"].to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(g), (n_boot, len(g)))
    boot = d[pick].sum(1) / n[pick].sum(1)
    tail = (1 - level) / 2
    return {
        "matches": int(rows["match_id"].nunique()), "series": len(g), "rows": len(rows),
        "log_loss": [float(la.mean()), float(lb.mean())], "diff": float((la - lb).mean()),
        "ci": [float(x) for x in np.quantile(boot, [tail, 1 - tail])], "level": level,
        "auc": [auc(y, rows[a].to_numpy()), auc(y, rows[b].to_numpy())],
        "ece": [ece(y, rows[a].to_numpy()), ece(y, rows[b].to_numpy())],
    }  # fmt: skip

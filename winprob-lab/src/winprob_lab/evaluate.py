"""Metrics, paired bootstrap intervals over groups, and the Night Shift walk-forward.

The metric definitions are the research project's (``ml/evaluate.py`` at commit fd292eed).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from winprob_lab.model import platt_slope, sigmoid

EPS = 1e-12
N_BOOT = 2000
SEED = 7


def row_loss(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def log_loss(y: np.ndarray, p: np.ndarray) -> float:
    return float(row_loss(y, p).mean())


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
    """Area under the ROC curve (rank statistic, ties get the mean rank)."""
    pos = y == 1
    n_pos, n_neg = int(pos.sum()), int((~pos).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    ranks = pd.Series(p).rank(method="average").to_numpy()
    return float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def calibration_slope(y: np.ndarray, p: np.ndarray) -> float:
    """Slope of a logistic regression of the result on ``logit(p)`` without intercept: 1 is
    ideal, below 1 the probabilities are too extreme, above 1 too timid."""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return platt_slope(np.log(p / (1 - p)), y)


def metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {
        "log_loss": log_loss(y, p),
        "brier": brier(y, p),
        "auc": auc(y, p),
        "ece": ece(y, p),
        "cal_slope": calibration_slope(y, p),
    }


def _group_sums(groups: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per group: the sum of ``values`` and the row count (groups in sorted order)."""
    _, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    return np.bincount(inverse, weights=values), counts.astype(float)


def mean_ci(
    groups: np.ndarray, values: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED
) -> dict[str, float]:
    """Row mean of ``values`` with a 95 % percentile interval, resampling whole groups.

    Used for a model's log loss (``values`` = row losses) and for a paired difference
    (``values`` = row loss of one model minus the other's).
    """
    sums, counts = _group_sums(groups, values)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(sums), size=(n_boot, len(sums)))
    boot = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    return {
        "mean": float(sums.sum() / counts.sum()),
        "lo": float(np.percentile(boot, 2.5)),
        "hi": float(np.percentile(boot, 97.5)),
        "groups": len(sums),
    }


def paired(frame: pd.DataFrame, p_new: np.ndarray, p_base: np.ndarray) -> dict[str, float]:
    """Log loss of ``p_new`` minus that of ``p_base`` over the rows of ``frame``."""
    y = frame["label"].to_numpy(dtype=float)
    return mean_ci(frame["group"].to_numpy(), row_loss(y, p_new) - row_loss(y, p_base))


# -- Night Shift walk-forward -------------------------------------------------------------------

N_BLOCKS = 10


def series_blocks(frame: pd.DataFrame, n_blocks: int = N_BLOCKS) -> pd.DataFrame:
    """One row per series: first start, last end and block (1..n), in order of first start."""
    end = frame["start_time"] + frame["duration_s"]
    spans = (
        frame.assign(end=end)
        .groupby("group")
        .agg(first=("start_time", "min"), last_end=("end", "max"))
        .sort_values(["first", "last_end"])
    )
    spans["block"] = np.arange(len(spans)) * n_blocks // len(spans) + 1
    return spans


def walk_forward(
    frame: pd.DataFrame, scores: Mapping[str, np.ndarray], n_blocks: int = N_BLOCKS
) -> tuple[pd.DataFrame, dict[str, dict[int, float]]]:
    """Calibrated probabilities for blocks 2..n, each model's slope fitted on the past only.

    For block ``k`` the Platt slope of a model is fitted on the rows of series that ended before
    the first start of block ``k``. Returns the scored rows (with ``block`` and one ``p_<name>``
    column per model) and the slopes used.
    """
    spans = series_blocks(frame, n_blocks)
    block = frame["group"].map(spans["block"]).to_numpy()
    last_end = frame["group"].map(spans["last_end"]).to_numpy()
    y = frame["label"].to_numpy(dtype=float)
    out = frame.assign(block=block)
    slopes: dict[str, dict[int, float]] = {name: {} for name in scores}
    probs = {name: np.full(len(frame), np.nan) for name in scores}
    for k in range(2, n_blocks + 1):
        held = block == k
        past = last_end < spans.loc[spans["block"] == k, "first"].min()
        if past.sum() == 0 or (block[past] >= k).any():
            raise AssertionError("walk-forward: the calibration rows are not all in the past")
        for name, z in scores.items():
            a = platt_slope(z[past], y[past])
            slopes[name][k] = a
            probs[name][held] = sigmoid(a * z[held])
    for name in scores:
        out[f"p_{name}"] = probs[name]
    return out[block >= 2].reset_index(drop=True), slopes


def leave_one_block_out(scored: pd.DataFrame, new: str, base: str) -> dict[int, float]:
    """The paired difference with each scored block left out in turn."""
    y = scored["label"].to_numpy(dtype=float)
    delta = row_loss(y, scored[f"p_{new}"].to_numpy()) - row_loss(y, scored[f"p_{base}"].to_numpy())
    blocks = scored["block"].to_numpy()
    return {int(k): float(delta[blocks != k].mean()) for k in np.unique(blocks)}


def by_minute(frame: pd.DataFrame, probs: Mapping[str, np.ndarray]) -> list[dict[str, Any]]:
    y = frame["label"].to_numpy(dtype=float)
    minutes = (frame["game_time_s"].to_numpy() / 60.0).round().astype(int)
    rows = []
    for minute in sorted(set(minutes)):
        mask = minutes == minute
        if mask.sum() < 30:
            continue
        row: dict[str, Any] = {"minute": int(minute), "rows": int(mask.sum())}
        for name, p in probs.items():
            row[name] = log_loss(y[mask], p[mask])
        rows.append(row)
    return rows

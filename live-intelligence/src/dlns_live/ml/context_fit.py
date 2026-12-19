"""Fitting of the pre-game context features and the context head (used by training and the
ablation study). Tuning uses DLNS training games only (``start < cut_val``).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.herostats import output_path as herostats_path
from dlns_live.acquire.paths import dlns_registry_dir
from dlns_live.ml.context import (
    CONTEXT_FEATURES,
    ContextModel,
    HeroPrior,
    RankedHeroPrior,
    TeamRatings,
    context_of_row,
    games_from_context_frame,
)
from dlns_live.ml.model import ContextHead, TierModel, _log_loss, _sigmoid, fit_context_head

ELO_K = (8.0, 16.0, 24.0, 32.0, 48.0, 64.0, 96.0, 128.0)
ELO_HALF_LIFE = (None, 45.0, 90.0, 180.0, 365.0)
HERO_SHRINK = (5.0, 10.0, 20.0, 40.0, 80.0)
HEAD_C = (0.01, 0.03, 0.1, 0.3, 1.0, 10.0)
CV_FOLDS = 5


def known_teams(registry: Path) -> set[str]:
    with open(registry / "teams.csv", newline="") as fh:
        return {row["team_id"] for row in csv.DictReader(fh)}


def tune_elo(ctx: pd.DataFrame, cut_val: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """K and half-life by Elo's own pre-game log loss over DLNS training-period games."""
    games = games_from_context_frame(ctx)
    grid = []
    for k in ELO_K:
        for half_life in ELO_HALF_LIFE:
            ratings = TeamRatings(games, k, half_life)
            grid.append(
                {
                    "k": k,
                    "half_life_days": half_life,
                    "train_log_loss": ratings.expected_log_loss(end=cut_val),
                }
            )
    best = min(grid, key=lambda r: r["train_log_loss"])
    return best, grid


def tune_hero_shrink(ctx: pd.DataFrame, cut_val: int) -> tuple[float, list[dict[str, Any]]]:
    """Shrinkage by the in-sample log loss of a one-parameter logistic on DLNS training games."""
    games = games_from_context_frame(ctx)
    train = [g for g in games if g.start < cut_val and g.amber_heroes and g.sapphire_heroes]
    y = np.array([float(g.amber_won) for g in train])
    grid = []
    for shrink in HERO_SHRINK:
        prior = HeroPrior(games, shrink)
        x = np.array([prior.score(g.amber_heroes, g.sapphire_heroes, g.start) for g in train])
        best = min((_log_loss(y, _sigmoid(beta * x)), beta) for beta in np.linspace(0.0, 20.0, 401))
        grid.append({"shrink": shrink, "train_log_loss": best[0], "beta": float(best[1])})
    chosen = min(grid, key=lambda r: r["train_log_loss"])
    return float(chosen["shrink"]), grid


def build_context_model(ctx: pd.DataFrame, cut_val: int) -> tuple[ContextModel, dict[str, Any]]:
    elo, elo_grid = tune_elo(ctx, cut_val)
    shrink, hero_grid = tune_hero_shrink(ctx, cut_val)
    games = games_from_context_frame(ctx)
    path = herostats_path()
    ranked = RankedHeroPrior.from_api(json.loads(path.read_text())) if path.exists() else None
    model = ContextModel(
        ratings=TeamRatings(games, elo["k"], elo["half_life_days"]),
        heroes=HeroPrior(games, shrink),
        ranked=ranked,
        known_teams=known_teams(dlns_registry_dir()),
    )
    info = {"elo": elo, "elo_grid": elo_grid, "hero_shrink": shrink, "hero_grid": hero_grid}
    return model, info


def match_context(model: ContextModel, ctx: pd.DataFrame) -> pd.DataFrame:
    """Per-match context features (NaN when unavailable)."""
    rows = []
    for row in ctx.itertuples(index=False):
        feats, used = model.features(context_of_row(row))
        rows.append(
            {"match_id": int(row.match_id)} | {k: feats.get(k, np.nan) for k in CONTEXT_FEATURES}
        )
    return pd.DataFrame(rows)


def context_arrays(frame: pd.DataFrame, names: tuple[str, ...]) -> dict[str, np.ndarray]:
    """Context columns of ``frame`` for a head: unavailable -> 0 (no information)."""
    return {n: np.nan_to_num(frame[n].to_numpy(dtype=float), nan=0.0) for n in names}


def cv_folds(train: pd.DataFrame) -> np.ndarray:
    """Fold index per row: ``CV_FOLDS`` contiguous blocks of series in order of first start."""
    order = train.groupby("group")["start_time"].min().sort_values(kind="stable").index
    fold_of = {g: i * CV_FOLDS // len(order) for i, g in enumerate(order)}
    return train["group"].map(fold_of).to_numpy()


def fold_fit_columns(
    cmodel: ContextModel,
    ctx: pd.DataFrame,
    train: pd.DataFrame,
    names: tuple[str, ...],
    folds: np.ndarray,
    held_fold: int,
) -> dict[str, np.ndarray]:
    """Context columns of the fitting rows (folds before ``held_fold``) for forward-chaining
    CV, built only from results available strictly before the held fold's first kickoff.

    Every game of the held fold and of later folds starts at or after that cutoff (folds are
    blocks of series ordered by first start), so no held or later outcome can reach a fitting
    input, not even through the Elo history of an earlier game."""
    cutoff = int(train.loc[folds == held_fold, "start_time"].min())
    per_match = match_context(cmodel.restricted(cutoff), ctx)
    fit = train.loc[folds < held_fold, ["match_id"]]
    return context_arrays(fit.merge(per_match, on="match_id", how="left"), names)


def cv_head_c(
    model: TierModel,
    train: pd.DataFrame,
    names: tuple[str, ...],
    side_prior: bool,
    cmodel: ContextModel | None = None,
    ctx: pd.DataFrame | None = None,
) -> tuple[float, dict[str, float]]:
    """L2 strength by forward-chaining grouped CV over DLNS train series: fold ``f`` (1 ..
    ``CV_FOLDS - 1``) is predicted by a head fitted on folds ``< f``. The fitting rows' context
    features are rebuilt from the history available before fold ``f``
    (:func:`fold_fit_columns`); the held rows keep their own pre-game features (``train``'s
    columns, results available before each game), exactly what a live prediction sees."""
    if names and (cmodel is None or ctx is None):
        raise ValueError("context features need cmodel and ctx for leak-free CV inputs")
    folds = cv_folds(train)
    derived = model.derive_frame(train)
    z, tmin = model.score(derived), np.asarray(derived["tmin"], dtype=float)
    y = train["label"].to_numpy(dtype=float)
    held_cols = context_arrays(train, names)
    plans = []
    for f in range(1, CV_FOLDS):
        fit, held = folds < f, folds == f
        if not fit.any() or not held.any():
            continue
        fit_cols = (
            fold_fit_columns(cmodel, ctx, train, names, folds, f)  # type: ignore[arg-type]
            if names
            else {}
        )
        plans.append((fit, held, fit_cols))
    n_held = sum(int(held.sum()) for _, held, _ in plans)
    scores = {}
    for c in HEAD_C:
        total = 0.0
        for fit, held, fit_cols in plans:
            head = fit_context_head(z[fit], tmin[fit], fit_cols, y[fit], names, c, side_prior)
            held_ctx = {k: v[held] for k, v in held_cols.items()}
            p = _sigmoid(head.logit(z[held], tmin[held], held_ctx))
            total += _log_loss(y[held], p) * held.sum()
        scores[str(c)] = float(total / n_held)
    best = min(HEAD_C, key=lambda c: scores[str(c)])
    return best, scores


def fit_head(
    model: TierModel,
    train: pd.DataFrame,
    names: tuple[str, ...],
    side_prior: bool,
    cmodel: ContextModel | None = None,
    ctx: pd.DataFrame | None = None,
) -> ContextHead:
    c, scores = cv_head_c(model, train, names, side_prior, cmodel, ctx)
    derived = model.derive_frame(train)
    head = fit_context_head(
        model.score(derived),
        np.asarray(derived["tmin"], dtype=float),
        context_arrays(train, names),
        train["label"].to_numpy(dtype=float),
        names,
        c,
        side_prior,
    )
    head.info |= {"cv_log_loss": scores, "cv": "forward-chaining, past-only fit features"}
    return head


def head_predict(model: TierModel, head: ContextHead, frame: pd.DataFrame) -> np.ndarray:
    derived = model.derive_frame(frame)
    return _sigmoid(
        head.logit(model.score(derived), derived["tmin"], context_arrays(frame, head.features))
    )

"""Fitting of the pre-game context features and the context head (used by training and the
ablation study). Tuning uses DLNS training games only (``start < cut_val``).

Inside the context head's forward-chaining CV, Elo's K and half-life are re-tuned per held fold
on the results that ended before that fold's first kickoff (:func:`fold_inputs`), so no held
or later outcome can reach a fold's hyperparameters or fitting inputs.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.herostats import output_path as herostats_path
from dlns_live.acquire.paths import dlns_registry_dir
from dlns_live.ml.context import (
    CONTEXT_FEATURES,
    ContextModel,
    GameResult,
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
    with open(registry / "teams.csv", encoding="utf-8", newline="") as fh:
        return {row["team_id"] for row in csv.DictReader(fh)}


def tune_elo(ctx: pd.DataFrame, cut_val: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """K and half-life by Elo's own pre-game log loss over DLNS training-period games."""
    return tune_elo_games(games_from_context_frame(ctx), cut_val)


def tune_elo_games(
    games: Sequence[GameResult], end: int | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """K and half-life by Elo's own pre-game log loss over ``games`` starting before ``end``
    (all of them when ``None``). Each game is scored with the results available before its
    start, so only outcomes inside ``games`` can influence the choice."""
    grid = []
    for k in ELO_K:
        for half_life in ELO_HALF_LIFE:
            ratings = TeamRatings(games, k, half_life)
            grid.append(
                {
                    "k": k,
                    "half_life_days": half_life,
                    "train_log_loss": ratings.expected_log_loss(end=end),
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


@dataclass
class FoldInputs:
    """Context inputs of one forward-chaining CV fold."""

    fit: dict[str, np.ndarray]  # fitting rows (folds < held), past-only history and parameters
    held: dict[str, np.ndarray]  # held rows, pre-game features with the fold's parameters
    cutoff: int  # first kickoff of the held fold
    elo: dict[str, Any] | None  # K / half-life chosen on results ended before ``cutoff``


def fold_context_model(
    cmodel: ContextModel, cutoff: int
) -> tuple[ContextModel, dict[str, Any] | None]:
    """``cmodel`` with Elo's K and half-life re-tuned (same grid, same criterion as
    :func:`tune_elo`) on the results that ended strictly before ``cutoff``. The full history is
    kept: a game's features still use only results available before its own start."""
    if cmodel.ratings is None:
        return cmodel, None
    past = [g for g in cmodel.ratings.games if g.available_at < cutoff]
    best, _ = tune_elo_games(past)
    best = best | {"n_results": len(past)}
    ratings = TeamRatings(cmodel.ratings.games, best["k"], best["half_life_days"])
    return replace(cmodel, ratings=ratings), best


def fold_inputs(
    cmodel: ContextModel,
    ctx: pd.DataFrame,
    train: pd.DataFrame,
    names: tuple[str, ...],
    folds: np.ndarray,
    held_fold: int,
) -> FoldInputs:
    """Context columns for forward-chaining CV fold ``held_fold``.

    Elo's K and half-life are chosen on results that ended before the held fold's first kickoff
    (:func:`fold_context_model`). The fitting rows (folds before ``held_fold``) get features
    built only from those results with those parameters; every game of the held fold and of
    later folds starts at or after the cutoff (folds are blocks of series ordered by first
    start), so no held or later outcome can reach a fitting input or the fold's parameters. The
    held rows get their own pre-game features (results before each game) with the same
    parameters, exactly what a live prediction with parameters fixed at the cutoff would see."""
    cutoff = int(train.loc[folds == held_fold, "start_time"].min())
    fold_model, elo = fold_context_model(cmodel, cutoff)
    fit = train.loc[folds < held_fold, ["match_id"]]
    held = train.loc[folds == held_fold, ["match_id"]]
    past = match_context(fold_model.restricted(cutoff), ctx)
    full = match_context(fold_model, ctx)
    return FoldInputs(
        fit=context_arrays(fit.merge(past, on="match_id", how="left"), names),
        held=context_arrays(held.merge(full, on="match_id", how="left"), names),
        cutoff=cutoff,
        elo=elo,
    )


def fold_fit_columns(
    cmodel: ContextModel,
    ctx: pd.DataFrame,
    train: pd.DataFrame,
    names: tuple[str, ...],
    folds: np.ndarray,
    held_fold: int,
) -> dict[str, np.ndarray]:
    """Fitting-row context columns of fold ``held_fold`` (see :func:`fold_inputs`)."""
    return fold_inputs(cmodel, ctx, train, names, folds, held_fold).fit


def cv_fold_inputs(
    cmodel: ContextModel, ctx: pd.DataFrame, train: pd.DataFrame, names: tuple[str, ...]
) -> list[FoldInputs | None]:
    """:func:`fold_inputs` for folds 1 .. ``CV_FOLDS - 1`` (``None`` for an empty fold)."""
    folds = cv_folds(train)
    out: list[FoldInputs | None] = []
    for f in range(1, CV_FOLDS):
        if not (folds < f).any() or not (folds == f).any():
            out.append(None)
            continue
        out.append(fold_inputs(cmodel, ctx, train, names, folds, f))
    return out


def cv_head_c(
    model: TierModel,
    train: pd.DataFrame,
    names: tuple[str, ...],
    side_prior: bool,
    cmodel: ContextModel | None = None,
    ctx: pd.DataFrame | None = None,
) -> tuple[float, dict[str, float]]:
    """L2 strength by forward-chaining grouped CV over DLNS train series: fold ``f`` (1 ..
    ``CV_FOLDS - 1``) is predicted by a head fitted on folds ``< f``. Per fold, Elo's K and
    half-life are re-tuned on the results that ended before fold ``f``'s first kickoff, the
    fitting rows' features are rebuilt from those results with those parameters, and the held
    rows get their pre-game features with the same parameters (:func:`fold_inputs`).

    Returns ``(C, {str(C): CV log loss})``; :func:`cv_head_c_detail` also returns the folds."""
    c, scores, _ = cv_head_c_detail(model, train, names, side_prior, cmodel, ctx)
    return c, scores


def cv_head_c_detail(
    model: TierModel,
    train: pd.DataFrame,
    names: tuple[str, ...],
    side_prior: bool,
    cmodel: ContextModel | None = None,
    ctx: pd.DataFrame | None = None,
) -> tuple[float, dict[str, float], list[dict[str, Any]]]:
    if names and (cmodel is None or ctx is None):
        raise ValueError("context features need cmodel and ctx for leak-free CV inputs")
    folds = cv_folds(train)
    derived = model.derive_frame(train)
    z, tmin = model.score(derived), np.asarray(derived["tmin"], dtype=float)
    y = train["label"].to_numpy(dtype=float)
    inputs = (
        cv_fold_inputs(cmodel, ctx, train, names)  # type: ignore[arg-type]
        if names
        else [None] * (CV_FOLDS - 1)
    )
    plans = []
    for f in range(1, CV_FOLDS):
        fit, held = folds < f, folds == f
        if not fit.any() or not held.any():
            continue
        fi = inputs[f - 1]
        plans.append((f, fit, held, fi))
    n_held = sum(int(held.sum()) for _, _, held, _ in plans)
    scores = {}
    for c in HEAD_C:
        total = 0.0
        for _, fit, held, fi in plans:
            fit_cols = fi.fit if fi is not None else {}
            held_ctx = fi.held if fi is not None else {}
            head = fit_context_head(z[fit], tmin[fit], fit_cols, y[fit], names, c, side_prior)
            p = _sigmoid(head.logit(z[held], tmin[held], held_ctx))
            total += _log_loss(y[held], p) * held.sum()
        scores[str(c)] = float(total / n_held)
    best = min(HEAD_C, key=lambda c: scores[str(c)])
    detail = [
        {
            "fold": f,
            "fit_matches": int(train.loc[fit, "match_id"].nunique()),
            "held_matches": int(train.loc[held, "match_id"].nunique()),
            "cutoff": None if fi is None else fi.cutoff,
            "elo": None if fi is None else fi.elo,
        }
        for f, fit, held, fi in plans
    ]
    return best, scores, detail


def fit_head(
    model: TierModel,
    train: pd.DataFrame,
    names: tuple[str, ...],
    side_prior: bool,
    cmodel: ContextModel | None = None,
    ctx: pd.DataFrame | None = None,
) -> ContextHead:
    c, scores, detail = cv_head_c_detail(model, train, names, side_prior, cmodel, ctx)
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
    head.info |= {
        "cv_log_loss": scores,
        "cv": "forward-chaining, past-only fit features, Elo K/half-life tuned per fold",
        "cv_folds": detail,
    }
    return head


def head_predict(model: TierModel, head: ContextHead, frame: pd.DataFrame) -> np.ndarray:
    derived = model.derive_frame(frame)
    return _sigmoid(
        head.logit(model.score(derived), derived["tmin"], context_arrays(frame, head.features))
    )

"""Should the Mid Boss count for more later in the game? (owner question 2026-12-20)

Compares v5 (``models/v5``, recipe ``highrank-dlnscal``) at tier 3 with three kinds of change,
on the DLNS validation split (selection) and, once per chosen variant, on the DLNS test split:

1. Recent Mid Boss: an opt-in extra (claims in the last N s, or exponentially decayed claims,
   amber minus sapphire) fitted the v5 way (ranked Eternus fit, Platt on DLNS train).
   N or the decay constant is chosen on DLNS validation only.
2. Mid Boss time profile fitted on DLNS: the three Mid Boss coefficients (early, late,
   mid-game bump) refitted on DLNS train with every other v5 coefficient held fixed; without a
   penalty, and with an L2 pull toward v5 whose strength is chosen inside DLNS train (as
   ``dlns_live.ml.pro_adapt``). The whole-tier refit of ``pro_adapt`` is reported too.
3. Both: the recency block fitted on DLNS on top of v5, and with the Mid Boss block refitted.

Metric: log loss, paired by match (candidate minus v5), 95 % interval from 1000 match-level
bootstrap resamples (``evaluate.paired_bootstrap``, seed 0), as in the ablation report. A
change is worth adopting only if the test interval lies entirely below 0.

    uv run python scripts/mid_boss_experiment.py --out data/eval/mid_boss_experiment.json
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
from scipy.optimize import minimize

from dlns_live.acquire.highrank import iter_matches
from dlns_live.acquire.paths import data_root, dlns_archive_dir
from dlns_live.config import writable_path
from dlns_live.ml import evaluate as ev
from dlns_live.ml.features import (
    MID_BOSS_CLAIM_DELAY_S,
    PayloadError,
    mid_boss_recency_at,
    mid_boss_recency_keys,
    normalize_match,
    snapshot_indices,
)
from dlns_live.ml.model import (
    MID_BOSS_RECENCY_DERIVED,
    TIME_CAP_MIN,
    Bundle,
    TierModel,
    _logistic_matrix,
    _sigmoid,
    calibrate,
    derive,
    fit_logistic,
    frame_getter,
)
from dlns_live.ml.pro_adapt import Refit, choose_lambda, inner_prior
from dlns_live.ml.train import dlns_fit_cal, load_data

N_BOOT = 1000
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)
MINUTES = (0, 10, 20, 30, 40)
PHASES = (("<15 min", 0, 15), ("15-30 min", 15, 30), (">=30 min", 30, 10_000))
TIER = 3
MB = "mid_boss_diff"


# -- data ------------------------------------------------------------------------------------


def _rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    match = normalize_match(payload)
    out = []
    for i in snapshot_indices(match):
        t = match.snapshot_times[i]
        row: dict[str, Any] = {"match_id": match.match_id, "game_time_s": float(t)}
        row |= mid_boss_recency_at(match, i)
        for team, side in enumerate(("amber", "sapphire")):
            row[f"_check_{side}_mid_boss"] = float(
                sum(1 for c, dt in match.mid_boss if c == team and dt + MID_BOSS_CLAIM_DELAY_S <= t)
            )
        out.append(row)
    return out


def recency_table(dlns_ids: set[int], highrank_ids: set[int]) -> tuple[pd.DataFrame, list]:
    """Recency features per (match, snapshot), recomputed from the raw payloads, plus every
    DLNS claim (match, team, kill time) for the descriptive section."""
    rows: list[dict[str, Any]] = []
    claims: list[tuple[int, int, int]] = []
    archive = dlns_archive_dir()
    for match_id in sorted(dlns_ids):
        with gzip.open(archive / f"{match_id}.json.gz", "rt") as fh:
            payload = json.load(fh)
        rows += _rows(payload)
        claims += [(match_id, c, dt) for c, dt in normalize_match(payload).mid_boss]
    for payload in iter_matches(data_root() / "api_highrank" / "eternus"):
        if payload["match_id"] in highrank_ids:
            try:
                rows += _rows(payload)
            except PayloadError:
                continue
    table = pd.DataFrame(rows).drop_duplicates(["match_id", "game_time_s"])
    return table, claims


def attach(frame: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    out = frame.merge(table, on=["match_id", "game_time_s"], how="left", validate="one_to_one")
    keys = list(mid_boss_recency_keys())
    if out[keys].isna().any().any():
        raise RuntimeError("recency features missing for some rows")
    for side in ("amber", "sapphire"):
        if not np.array_equal(out[f"{side}_mid_boss"], out[f"_check_{side}_mid_boss"]):
            raise RuntimeError("recomputed Mid Boss counts differ from the dataset")
    return out


# -- evaluation ------------------------------------------------------------------------------


def compare(frame: pd.DataFrame, p_new: np.ndarray, p_base: np.ndarray) -> dict[str, Any]:
    y, ids = frame["label"].to_numpy(dtype=float), frame["match_id"].to_numpy()
    out: dict[str, Any] = {
        "matches": int(frame["match_id"].nunique()),
        "rows": len(frame),
        "new": ev.metrics(y, p_new),
        "base": ev.metrics(y, p_base),
        "paired": ev.paired_bootstrap(ids, y, p_new, p_base, N_BOOT, names=("log_loss", "brier")),
        "by_phase": {},
    }
    minutes = frame["game_time_s"].to_numpy() / 60.0
    for label, lo, hi in PHASES:
        m = (minutes >= lo) & (minutes < hi)
        if m.sum() > 0:
            out["by_phase"][label] = {
                "rows": int(m.sum()),
                "matches": int(len(np.unique(ids[m]))),
            } | ev.paired_bootstrap(ids[m], y[m], p_new[m], p_base[m], N_BOOT, names=("log_loss",))
    return out


def profile(weights_raw: np.ndarray) -> dict[str, float]:
    """Win-% points one unit of the feature adds at an even game, at MINUTES."""
    out = {}
    for minute in MINUTES:
        v = min(minute, TIME_CAP_MIN) / TIME_CAP_MIN
        beta = weights_raw @ np.array([1.0 - v, v, 4.0 * v * (1.0 - v)])
        out[str(minute)] = float(100.0 * (_sigmoid(beta) - 0.5))
    return out


def block_raw(model: TierModel, name: str) -> np.ndarray:
    """Calibrated raw-unit time weights of one advantage feature of a logistic tier model."""
    assert model.coef is not None and model.scale is not None
    from dlns_live.ml.model import anti_names

    i = anti_names(model.tier, model.extras).index(name)
    sl = slice(3 * i, 3 * i + 3)
    return model.cal_a * model.coef[sl] / model.scale[sl]


# -- DLNS-fitted blocks on top of v5 -------------------------------------------------------------


def _time_cols(values: np.ndarray, tmin: np.ndarray) -> np.ndarray:
    v = np.clip(tmin, 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
    return np.column_stack([values * (1 - v), values * v, values * 4 * v * (1 - v)])


class BlockFit:
    """``logit = offset(v5 without the refitted blocks) + sum_blocks cols @ b``, ``b >= 0``.

    Blocks are named advantage features (``mid_boss_diff`` or a recency extra). A refitted v5
    feature leaves the offset; its prior is v5's calibrated weights, a new feature's prior 0.
    Columns are scaled by their DLNS-train standard deviation; the L2 penalty ``lam`` pulls
    ``b`` toward the prior in those scaled units.
    """

    def __init__(self, model: TierModel, blocks: tuple[str, ...], lam: float = 0.0) -> None:
        self.model, self.blocks, self.lam = model, blocks, lam
        self.scale: np.ndarray | None = None
        self.prior = np.concatenate(
            [block_raw(model, b) if b == MB else np.zeros(3) for b in blocks]
        )
        self.b_raw = self.prior.copy()

    def _parts(self, frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        m = self.model
        assert m.coef is not None and m.scale is not None
        d = m.derive_frame(frame)
        x = _logistic_matrix(d, m.tier, m.extras) / m.scale
        beta = m.cal_a * m.coef.copy()
        if MB in self.blocks:
            beta[-3:] = 0.0  # mid_boss_diff is the last advantage feature of tier 3
        offset = x @ beta
        tmin = np.asarray(d["tmin"], dtype=float)
        extra = derive(frame_getter(frame), 1, tuple(b for b in self.blocks if b != MB))
        cols = []
        for b in self.blocks:
            values = np.asarray(d[MB] if b == MB else extra[b], dtype=float)
            cols.append(_time_cols(values, tmin))
        return offset, np.column_stack(cols)

    def fit(self, frame: pd.DataFrame) -> BlockFit:
        offset, cols = self._parts(frame)
        scale = cols.std(axis=0)
        scale[scale == 0] = 1.0
        self.scale = scale
        xs = cols / scale
        prior = self.prior * scale
        sign = 2.0 * frame["label"].to_numpy(dtype=float) - 1.0
        n, lam = len(sign), self.lam

        def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
            margin = sign * (offset + xs @ beta)
            diff = beta - prior
            loss = float(np.logaddexp(0.0, -margin).sum() / n) + lam * float(diff @ diff)
            grad = -(xs.T @ (sign * _sigmoid(-margin))) / n + 2.0 * lam * diff
            return loss, grad

        result = minimize(
            objective,
            prior.copy(),
            jac=True,
            method="L-BFGS-B",
            bounds=[(0.0, None)] * xs.shape[1],
            options={"maxiter": 5000, "ftol": 1e-12, "gtol": 1e-9},
        )
        self.b_raw = np.maximum(result.x, 0.0) / scale
        return self

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        offset, cols = self._parts(frame)
        return _sigmoid(offset + cols @ self.b_raw)

    def profiles(self) -> dict[str, dict[str, float]]:
        return {b: profile(self.b_raw[3 * i : 3 * i + 3]) for i, b in enumerate(self.blocks)}


def choose_block_lambda(
    model: TierModel, train: pd.DataFrame, blocks: tuple[str, ...]
) -> tuple[float, dict[str, float]]:
    """L2 strength chosen inside DLNS train: fit on its first 70 % of series, score the rest,
    with v5 recalibrated on the fit part only (``pro_adapt.inner_prior``)."""
    fit, tune = dlns_fit_cal(train)
    prior = inner_prior(model, fit)
    y = tune["label"].to_numpy()
    scores = {
        str(lam): ev.log_loss(y, BlockFit(prior, blocks, lam).fit(fit).predict(tune))
        for lam in LAMBDAS
    }
    return min(LAMBDAS, key=lambda lam: scores[str(lam)]), scores


def bootstrap_profile(
    model: TierModel, train: pd.DataFrame, blocks: tuple[str, ...], n: int, seed: int
) -> dict[str, dict[str, list[float]]]:
    """95 % percentile interval of the unpenalised DLNS profile, resampling train matches."""
    rng = np.random.default_rng(seed)
    groups = {mid: g for mid, g in train.groupby("match_id")}
    ids = np.array(sorted(groups))
    draws: dict[str, list[dict[str, float]]] = {b: [] for b in blocks}
    for _ in range(n):
        pick = rng.choice(ids, len(ids), replace=True)
        sample = pd.concat([groups[i] for i in pick], ignore_index=True)
        prof = BlockFit(model, blocks).fit(sample).profiles()
        for b in blocks:
            draws[b].append(prof[b])
    return {
        b: {
            m: [float(np.percentile([d[m] for d in draws[b]], q)) for q in (2.5, 97.5)]
            for m in map(str, MINUTES)
        }
        for b in blocks
    }


# -- descriptive -------------------------------------------------------------------------------


def describe_claims(claims: list[tuple[int, int, int]], dlns: pd.DataFrame) -> dict[str, Any]:
    labels = dlns.groupby("match_id")["label"].first()
    buckets = (
        ("<20 min", 0, 20),
        ("20-30 min", 20, 30),
        ("30-40 min", 30, 40),
        (">=40 min", 40, 10_000),
    )
    out: dict[str, Any] = {
        "matches": int(len(labels)),
        "claims": len(claims),
        "matches_with_claim": int(len({c[0] for c in claims})),
        "claims_per_match": float(len(claims) / len(labels)),
        "claimant_won_by_kill_minute": {},
    }
    for label, lo, hi in buckets:
        sel = [c for c in claims if lo <= c[2] / 60 < hi and c[0] in labels.index]
        won = [(labels[m] == 1) == (team == 0) for m, team, _ in sel]
        out["claimant_won_by_kill_minute"][label] = {
            "claims": len(sel),
            "claimant_won": float(np.mean(won)) if won else None,
        }
    return out


# -- main --------------------------------------------------------------------------------------


def run(model_dir: Path, seed: int, n_profile_boot: int) -> dict[str, Any]:
    bundle = Bundle.load(model_dir)
    v5 = {t: bundle.tiers[t] for t in (2, 3)}
    data = load_data("eternus", "_f3")
    d, h = data.dlns_split, data.highrank_split
    assert h is not None
    table, claims = recency_table(
        set(data.dlns["match_id"].unique()),
        set(pd.concat([h.train, h.val, h.test])["match_id"].unique()),
    )
    dl = {part: attach(getattr(d, part), table) for part in ("train", "val", "test")}
    hr = {part: attach(getattr(h, part), table) for part in ("train", "val", "test")}
    res: dict[str, Any] = {
        "model": str(model_dir),
        "seed": seed,
        "label_source": ev.single_label_source(data.dlns),
        "sizes": {
            p: {"matches": int(f["match_id"].nunique()), "rows": len(f)} for p, f in dl.items()
        },
        "descriptive": describe_claims(claims, data.dlns),
        "rows_with_mid_boss_diff": {
            p: int((f["amber_mid_boss"] != f["sapphire_mid_boss"]).sum()) for p, f in dl.items()
        },
    }
    base = {part: {t: v5[t].predict_frame(dl[part]) for t in v5} for part in ("val", "test")}

    # Sanity: the v5 recipe refitted here reproduces v5 (so candidates differ only by the change).
    refit3 = calibrate(fit_logistic(hr["train"], hr["val"], TIER), dl["train"], False)
    res["v5_reproduced_max_abs_diff_val"] = float(
        np.max(np.abs(refit3.predict_frame(dl["val"]) - base["val"][TIER]))
    )
    res["v5_profile"] = profile(block_raw(v5[TIER], MB))

    # 1. Recent Mid Boss, fitted the v5 way.
    exp1: dict[str, Any] = {"candidates": {}}
    fitted: dict[str, TierModel] = {}
    for name in [*MID_BOSS_RECENCY_DERIVED, "rejuv_diff"]:
        m = calibrate(fit_logistic(hr["train"], hr["val"], TIER, (name,)), dl["train"], False)
        fitted[name] = m
        exp1["candidates"][name] = {
            "val": compare(dl["val"], m.predict_frame(dl["val"]), base["val"][TIER]),
            "profile": profile(block_raw(m, name)),
            "mid_boss_profile": profile(block_raw(m, MB)),
            "C": m.info["C"],
            # Ranked Eternus test split (never used to fit or tune), both models Platt-scaled
            # on DLNS train as shipped: does the feature help in the data it was fitted on?
            "eternus_test": compare(
                hr["test"], m.predict_frame(hr["test"]), v5[TIER].predict_frame(hr["test"])
            ),
        }
    new_names = list(MID_BOSS_RECENCY_DERIVED)
    chosen = min(new_names, key=lambda n: exp1["candidates"][n]["val"]["new"]["log_loss"])
    exp1["chosen_on_val"] = chosen
    exp1["test"] = compare(dl["test"], fitted[chosen].predict_frame(dl["test"]), base["test"][TIER])
    m2 = calibrate(fit_logistic(hr["train"], hr["val"], 2, (chosen,)), dl["train"], False)
    exp1["tier2_chosen"] = {
        part: compare(dl[part], m2.predict_frame(dl[part]), base[part][2])
        for part in ("val", "test")
    } | {"profile": profile(block_raw(m2, chosen))}
    res["exp1_recent_eternus"] = exp1

    # 2. Mid Boss time profile fitted on DLNS train, other v5 coefficients fixed.
    exp2: dict[str, Any] = {}
    free = BlockFit(v5[TIER], (MB,)).fit(dl["train"])
    lam, lam_scores = choose_block_lambda(v5[TIER], dl["train"], (MB,))
    shrunk = BlockFit(v5[TIER], (MB,), lam).fit(dl["train"])
    for label, method in (("free", free), ("shrunk", shrunk)):
        exp2[label] = {
            part: compare(dl[part], method.predict(dl[part]), base[part][TIER])
            for part in ("val", "test")
        } | {"profile": method.profiles()[MB]}
    exp2["shrunk"] |= {"lambda": lam, "lambda_scores": lam_scores}
    exp2["free"]["profile_ci95"] = bootstrap_profile(
        v5[TIER], dl["train"], (MB,), n_profile_boot, seed
    )[MB]
    lam_all, _ = choose_lambda(v5[TIER], dl["train"])
    whole = Refit(v5[TIER], lam_all).fit(dl["train"])
    exp2["whole_tier_refit"] = {
        part: compare(dl[part], whole.predict(dl[part]), base[part][TIER])
        for part in ("val", "test")
    } | {
        "lambda": lam_all,
        "profile": profile(whole.beta[-3:] / v5[TIER].scale[-3:]),  # type: ignore[index]
    }
    res["exp2_dlns_profile"] = exp2

    # 3. Recency fitted on DLNS on top of v5 (N chosen on val), then with Mid Boss refitted too.
    exp3: dict[str, Any] = {"recency_only": {}}
    fits: dict[str, BlockFit] = {}
    for name in new_names:
        fits[name] = BlockFit(v5[TIER], (name,)).fit(dl["train"])
        exp3["recency_only"][name] = {
            "val": compare(dl["val"], fits[name].predict(dl["val"]), base["val"][TIER]),
            "profile": fits[name].profiles()[name],
        }
    pick = min(new_names, key=lambda n: exp3["recency_only"][n]["val"]["new"]["log_loss"])
    exp3["chosen_on_val"] = pick
    exp3["recency_only_test"] = compare(
        dl["test"], fits[pick].predict(dl["test"]), base["test"][TIER]
    )
    both = BlockFit(v5[TIER], (MB, pick)).fit(dl["train"])
    exp3["mid_boss_and_recency"] = {
        part: compare(dl[part], both.predict(dl[part]), base[part][TIER])
        for part in ("val", "test")
    } | {"profiles": both.profiles()}
    res["exp3_both"] = exp3
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="models/v5")
    ap.add_argument("--out", default="data/eval/mid_boss_experiment.json")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--profile-boot", type=int, default=200)
    args = ap.parse_args(argv)
    np.random.seed(args.seed)
    res = run(Path(args.model), args.seed, args.profile_boot)
    out = writable_path(Path(args.out))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())

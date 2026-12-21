"""How far the win probability moves when the kill counts are wrong by a few kills
(label_source = api for the features of measurements 1, 2 and 3 and for every outcome and
comparison label; the perturbations are simulated; measurement 2b feeds the engine's own
video-read features, label_source weak, and uses the API only for the replaced kill values).

Three measurements, all with one model (default `models/current`) and no pre-game context:

1. **Perturbation on API features.** Every API stats snapshot of the DLNS dataset the model
   was built from (`data/datasets/dlns_f3.parquet`, all splits) is run through tiers 2 and 3
   twice: as is, and with one side's kill count raised or lowered by k (k = 1, 2, 3, 5, 8), or
   with both sides off by 1, 2 or 3 kills in the same or opposite directions. Two variants of
   where the error sits: `old` (the wrong kill happened more than 180 s ago: only `*_kills`
   changes) and `recent` (it happened in the last 180 s: `*_kills_180s` changes by the same
   amount). A change is simulated only where it can happen: an old removal needs that many
   kills older than 180 s, a recent one that many in the last 180 s, an old addition needs
   game time over 180 s (`applicable`); other snapshots are left out of that scenario and
   each summary reports its n (Codex late r1 #10, r2 #9). 1b, mixed age: one side off by a
   cumulative error and a recent error at once (`mixed_table`), since the model reads the
   kill difference and the recent kill difference separately (Codex late r2 #8).
   Alive counts are left alone: the engine reads them from respawn timers, not from the
   kill feed. Tier 1 uses no kill input and does not move.
2. **The engine's own kill errors.** For the ten scanned games, the engine replays each scan
   (`cv_eval.run_engine`); at every API snapshot that has an engine frame with kill counts
   (the same frame rule as `eval.model_on_video`), the API features get the engine's four kill
   values in place of the API's, and nothing else. This isolates the kill error from every
   other reading error. 2b: the same at every clocked second before the API's end, the
   other way round: the engine's own features with its four kill values replaced by the
   API's at that second (counted from `death_details`), so the kill error is measured in
   the live context and between snapshots (Codex late r1 #9). This replay reads the
   minimap, as the live pipeline does, so tier 3 has its structure inputs.
3. **Outcome metrics.** Log loss and Brier on the DLNS test split (held out from the model's
   calibration and selection), API features against randomly perturbed ones, with a paired
   match-level bootstrap. Plus one souls perturbation of a comparable relative size, for scale.

    uv run python scripts/kill_sensitivity.py                 # all three
    uv run python scripts/kill_sensitivity.py --no-engine     # skip the scan replays

Deterministic: fixed seeds; writes `data/eval/kill_sensitivity.json` (git-ignored).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.config import DATA_ROOT, MODELS_ROOT, writable_path

SIDES = ("amber", "sapphire")
KS = (1, 2, 3, 5, 8)  # 8: the per-game misses once seen on an untuned broadcast
TIERS = (2, 3)
PHASES = (("early", 0, 600), ("mid", 600, 1200), ("late", 1200, 10**9))
WINDOWS = ("old", "recent")
NEAREST_S = 2  # as eval.model_on_video: the frame may sit up to 2 s before the snapshot
KILL_KEYS = tuple(f"{s}_{k}" for s in SIDES for k in ("kills", "kills_180s"))
# The ten scanned games: scan directory per match (as tools.eval_killfeed.GAMES).
SCANS = {
    109130915: "qp0mpcj7qYs",
    109111762: "qp0mpcj7qYs",
    112691800: "kSoLtekXbKk",
    112714806: "kSoLtekXbKk_g2",
    85214988: "dzTBAt8Ec7c",
    85225088: "dzTBAt8Ec7c",
    85234319: "dzTBAt8Ec7c",
    100502891: "N1SiFHm7XiA",
    100512229: "N1SiFHm7XiA",
    100521177: "N1SiFHm7XiA",
}


# -- pure logic (tested in tests/test_kill_sensitivity.py) --------------------------------


def scenarios() -> list[tuple[str, str, int, int]]:
    """``(name, group, amber delta, sapphire delta)``. Group ``one_side_k<k>`` pools the four
    directions of a k-kill error on one side; ``both`` groups the two-sided ±1 errors."""
    out = []
    for k in KS:
        for side in SIDES:
            for sign in (1, -1):
                da, ds = (sign * k, 0) if side == "amber" else (0, sign * k)
                out.append((f"{side}{'+' if sign > 0 else '-'}{k}", f"one_side_k{k}", da, ds))
    for k in (1, 2, 3):
        out += [
            (f"both+{k}", f"both_same_{k}", k, k),
            (f"both-{k}", f"both_same_{k}", -k, -k),
            (f"amber+{k}_sapphire-{k}", f"both_opposite_{k}", k, -k),
            (f"amber-{k}_sapphire+{k}", f"both_opposite_{k}", -k, k),
        ]
    return out


def applicable_mixed(frame: pd.DataFrame, side: str, old: Any, recent: Any) -> np.ndarray:
    """Rows where ``side`` can be off by ``old`` kills older than the 180 s window and
    ``recent`` kills inside it. A removal needs that many such kills (old: kills -
    kills_180s; recent: kills_180s). An old addition needs playable time before the window,
    i.e. game time over 180 s: at the first snapshot every kill is recent (Codex late r2 #9).
    A recent addition always can."""
    from dlns_live.ml.features import WINDOW_S

    n = len(frame)
    o = np.broadcast_to(np.asarray(old, dtype=float), (n,))
    r = np.broadcast_to(np.asarray(recent, dtype=float), (n,))
    kills = frame[f"{side}_kills"].to_numpy(dtype=float)
    k180 = frame[f"{side}_kills_180s"].to_numpy(dtype=float)
    t = frame["game_time_s"].to_numpy(dtype=float)
    ok = np.where(o < 0, (kills - k180) >= -o, (o == 0) | (t > WINDOW_S))
    ok &= (r >= 0) | (k180 >= -r)
    return ok


def applicable(frame: pd.DataFrame, deltas: dict[str, Any], window: str) -> np.ndarray:
    """Rows where every change in ``deltas`` can happen, all in one ``window`` (see
    `applicable_mixed`)."""
    if window not in WINDOWS:
        raise ValueError(f"unknown window {window!r}")
    ok = np.ones(len(frame), dtype=bool)
    for side, delta in deltas.items():
        old, recent = (delta, 0) if window == "old" else (0, delta)
        ok &= applicable_mixed(frame, side, old, recent)
    return ok


def perturb_mixed(frame: pd.DataFrame, side: str, old: int, recent: int) -> pd.DataFrame:
    """Copy of ``frame`` with ``side`` off by ``old`` kills before the 180 s window and
    ``recent`` inside it: kills move by old + recent, kills_180s by recent. Meant for rows
    where `applicable_mixed` holds (no clamping needed there)."""
    out = frame.copy()
    out[f"{side}_kills"] = frame[f"{side}_kills"].to_numpy(dtype=float) + old + recent
    out[f"{side}_kills_180s"] = frame[f"{side}_kills_180s"].to_numpy(dtype=float) + recent
    return out


MIXED = (-6, -3, 0, 3, 6)  # cumulative and recent kill errors of one side, crossed


def mixed_table(bundle, frame: pd.DataFrame) -> dict[str, Any]:
    """One side off by a cumulative error ``c`` and a recent error ``r`` at once (old = c -
    r): every crossing of `MIXED` except (0, 0), both sides pooled, eligible rows only. The
    model reads the kill difference and the recent kill difference separately (Codex late r2
    #8: a cumulative error of 3 made of -3 old and +6 recent moves it far more than 3 recent)."""
    base = {t: _predict(bundle, frame, t) for t in TIERS}
    out: dict[str, Any] = {}
    for c in MIXED:
        for r in MIXED:
            if c == 0 and r == 0:
                continue
            diffs: dict[int, list[np.ndarray]] = {t: [] for t in TIERS}
            for side in SIDES:
                ok = applicable_mixed(frame, side, c - r, r)
                moved = perturb_mixed(frame, side, c - r, r)
                for tier in TIERS:
                    diffs[tier].append(np.abs(_predict(bundle, moved, tier) - base[tier])[ok])
            for tier in TIERS:
                out[f"c{c:+d}_r{r:+d}|tier{tier}"] = summarize(np.concatenate(diffs[tier]))
    return out


PER_SIDE = (-3, 0, 3)  # old and recent kill errors of each side in the two-sided grid


def two_sided_table(bundle, frame: pd.DataFrame) -> dict[str, Any]:
    """Both sides off at once: each side's old and recent errors in `PER_SIDE`, crossed
    over both sides, on rows where all four can happen together (joint eligibility). Each
    case records the kill-difference error and the 180 s kill-difference error it makes
    (amber minus sapphire); `within_target` is the worst p90 over the cases with both within
    3 (Codex late r3 #5: per-side populations alone did not bound every mixture)."""
    base = {t: _predict(bundle, frame, t) for t in TIERS}
    cases: dict[str, Any] = {}
    worst: dict[int, tuple[float, str]] = {}
    combos = [(o, r) for o in PER_SIDE for r in PER_SIDE]
    for oa, ra in combos:
        for os_, rs in combos:
            if oa == ra == os_ == rs == 0:
                continue
            ok = applicable_mixed(frame, "amber", oa, ra) & applicable_mixed(
                frame, "sapphire", os_, rs
            )
            moved = perturb_mixed(perturb_mixed(frame, "amber", oa, ra), "sapphire", os_, rs)
            c_diff, r_diff = (oa + ra) - (os_ + rs), ra - rs
            name = f"amber{oa:+d}/{ra:+d}_sapphire{os_:+d}/{rs:+d}"
            entry: dict[str, Any] = {"kill_diff_error": c_diff, "recent_diff_error": r_diff}
            for tier in TIERS:
                d = np.abs(_predict(bundle, moved, tier) - base[tier])[ok]
                entry[f"tier{tier}"] = summarize(d)
                p90 = entry[f"tier{tier}"]["p90"]
                in_target = abs(c_diff) <= 3 and abs(r_diff) <= 3 and p90 is not None
                if in_target and (tier not in worst or p90 > worst[tier][0]):
                    worst[tier] = (p90, name)
            cases[name] = entry
    return {
        "per_side_errors": list(PER_SIDE),
        "cases": cases,
        "within_target": {
            f"tier{t}": {"worst_p90": v, "case": n} for t, (v, n) in sorted(worst.items())
        },
    }


def _interval(v: dict[str, float]) -> dict[str, Any]:
    """A bootstrap result with three significant figures, and whether its interval
    excludes 0, decided before rounding (Codex late r3 #6)."""
    out: dict[str, Any] = {k: float(f"{float(x):.3g}") for k, x in v.items()}
    out["excludes_zero"] = bool(v["lo"] > 0 or v["hi"] < 0)
    return out


def perturb_kills(frame: pd.DataFrame, deltas: dict[str, Any], window: str) -> pd.DataFrame:
    """Copy of ``frame`` with ``{side: delta}`` added to each side's kill count, clamped at 0.

    ``deltas`` values may be ints or per-row arrays. ``window = "recent"`` also moves the
    180 s count by the change actually applied, clamped to [0, kills]; ``"old"`` leaves it.
    """
    if window not in WINDOWS:
        raise ValueError(f"unknown window {window!r}")
    out = frame.copy()
    for side, delta in deltas.items():
        before = frame[f"{side}_kills"].to_numpy(dtype=float)
        after = np.maximum(before + np.asarray(delta, dtype=float), 0.0)
        out[f"{side}_kills"] = after
        if window == "recent":
            recent = frame[f"{side}_kills_180s"].to_numpy(dtype=float) + (after - before)
            out[f"{side}_kills_180s"] = np.clip(recent, 0.0, after)
    return out


def phase_of(game_time_s: Iterable[float]) -> np.ndarray:
    """``early`` (< 10 min), ``mid`` (10-20 min) or ``late`` (>= 20 min) per snapshot."""
    t = np.asarray(list(game_time_s), dtype=float)
    out = np.empty(len(t), dtype=object)
    for name, lo, hi in PHASES:
        out[(t >= lo) & (t < hi)] = name
    return out


def summarize(abs_diff: Iterable[float]) -> dict[str, Any]:
    """Median, 90th percentile and max of absolute probability changes (None when empty)."""
    d = np.asarray(list(abs_diff), dtype=float)
    if d.size == 0:
        return {"n": 0, "median": None, "p90": None, "max": None}
    return {
        "n": int(d.size),
        "median": round(float(np.median(d)), 4),
        "p90": round(float(np.percentile(d, 90)), 4),
        "max": round(float(d.max()), 4),
    }


def side_errors(k11_rows: Iterable[dict]) -> list[int]:
    """Absolute per-side final kill-count errors (engine against API) from a k11 jsonl."""
    out = []
    for row in k11_rows:
        for side in SIDES:
            out.append(abs(int(row["kills"][side]) - int(row["api_kills"][side])))
    return out


# -- measurements ---------------------------------------------------------------------------


def _predict(bundle, frame: pd.DataFrame, tier: int) -> np.ndarray:
    return np.asarray(bundle.tiers[tier].predict_frame(frame), dtype=float)


def perturbation_table(bundle, frame: pd.DataFrame) -> dict[str, Any]:
    phase = phase_of(frame["game_time_s"])
    base = {t: _predict(bundle, frame, t) for t in TIERS}
    per_group: dict[tuple[str, str, int], list[np.ndarray]] = {}
    per_phase: dict[tuple[str, str, int, str], list[np.ndarray]] = {}
    per_scenario: dict[str, Any] = {}
    eligible: dict[str, int] = {}
    for name, group, da, ds in scenarios():
        for window in WINDOWS:
            deltas = {"amber": da, "sapphire": ds}
            ok = applicable(frame, deltas, window)
            eligible[f"{name}|{window}"] = int(ok.sum())
            moved = perturb_kills(frame, deltas, window)
            for tier in TIERS:
                d = np.abs(_predict(bundle, moved, tier) - base[tier])[ok]
                per_scenario[f"{name}|{window}|tier{tier}"] = summarize(d)
                per_group.setdefault((group, window, tier), []).append(d)
                for ph, _, _ in PHASES:
                    per_phase.setdefault((group, window, tier, ph), []).append(d[phase[ok] == ph])
    return {
        "groups": {
            f"{g}|{w}|tier{t}": summarize(np.concatenate(v)) for (g, w, t), v in per_group.items()
        },
        "by_phase": {
            f"{g}|{w}|tier{t}|{ph}": summarize(np.concatenate(v))
            for (g, w, t, ph), v in per_phase.items()
        },
        "scenarios": per_scenario,
        "eligible_snapshots": eligible,
        "snapshots_by_phase": {ph: int((phase == ph).sum()) for ph, _, _ in PHASES},
        "median_team_kills_by_phase": {
            ph: float(
                np.median(
                    np.concatenate([frame.loc[phase == ph, f"{s}_kills"].to_numpy() for s in SIDES])
                )
            )
            for ph, _, _ in PHASES
        },
    }


def souls_context(bundle, frame: pd.DataFrame) -> dict[str, Any]:
    """One side's souls off by 5 % or by 1000 (souls_180s unchanged), tiers 1-3, pooled."""
    out = {}
    for label, fn in (
        ("one_side_5pct", lambda v, sign: v * (1 + 0.05 * sign)),
        ("one_side_1000", lambda v, sign: np.maximum(v + 1000 * sign, 1.0)),
    ):
        for tier in (1, *TIERS):
            base = _predict(bundle, frame, tier)
            diffs = []
            for side in SIDES:
                for sign in (1, -1):
                    moved = frame.copy()
                    moved[f"{side}_souls"] = fn(frame[f"{side}_souls"].to_numpy(float), sign)
                    diffs.append(np.abs(_predict(bundle, moved, tier) - base))
            out[f"{label}|tier{tier}"] = summarize(np.concatenate(diffs))
    return out


def outcome_metrics(bundle, test: pd.DataFrame, errors: list[int], seed: int) -> dict[str, Any]:
    """Log loss / Brier on the DLNS test split: API kills against perturbed kills."""
    from dlns_live.ml.evaluate import paired_bootstrap

    rng = np.random.default_rng(seed)
    y = test["label"].to_numpy(dtype=float)
    ids = test["match_id"].to_numpy()
    n = len(test)
    cases: dict[str, dict[str, Any]] = {}
    for k in KS:
        # Each side independently k too many or k too few, equal chance.
        cases[f"random_sign_k{k}"] = {s: k * rng.choice([-1, 1], n) for s in SIDES}
    # Engine-like: each side undercounted by a per-side error drawn from the measured final
    # errors (k11), applied at every snapshot of the match (the full end-of-game error from
    # the first minute on: a pessimistic placement).
    matches = np.unique(ids)
    engine_like = {}
    for s in SIDES:
        draw = dict(zip(matches, rng.choice(errors, len(matches)), strict=True))
        engine_like[s] = -np.array([draw[m] for m in ids])
    cases["engine_like_undercount"] = engine_like
    out: dict[str, Any] = {"rows": n, "matches": int(len(matches)), "label_source": "api"}
    for tier in TIERS:
        base = _predict(bundle, test, tier)
        for name, deltas in cases.items():
            # Only snapshots where the removals can happen (old kills exist), paired.
            ok = applicable(test, deltas, "old")
            moved = perturb_kills(test, deltas, "old")
            p = _predict(bundle, moved, tier)
            boot = paired_bootstrap(
                ids[ok], y[ok], p[ok], base[ok], n_boot=1000, seed=seed, names=("log_loss", "brier")
            )
            out[f"{name}|tier{tier}"] = {m: _interval(v) for m, v in boot.items()} | {
                "rows": int(ok.sum()),
                "matches": int(len(np.unique(ids[ok]))),
            }
    return out


def replay_scans(games: dict[int, str], minimap: bool = False) -> dict[str, list]:
    from dlns_live.eval.cv_eval import run_engine

    return {
        s: run_engine(DATA_ROOT / "scans" / s, minimap=minimap)[1]
        for s in sorted(set(games.values()))
    }


def api_kills_at(norm, t: float) -> dict[str, float]:
    """The four kill inputs at game second ``t`` from the API's ``death_details``: a side's
    kills are the other side's deaths (as ``ml.features.state_at``)."""
    from dlns_live.ml.features import WINDOW_S

    out = {}
    for team, side in enumerate(SIDES):
        enemy = norm.deaths[1 - team]
        out[f"{side}_kills"] = float(sum(1 for dt, _, _ in enemy if dt <= t))
        out[f"{side}_kills_180s"] = float(sum(1 for dt, _, _ in enemy if t - WINDOW_S < dt <= t))
    return out


def per_second_kills(bundle, games: dict[int, str], ticks_by_scan: dict[str, list]):
    """|Δp| at every clocked second before the API's end: the engine's own features against
    the same features with its four kill values replaced by the API's at that second. A
    tier is scored on the seconds where every input it needs was read."""
    from dlns_live.ml.features import normalize_match, tier_feature_keys
    from dlns_live.tools.labels import load_match

    rows: dict[int, list[tuple[int, str, float, dict, dict]]] = {t: [] for t in TIERS}
    for match_id, scan in games.items():
        norm = normalize_match(load_match(match_id))
        live = {
            int(t.clock.game_time_s): t
            for t in ticks_by_scan[scan]
            if t.match is not None
            and t.match.match_id == match_id
            and t.clock.game_time_s is not None
            and t.clock.game_time_s < norm.duration_s
            and t.phase == "in_game"
            and t.features is not None
        }
        for t, tick in sorted(live.items()):
            api = api_kills_at(norm, t)
            for tier in TIERS:
                keys = tier_feature_keys(tier)
                f = tick.features
                if any(f.get(k) is None for k in keys):
                    continue
                eng = {k: float(f[k]) for k in keys}
                rows[tier].append((match_id, scan, t, eng, eng | api))
    out: dict[str, Any] = {"label_source": "api"}
    for tier in TIERS:
        if not rows[tier]:
            out[f"tier{tier}"] = summarize([])
            continue
        e = pd.DataFrame([r[3] for r in rows[tier]])
        a = pd.DataFrame([r[4] for r in rows[tier]])
        p_eng, p_api = _predict(bundle, e, tier), _predict(bundle, a, tier)
        d = np.abs(p_eng - p_api)
        wrong = np.array(
            [any(r[3][k] != r[4][k] for k in KILL_KEYS) for r in rows[tier]], dtype=bool
        )
        worst = int(np.argmax(d))
        out[f"tier{tier}"] = summarize(d)
        out[f"tier{tier}|share_over_0.01"] = round(float(np.mean(d > 0.01)), 4)
        out[f"tier{tier}|share_over_0.02"] = round(float(np.mean(d > 0.02)), 4)
        out[f"tier{tier}|seconds_with_a_kill_error"] = int(wrong.sum())
        out[f"tier{tier}|worst"] = {
            "match_id": rows[tier][worst][0],
            "game_time_s": rows[tier][worst][2],
            "p_engine": round(float(p_eng[worst]), 5),
            "p_api_kills": round(float(p_api[worst]), 5),
            "engine_kills": {k: rows[tier][worst][3][k] for k in KILL_KEYS},
            "api_kills": {k: rows[tier][worst][4][k] for k in KILL_KEYS},
        }
        out[f"tier{tier}|per_match"] = {
            str(m): summarize(d[[r[0] == m for r in rows[tier]]]) for m in games
        }
    return out


def engine_kills(model, games: dict[int, str], ticks_by_scan: dict[str, list]) -> dict[str, Any]:
    """API features with only the engine's kill values swapped in, per snapshot."""
    from dlns_live.ml.features import ALL_FEATURE_KEYS, snapshot_rows
    from dlns_live.tools.labels import load_match

    bundle = model.bundle
    per_match = {}
    rows_out = []
    for match_id, scan in games.items():
        live = {
            t.clock.game_time_s: t
            for t in ticks_by_scan[scan]
            if t.match is not None
            and t.match.match_id == match_id
            and t.clock.game_time_s is not None
            and t.phase == "in_game"
            and t.features is not None
        }
        snaps = snapshot_rows(load_match(match_id))
        used, missing = [], 0
        for row in snaps:
            ts = int(row["game_time_s"])
            tick = next((live[ts - d] for d in range(NEAREST_S + 1) if ts - d in live), None)
            vals = {k: (tick.features.get(k) if tick else None) for k in KILL_KEYS}
            if any(v is None for v in vals.values()):
                missing += 1
                continue
            api = {k: row[k] for k in ALL_FEATURE_KEYS}
            swapped = api | {k: float(v) for k, v in vals.items()}
            used.append((ts, row["label"], api, swapped))
        diffs = {t: [] for t in TIERS}
        for ts, label, api, swapped in used:
            entry: dict[str, Any] = {
                "match_id": match_id,
                "game_time_s": ts,
                "label": label,
                "kill_error": {s: swapped[f"{s}_kills"] - api[f"{s}_kills"] for s in SIDES},
                "kill180_error": {
                    s: swapped[f"{s}_kills_180s"] - api[f"{s}_kills_180s"] for s in SIDES
                },
            }
            frame = pd.DataFrame([api, swapped])
            for tier in TIERS:
                p = _predict(bundle, frame, tier)
                entry[f"p_api_tier{tier}"] = round(float(p[0]), 4)
                entry[f"p_engine_kills_tier{tier}"] = round(float(p[1]), 4)
                diffs[tier].append(abs(p[1] - p[0]))
            rows_out.append(entry)
        per_match[str(match_id)] = {
            "snapshots": len(snaps),
            "with_engine_kills": len(used),
            "without_engine_kills": missing,
            "max_abs_kill_error": max(
                (
                    abs(e)
                    for r in rows_out
                    if r["match_id"] == match_id
                    for e in r["kill_error"].values()
                ),
                default=None,
            ),
            **{f"abs_diff_p_tier{t}": summarize(diffs[t]) for t in TIERS},
        }
    errs = [abs(e) for r in rows_out for e in r["kill_error"].values()]
    return {
        "label_source": "api",
        "per_match": per_match,
        "pooled": {
            f"tier{t}": summarize(
                [abs(r[f"p_engine_kills_tier{t}"] - r[f"p_api_tier{t}"]) for r in rows_out]
            )
            for t in TIERS
        },
        "abs_kill_error_counts": {str(e): errs.count(e) for e in sorted(set(errs))},
        "rows": rows_out,
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", default=str(MODELS_ROOT / "current"))
    ap.add_argument("--dataset", default="dlns_f3", help="DLNS dataset name under data/datasets")
    ap.add_argument("--k11", default=str(DATA_ROOT / "eval" / "k11_r3.jsonl"))
    ap.add_argument("--out", default=str(DATA_ROOT / "eval" / "kill_sensitivity.json"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-engine", action="store_true", help="skip the scan replays")
    args = ap.parse_args(argv)

    from dlns_live.ml.inference import load_model
    from dlns_live.ml.train import load_data

    model = load_model(args.model)
    data = load_data(stratum=None, suffix=args.dataset.removeprefix("dlns"))
    frame = data.dlns.reset_index(drop=True)
    test = data.dlns_split.test.reset_index(drop=True)
    with open(args.k11) as fh:
        k11 = [row for line in fh if line.strip() for row in json.loads(line)]
    errors = side_errors(k11)

    result: dict[str, Any] = {
        "label_source": "api",
        "model_version": model.model_version,
        "dataset": args.dataset,
        "snapshots": len(frame),
        "matches": int(frame["match_id"].nunique()),
        "seed": args.seed,
        "k11_side_errors": errors,
        "perturbation": perturbation_table(model.bundle, frame),
        "mixed_age": mixed_table(model.bundle, frame),
        "two_sided": two_sided_table(model.bundle, frame),
        "souls_context": souls_context(model.bundle, frame),
        "outcome_test_split": outcome_metrics(model.bundle, test, errors, args.seed),
    }
    if not args.no_engine:
        ticks_by_scan = replay_scans(SCANS)
        result["engine_kills"] = engine_kills(model, SCANS, ticks_by_scan)
        # Per second in the live context: the replay with the minimap, as live, so tier 3 has
        # its structure inputs.
        result["per_second_kills"] = per_second_kills(
            model.bundle, SCANS, replay_scans(SCANS, minimap=True)
        )
    path = writable_path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1))
    brief = {k: v for k, v in result["perturbation"]["groups"].items() if "|old|" in k}
    print(json.dumps(brief, indent=1))
    if "engine_kills" in result:
        print(json.dumps(result["engine_kills"]["pooled"], indent=1))
        ps = result["per_second_kills"]
        print(json.dumps({k: v for k, v in ps.items() if "per_match" not in k}, indent=1))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

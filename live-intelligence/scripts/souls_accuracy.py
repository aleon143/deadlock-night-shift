"""How accurately the engine reads team souls, and how far its souls error moves the win
probability (label_source = api: truth is each player's `net_worth` in the payload's stats
snapshots, summed per team; DLNS match data originates from the dlns-stats community project).

For the ten scanned games the engine replays each scan (`cv_eval.run_engine`). At every API
snapshot (every 180 s to 15 min, then every 300 s; the last one, at the end of the game, is
left out) the engine's `*_souls` and `*_souls_180s` are compared with the API's:

- **as live**: the engine frame at the snapshot second or up to 2 s before it (the rule of
  `eval.model_on_video`), which is what the model would get live;
- **aligned**: the frame `ALIGN_S` later. The HUD's soul totals run about 3 s behind the game
  clock (a lump of souls from a kill or objective is in the API at the snapshot second and on
  screen 1 to 3 s later), so this isolates the reading error from that delay.

Per snapshot, the API features also get the engine's four souls values (as live) in place of
the API's, and nothing else, through model tiers 2 and 3: the change in probability is the
cost of the souls reading alone.

    uv run python scripts/souls_accuracy.py [--out data/eval/souls_accuracy.json]

Deterministic; writes a git-ignored JSON.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.config import DATA_ROOT, MODELS_ROOT, writable_path

SIDES = ("amber", "sapphire")
TIERS = (2, 3)
NEAREST_S = 2
ALIGN_S = 3
PHASES = (("0-10", 0, 600), ("10-20", 600, 1200), ("20+", 1200, 10**9))
SOULS_KEYS = tuple(f"{s}_{k}" for s in SIDES for k in ("souls", "souls_180s"))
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


# -- pure logic (tested in tests/test_souls_accuracy.py) ------------------------------------


def summarize(errors: Iterable[float], digits: int = 1) -> dict[str, Any]:
    """Median / 90th percentile / max of the absolute errors, and the mean signed error."""
    x = [float(e) for e in errors]
    if not x:
        return {"n": 0, "median_abs": None, "p90_abs": None, "max_abs": None, "bias": None}
    a = np.abs(np.asarray(x))
    return {
        "n": len(x),
        "median_abs": round(float(np.median(a)), digits),
        "p90_abs": round(float(np.quantile(a, 0.9)), digits),
        "max_abs": round(float(a.max()), digits),
        "bias": round(statistics.fmean(x), digits),
    }


def frame_at(live: dict[int, Any], t: int, back: int = NEAREST_S) -> Any:
    """The engine tick at game second `t`, or the latest up to `back` seconds before it."""
    return next((live[t - d] for d in range(back + 1) if t - d in live), None)


def phase_of(t: float) -> str:
    return next(name for name, lo, hi in PHASES if lo <= t < hi)


def _value(tick: Any, key: str) -> float | None:
    if tick is None or tick.features is None:
        return None
    v = tick.features.get(key)
    return None if v is None else float(v)


def snapshot_errors(match_id: int, ticks: list) -> list[dict[str, Any]]:
    """Engine souls against the API at each snapshot of one game, as live and aligned."""
    from dlns_live.ml.features import ALL_FEATURE_KEYS, snapshot_rows
    from dlns_live.tools.labels import load_match

    live = {
        int(t.clock.game_time_s): t
        for t in ticks
        if t.match is not None
        and t.match.match_id == match_id
        and t.clock.game_time_s is not None
        and t.phase == "in_game"
        and t.features is not None
    }
    payload = load_match(match_id)
    duration = int(payload.get("match_info", payload)["duration_s"])
    out = []
    for row in snapshot_rows(payload):
        ts = int(row["game_time_s"])
        if ts >= duration - 5:
            continue  # the end-of-game snapshot: the HUD is gone or frozen there
        now, later = frame_at(live, ts), frame_at(live, ts + ALIGN_S)
        entry: dict[str, Any] = {
            "match_id": match_id,
            "game_time_s": ts,
            "phase": phase_of(ts),
            "api": {k: float(row[k]) for k in SOULS_KEYS},
            "engine": {k: _value(now, k) for k in SOULS_KEYS},
            "engine_aligned": {k: _value(later, k) for k in SOULS_KEYS},
            "features": {k: row[k] for k in ALL_FEATURE_KEYS},
            "label": row["label"],
        }
        out.append(entry)
    return out


def errors(rows: list[dict], which: str, key: str) -> dict[str, list[float]]:
    """Per-team and difference errors of `key` ("souls" or "souls_180s")."""
    team, diff = [], []
    for r in rows:
        e = {s: r[which][f"{s}_{key}"] for s in SIDES}
        a = {s: r["api"][f"{s}_{key}"] for s in SIDES}
        for s in SIDES:
            if e[s] is not None:
                team.append(e[s] - a[s])
        if None not in e.values():
            diff.append((e["amber"] - e["sapphire"]) - (a["amber"] - a["sapphire"]))
    return {"team": team, "diff": diff}


def probability_cost(bundle, rows: list[dict]) -> dict[str, Any]:
    """API features with the engine's souls values (as live) swapped in, tiers 2 and 3."""
    used = [r for r in rows if None not in r["engine"].values()]
    out: dict[str, Any] = {"snapshots": len(used)}
    if not used:
        return out
    api = pd.DataFrame([r["features"] for r in used])
    swapped = pd.DataFrame([r["features"] | r["engine"] for r in used])
    for tier in TIERS:
        p0 = np.asarray(bundle.tiers[tier].predict_frame(api), dtype=float)
        p1 = np.asarray(bundle.tiers[tier].predict_frame(swapped), dtype=float)
        d = np.abs(p1 - p0)
        out[f"tier{tier}"] = summarize(d.tolist(), 4)
        out[f"tier{tier}_by_phase"] = {
            name: summarize([x for x, r in zip(d, used, strict=True) if r["phase"] == name], 4)
            for name, _, _ in PHASES
        }
        out[f"tier{tier}_over_5pt"] = int((d > 0.05).sum())
    return out


def report(rows: list[dict]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for which in ("engine", "engine_aligned"):
        block: dict[str, Any] = {}
        for key in ("souls", "souls_180s"):
            e = errors(rows, which, key)
            block[key] = {
                "team": summarize(e["team"]),
                "diff": summarize(e["diff"]),
                "diff_by_phase": {
                    name: summarize(
                        errors([r for r in rows if r["phase"] == name], which, key)["diff"]
                    )
                    for name, _, _ in PHASES
                },
            }
        out[which] = block
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", default=str(MODELS_ROOT / "current"))
    ap.add_argument("--out", default=str(DATA_ROOT / "eval" / "souls_accuracy.json"))
    ap.add_argument(
        "--games",
        nargs="*",
        metavar="SCAN:MATCH",
        help="score these games instead of the ten scanned ones (e.g. an unseen broadcast)",
    )
    args = ap.parse_args(argv)
    if args.games:
        SCANS.clear()
        SCANS.update({int(g.split(":")[1]): g.split(":")[0] for g in args.games})

    from dlns_live.eval.cv_eval import run_engine
    from dlns_live.ml.inference import load_model

    model = load_model(args.model)
    ticks_by_scan = {s: run_engine(DATA_ROOT / "scans" / s)[1] for s in sorted(set(SCANS.values()))}
    rows = [r for m, s in SCANS.items() for r in snapshot_errors(m, ticks_by_scan[s])]
    result = {
        "label_source": "api",
        "model_version": model.model_version,
        "align_s": ALIGN_S,
        "snapshots": len(rows),
        "accuracy": report(rows),
        "probability_cost": probability_cost(model.bundle, rows),
        "rows": [{k: v for k, v in r.items() if k != "features"} for r in rows],
    }
    path = writable_path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1))
    print(json.dumps(result["accuracy"], indent=1))
    print(json.dumps(result["probability_cost"], indent=1))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

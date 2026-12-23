"""How accurate the engine's alive count is, and how much its errors move the win probability
(label_source = api for truth; engine values are read from video by replaying the scans).

Two measurements, one model (default `models/current`), no pre-game context:

1. **Engine alive count against the API, per game second.** The ten scanned games are
   replayed (`cv_eval.run_engine`). At every in-game tick of a match with a clock (no replay,
   pause or unclocked tick; the last tick per game second wins, as `eval.model_on_video`), the
   engine's alive count per side (`Engine._alive`, via the tick features) is compared with the
   API's at the same game second: 6 minus the players inside a `death_details` interval
   ``[death, death + death_duration)``, as `ml.features.state_at` computes it at snapshots.
   Reported: exact share, error distribution, unknown (None) share, the lag of each
   alive drop / rise against the API's (unit events paired greedily per side), and the
   accuracy inside multi-death fights (>= 3 deaths of one side within 15 s).
2. **What the errors cost.** (a) At every API stats snapshot with an engine frame (the frame
   rule of `eval.model_on_video`), the API features get the engine's two alive values and
   nothing else, through tiers 2 and 3. (b) Every snapshot of the DLNS dataset (`dlns_f3`,
   all splits): one side's alive count off by k (k = 1, 2, 3), clamped to 0..6, by game
   phase; a missed fight (a side with <= 2 alive read as 6); and log loss / Brier on the test
   split with per-snapshot errors drawn from the engine's measured error distribution.

    uv run python scripts/alive_accuracy.py               # both
    uv run python scripts/alive_accuracy.py --no-engine   # skip the scan replays

Deterministic: fixed seed; writes `data/eval/alive_accuracy.json` (git-ignored).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.config import DATA_ROOT, MODELS_ROOT, writable_path

SIDES = ("amber", "sapphire")
TIERS = (2, 3)
KS = (1, 2, 3)
PHASES = (
    ("0-10", 0, 600),
    ("10-20", 600, 1200),
    ("20-30", 1200, 1800),
    ("30+", 1800, 10**9),
)
NEAREST_S = 2  # as eval.model_on_video: the frame may sit up to 2 s before the snapshot
MAX_GAP_S = 3  # engine readings further apart than this do not make an event between them
LAG_WINDOW = (-10, 20)  # engine event time minus API event time, seconds
FIGHT_DEATHS = 3
FIGHT_WINDOW_S = 15
FIGHT_TAIL_S = 5  # seconds after the last death of a fight still scored as the fight
BROADCASTS = {
    "qp0mpcj7qYs": "finals",
    "kSoLtekXbKk": "finals",
    "kSoLtekXbKk_g2": "finals",
    "dzTBAt8Ec7c": "week40",
    "N1SiFHm7XiA": "week52",
}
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

Death = tuple[int, int, int]  # (death game time, death duration, victim slot)


# -- pure logic (tested in tests/test_alive_accuracy.py) ------------------------------------


def api_alive_at(deaths: Iterable[Death], t: int) -> int:
    """6 minus the distinct players of one team dead at game second ``t``
    (``death <= t < death + duration``), exactly as ``ml.features.state_at``."""
    return 6 - len({slot for dt, dur, slot in deaths if dt <= t < dt + dur})


def titan_uncertain(deaths: Iterable[Death], titan_lost_s: Iterable[int]) -> set[int]:
    """Game seconds at which the API's alive count for one team is unreliable: from the fall of
    the team's titan to the API respawn of each player dead at that moment. On the broadcast
    the respawn countdowns of a side's dead players are cut when its titan falls (seen frame
    by frame in 109111762 at 1735 s, 85225088 at 1950 s and 85234319 at 1929 s), but
    `death_duration_s` keeps the timer as it was at death (docs/reports/alive-accuracy.md)."""
    out: set[int] = set()
    for lost in titan_lost_s:
        for dt, dur, _slot in deaths:
            if dt <= lost < dt + dur:
                out.update(range(lost, dt + dur))
    return out


def error_bin(err: int) -> str:
    """Engine minus API, with -3 and +3 standing for 'that far or further'."""
    return str(max(-3, min(3, err)))


def error_distribution(errors: Iterable[int]) -> dict[str, int]:
    counts = Counter(error_bin(e) for e in errors)
    return {str(k): counts.get(str(k), 0) for k in range(-3, 4)}


def unit_events(
    series: Mapping[int, int | None], max_gap: int = MAX_GAP_S
) -> list[tuple[int, int]]:
    """``(game second, +1 rise / -1 drop)`` unit events from a per-second alive series.

    Only consecutive known readings at most ``max_gap`` seconds apart make events, stamped at
    the later reading; a change of n makes n events."""
    out: list[tuple[int, int]] = []
    prev_t, prev_v = None, None
    for t in sorted(series):
        v = series[t]
        if v is None:
            prev_t, prev_v = None, None
            continue
        if prev_t is not None and prev_v is not None and t - prev_t <= max_gap and v != prev_v:
            sign = 1 if v > prev_v else -1
            out += [(t, sign)] * abs(v - prev_v)
        prev_t, prev_v = t, v
    return out


def pair_events(
    api: Sequence[tuple[int, int]],
    engine: Sequence[tuple[int, int]],
    window: tuple[int, int] = LAG_WINDOW,
) -> tuple[list[int], list[int], list[int]]:
    """Pair each API event with the nearest unused engine event of the same sign whose lag
    (engine minus API) lies in ``window``, in API time order. Returns (lags, indexes of
    unpaired API events, indexes of unpaired engine events)."""
    used: set[int] = set()
    lags: list[int] = []
    missed: list[int] = []
    for i, (t, sign) in sorted(enumerate(api), key=lambda x: x[1][0]):
        best = None
        for j, (u, s) in enumerate(engine):
            d = u - t
            if j in used or s != sign or not window[0] <= d <= window[1]:
                continue
            if best is None or abs(d) < abs(best[1]) or (abs(d) == abs(best[1]) and d > best[1]):
                best = (j, d)
        if best is None:
            missed.append(i)
        else:
            used.add(best[0])
            lags.append(best[1])
    return lags, missed, [j for j in range(len(engine)) if j not in used]


def fights(
    deaths: Iterable[Death], min_deaths: int = FIGHT_DEATHS, window: int = FIGHT_WINDOW_S
) -> list[tuple[int, int, int]]:
    """Merged ``(first death, last death, deaths)`` intervals where one team has at least
    ``min_deaths`` deaths within ``window`` seconds. A fight is a chain of deaths of that
    team each at most ``window`` seconds after the previous one; it counts when some
    ``window``-second span of it holds ``min_deaths`` deaths."""
    times = sorted(dt for dt, _, _ in deaths)
    chains: list[list[int]] = []
    for t in times:
        if chains and t - chains[-1][-1] <= window:
            chains[-1].append(t)
        else:
            chains.append([t])
    out = []
    for c in chains:
        if any(sum(1 for u in c if t <= u <= t + window) >= min_deaths for t in c):
            out.append((c[0], c[-1], len(c)))
    return out


def gross_runs(
    engine: Mapping[int, int | None], api: Mapping[int, int], min_abs: int = 2
) -> list[dict[str, Any]]:
    """Runs of seconds (gaps of unknown or missing seconds up to ``MAX_GAP_S`` joined) where
    the engine is off by at least ``min_abs``: start, end, seconds, largest error."""
    out: list[dict[str, Any]] = []
    for t in sorted(engine):
        e = engine[t]
        if e is None or abs(e - api[t]) < min_abs:
            continue
        err = e - api[t]
        if out and t - out[-1]["end_s"] <= MAX_GAP_S:
            run = out[-1]
            run["end_s"] = t
            run["seconds"] += 1
            if abs(err) > abs(run["max_error"]):
                run["max_error"] = err
        else:
            out.append({"start_s": t, "end_s": t, "seconds": 1, "max_error": err})
    return out


def phase_of(t: float) -> str:
    for name, lo, hi in PHASES:
        if lo <= t < hi:
            return name
    raise ValueError(t)


def perturb_alive(frame: pd.DataFrame, deltas: Mapping[str, Any]) -> pd.DataFrame:
    """Copy of ``frame`` with ``{side: delta}`` added to each side's alive count, clamped to
    0..6. ``deltas`` values may be ints or per-row arrays."""
    out = frame.copy()
    for side, delta in deltas.items():
        before = frame[f"{side}_alive"].to_numpy(dtype=float)
        out[f"{side}_alive"] = np.clip(before + np.asarray(delta, dtype=float), 0.0, 6.0)
    return out


def summarize(abs_diff: Iterable[float]) -> dict[str, Any]:
    d = np.asarray(list(abs_diff), dtype=float)
    if d.size == 0:
        return {"n": 0, "median": None, "p90": None, "max": None}
    return {
        "n": int(d.size),
        "median": round(float(np.median(d)), 4),
        "p90": round(float(np.percentile(d, 90)), 4),
        "max": round(float(d.max()), 4),
    }


def lag_summary(lags: Sequence[int], missed: int, extra: int) -> dict[str, Any]:
    a = np.asarray(lags, dtype=float)
    return {
        "paired": len(lags),
        "api_unpaired": missed,
        "engine_unpaired": extra,
        "median_s": float(np.median(a)) if a.size else None,
        "p10_s": float(np.percentile(a, 10)) if a.size else None,
        "p90_s": float(np.percentile(a, 90)) if a.size else None,
        "within_2s": int(np.sum(np.abs(a) <= 2)),
        "within_5s": int(np.sum(np.abs(a) <= 5)),
        "counts": {str(k): v for k, v in sorted(Counter(int(x) for x in lags).items())},
    }


def accuracy(pairs: Sequence[tuple[int | None, int]]) -> dict[str, Any]:
    """``pairs`` of (engine, api) per side-second; engine None means unknown."""
    known = [(e, a) for e, a in pairs if e is not None]
    errs = [e - a for e, a in known]
    return {
        "side_seconds": len(pairs),
        "unknown": len(pairs) - len(known),
        "unknown_share": round((len(pairs) - len(known)) / len(pairs), 4) if pairs else None,
        "known": len(known),
        "exact": sum(1 for x in errs if x == 0),
        "exact_share": round(sum(1 for x in errs if x == 0) / len(known), 4) if known else None,
        "within_1_share": round(sum(1 for x in errs if abs(x) <= 1) / len(known), 4)
        if known
        else None,
        "error": error_distribution(errs),
    }


# -- measurement 1: engine against API -----------------------------------------------------


def _engine_series(ticks, match_id: int, until_s: int | None = None) -> dict[int, Any]:
    """Game second -> last in-game clocked tick of this match at that second. With
    `until_s` (the API's `duration_s`), only seconds before it: after the match ended the
    API has no alive count to compare with (Codex late r1 #8), though the HUD may still
    show a clock."""
    out: dict[int, Any] = {}
    for t in ticks:
        if (
            t.match is not None
            and t.match.match_id == match_id
            and t.phase == "in_game"
            and t.clock.game_time_s is not None
            and t.features is not None
            and (until_s is None or t.clock.game_time_s < until_s)
        ):
            out[int(t.clock.game_time_s)] = t
    return out


def engine_vs_api(match_id: int, ticks, titan_cut: bool = False) -> dict[str, Any]:
    from dlns_live.ml.features import normalize_match
    from dlns_live.tools.labels import load_match

    norm = normalize_match(load_match(match_id))
    titan_lost = {
        team: [t for owner, kind, t in norm.objectives if owner == team and kind == "titan"]
        for team in (0, 1)
    }
    live = _engine_series(ticks, match_id, until_s=norm.duration_s)
    secs = sorted(live)
    # Clocked seconds the engine showed at or after the API's end: no API truth there, so
    # they are counted apart and not scored.
    postgame = len(_engine_series(ticks, match_id)) - len(secs)
    duplicates = sum(
        1
        for t in ticks
        if t.match is not None
        and t.match.match_id == match_id
        and t.phase == "in_game"
        and t.clock.game_time_s is not None
        and t.features is not None
        and t.clock.game_time_s < norm.duration_s
    ) - len(secs)
    per_side: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    all_pairs: list[tuple[int | None, int]] = []
    by_phase: dict[str, list[tuple[int | None, int]]] = {p: [] for p, _, _ in PHASES}
    alive_without_kills = 0
    for t in secs:
        f = live[t].features
        if any(f.get(f"{s}_alive") is not None for s in SIDES) and any(
            f.get(f"{s}_kills") is None for s in SIDES
        ):
            alive_without_kills += 1
    all_secs = secs
    excluded: dict[str, int] = {}
    # Every API value compared, the tolerance and fight windows included, is taken only at a
    # game second before the API's end (Codex late r2 #6): past it the API's respawn
    # arithmetic is not truth.
    end = norm.duration_s

    def in_match(t: int) -> bool:
        return 0 <= t < end

    for team, side in enumerate(SIDES):
        deaths = norm.deaths[team]
        unreliable = titan_uncertain(deaths, titan_lost[team]) if titan_cut else set()
        secs = [t for t in all_secs if t not in unreliable]
        excluded[side] = len(all_secs) - len(secs)
        if not secs:
            per_side[side] = _unscorable_side(excluded[side])
            continue
        eng = {
            t: (int(v) if (v := live[t].features.get(f"{side}_alive")) is not None else None)
            for t in secs
        }
        api = {t: api_alive_at(deaths, t) for t in secs}
        pairs = [(eng[t], api[t]) for t in secs]
        all_pairs += pairs
        for t in secs:
            by_phase[phase_of(t)].append((eng[t], api[t]))
        # within one second: the engine value matches the API at t-1, t or t+1
        tol = [
            eng[t] is not None
            and eng[t] in {api_alive_at(deaths, t + d) for d in (-1, 0, 1) if in_match(t + d)}
            for t in secs
        ]
        # lagging by up to 3 s: the engine value matches the API at t-3 .. t
        lagged = [
            eng[t] is not None
            and eng[t] in {api_alive_at(deaths, t - d) for d in range(4) if in_match(t - d)}
            for t in secs
        ]
        gross = gross_runs({t: eng[t] for t in secs}, api)
        # Unit events: the API series is complete over the seen span, the engine's has gaps.
        lo, hi = secs[0], secs[-1]
        api_full = {t: api_alive_at(deaths, t) for t in range(max(lo - 1, 0), min(hi + 1, end))}
        api_ev = [(t, s) for t, s in unit_events(api_full, max_gap=1) if lo <= t <= hi]
        eng_ev = unit_events(eng)
        # An API event is observable only if the engine read the count shortly before and
        # after it; unobservable ones are left out of the lag pairing.
        known = {t for t in secs if eng[t] is not None}

        def observable(t: int, known: set[int] = known) -> bool:
            return any(t - k in known for k in (1, 2, 3)) and any(
                t + k in known for k in range(0, 21)
            )

        api_obs = [e for e in api_ev if observable(e[0])]
        drops = pair_events([e for e in api_obs if e[1] < 0], [e for e in eng_ev if e[1] < 0])
        rises = pair_events([e for e in api_obs if e[1] > 0], [e for e in eng_ev if e[1] > 0])
        # Fights: >= 3 deaths of this side within 15 s.
        fight_rows = []
        for a, b, n in fights(deaths):
            window = range(a, min(b + FIGHT_TAIL_S + 1, end))
            if not window:
                continue
            span = [t for t in window if t in eng]
            fp = [(eng[t], api[t]) for t in span]
            api_min = min(api_alive_at(deaths, t) for t in window)
            eng_known = [eng[t] for t in span if eng[t] is not None]
            t_api_min = next(
                t for t in window if api_full.get(t, api_alive_at(deaths, t)) == api_min
            )
            t_eng_min = next(
                (
                    t
                    for t in secs
                    if t >= a - 5 and t <= b + 20 and eng[t] is not None and eng[t] <= api_min
                ),
                None,
            )
            fight_rows.append(
                {
                    "side": side,
                    "first_death_s": a,
                    "last_death_s": b,
                    "deaths": n,
                    "phase": phase_of(a),
                    "api_min_alive": api_min,
                    "engine_min_alive": min(eng_known) if eng_known else None,
                    "seconds": len(span),
                    "known_seconds": len(eng_known),
                    "exact_seconds": sum(1 for e, x in fp if e is not None and e == x),
                    "lag_to_min_s": (t_eng_min - t_api_min) if t_eng_min is not None else None,
                }
            )
        per_side[side] = {
            **accuracy(pairs),
            "within_1s_share": round(sum(tol) / max(sum(e is not None for e, _ in pairs), 1), 4),
            "lagging_0_3s_share": round(
                sum(lagged) / max(sum(e is not None for e, _ in pairs), 1), 4
            ),
            "gross_runs": gross,
            "titan_cut_excluded_seconds": excluded[side],
            "drops": lag_summary(drops[0], len(drops[1]), len(drops[2])),
            "rises": lag_summary(rises[0], len(rises[1]), len(rises[2])),
            "api_events_unobservable": len(api_ev) - len(api_obs),
            "_lags": {"drops": drops[0], "rises": rises[0]},
            "_unpaired": {"drops": len(drops[1]), "rises": len(rises[1])},
            "_extra": {"drops": len(drops[2]), "rises": len(rises[2])},
        }
        rows += fight_rows
    return {
        "match_id": match_id,
        "label_source": "api",
        "titan_cut": titan_cut,
        "game_seconds": len(all_secs),
        "duplicate_game_seconds": duplicates,
        "first_s": all_secs[0] if all_secs else None,
        "last_s": all_secs[-1] if all_secs else None,
        "duration_s": norm.duration_s,
        "engine_seconds_after_api_end": postgame,
        "alive_known_kills_unknown_seconds": alive_without_kills,
        "pooled": accuracy(all_pairs),
        "by_phase": {p: accuracy(v) for p, v in by_phase.items()},
        "sides": per_side,
        "fights": rows,
        "_pairs": all_pairs,
        "_phase_pairs": by_phase,
    }


def _unscorable_side(excluded: int) -> dict[str, Any]:
    """A side with no game second before the API's end to score (Codex late r2 #6)."""
    return {
        **accuracy([]),
        "unscorable": True,
        "within_1s_share": None,
        "lagging_0_3s_share": None,
        "gross_runs": [],
        "titan_cut_excluded_seconds": excluded,
        "drops": lag_summary([], 0, 0),
        "rises": lag_summary([], 0, 0),
        "api_events_unobservable": 0,
        "_lags": {"drops": [], "rises": []},
        "_unpaired": {"drops": 0, "rises": 0},
        "_extra": {"drops": 0, "rises": 0},
    }


def _pool(games: list[dict[str, Any]]) -> dict[str, Any]:
    pairs = [p for g in games for p in g["_pairs"]]
    phase = {p: [x for g in games for x in g["_phase_pairs"][p]] for p, _, _ in PHASES}
    out: dict[str, Any] = {
        "games": len(games),
        "pooled": accuracy(pairs),
        "by_phase": {p: accuracy(v) for p, v in phase.items()},
    }
    for kind in ("drops", "rises"):
        lags = [x for g in games for s in SIDES for x in g["sides"][s]["_lags"][kind]]
        missed = sum(g["sides"][s]["_unpaired"][kind] for g in games for s in SIDES)
        extra = sum(g["sides"][s]["_extra"][kind] for g in games for s in SIDES)
        out[kind] = lag_summary(lags, missed, extra)
    fr = [f for g in games for f in g["fights"]]
    out["fights"] = _fight_summary(fr)
    out["alive_known_kills_unknown_seconds"] = sum(
        g["alive_known_kills_unknown_seconds"] for g in games
    )
    runs = [r for g in games for s in SIDES for r in g["sides"][s]["gross_runs"]]
    out["gross_runs"] = {
        "runs": len(runs),
        "seconds": sum(r["seconds"] for r in runs),
        "longest_s": max((r["seconds"] for r in runs), default=0),
        "over_reports_alive": sum(1 for r in runs if r["max_error"] > 0),
    }
    known = sum(g["sides"][s]["known"] for g in games for s in SIDES)
    out["lagging_0_3s_share"] = round(
        sum(
            (g["sides"][s]["lagging_0_3s_share"] or 0) * g["sides"][s]["known"]
            for g in games
            for s in SIDES
        )
        / max(known, 1),
        4,
    )
    return out


def _fight_summary(fr: list[dict[str, Any]]) -> dict[str, Any]:
    seen = [f for f in fr if f["known_seconds"] > 0]
    wipes = [f for f in seen if f["api_min_alive"] == 0]
    depth = [f["engine_min_alive"] - f["api_min_alive"] for f in seen]
    lag = [f["lag_to_min_s"] for f in seen if f["lag_to_min_s"] is not None]
    return {
        "fights": len(fr),
        "with_engine_readings": len(seen),
        "wipes_api_min_0": len(wipes),
        "seconds": sum(f["seconds"] for f in fr),
        "known_seconds": sum(f["known_seconds"] for f in fr),
        "exact_share_of_known": round(
            sum(f["exact_seconds"] for f in fr) / max(sum(f["known_seconds"] for f in fr), 1), 4
        ),
        "depth_error_counts": {str(k): v for k, v in sorted(Counter(depth).items())},
        "depth_exact": sum(1 for d in depth if d == 0),
        "wipes_depth_exact": sum(1 for f in wipes if f["engine_min_alive"] == 0),
        "lag_to_min_s": lag_summary(lag, len(seen) - len(lag), 0),
    }


# -- measurement 2a: engine alive values through the model --------------------------------


def engine_alive_cost(bundle, games: dict[int, str], ticks_by_scan: dict[str, list]):
    from dlns_live.ml.features import ALL_FEATURE_KEYS, snapshot_rows
    from dlns_live.tools.labels import load_match

    rows_out = []
    missing = 0
    for match_id, scan in games.items():
        payload = load_match(match_id)
        live = _engine_series(ticks_by_scan[scan], match_id, until_s=payload["duration_s"])
        for row in snapshot_rows(payload):
            ts = int(row["game_time_s"])
            tick = next((live[ts - d] for d in range(NEAREST_S + 1) if ts - d in live), None)
            vals = {s: (tick.features.get(f"{s}_alive") if tick else None) for s in SIDES}
            if any(v is None for v in vals.values()):
                missing += 1
                continue
            api = {k: row[k] for k in ALL_FEATURE_KEYS}
            swapped = api | {f"{s}_alive": float(v) for s, v in vals.items()}
            frame = pd.DataFrame([api, swapped])
            entry: dict[str, Any] = {
                "match_id": match_id,
                "broadcast": BROADCASTS[scan],
                "game_time_s": ts,
                "phase": phase_of(ts),
                "alive_error": {s: swapped[f"{s}_alive"] - api[f"{s}_alive"] for s in SIDES},
            }
            for tier in TIERS:
                p = np.asarray(bundle.tiers[tier].predict_frame(frame), dtype=float)
                entry[f"p_api_tier{tier}"] = round(float(p[0]), 4)
                entry[f"p_engine_alive_tier{tier}"] = round(float(p[1]), 4)
            rows_out.append(entry)

    def d(rows, tier):
        return [abs(r[f"p_engine_alive_tier{tier}"] - r[f"p_api_tier{tier}"]) for r in rows]

    wrong = [r for r in rows_out if any(v != 0 for v in r["alive_error"].values())]
    errs = [int(v) for r in rows_out for v in r["alive_error"].values()]
    return {
        "label_source": "api",
        "snapshots_with_engine_alive": len(rows_out),
        "snapshots_without": missing,
        "snapshot_side_errors": error_distribution(errs),
        "snapshots_with_any_alive_error": len(wrong),
        "pooled": {f"tier{t}": summarize(d(rows_out, t)) for t in TIERS},
        "only_wrong_snapshots": {f"tier{t}": summarize(d(wrong, t)) for t in TIERS},
        "by_phase": {
            f"tier{t}|{p}": summarize(d([r for r in rows_out if r["phase"] == p], t))
            for t in TIERS
            for p, _, _ in PHASES
        },
        "by_broadcast": {
            f"tier{t}|{b}": summarize(d([r for r in rows_out if r["broadcast"] == b], t))
            for t in TIERS
            for b in sorted(set(BROADCASTS.values()))
        },
        "rows": rows_out,
    }


def per_second_cost(bundle, games: dict[int, str], ticks_by_scan: dict[str, list]):
    """|Δp| at every clocked second with an engine alive count, not only at snapshots.

    API snapshots are 180 s apart and rarely fall inside a fight. Here each second gets the
    features of the last API snapshot at or before it, with the clock, kills, 180 s kills
    and alive counts recomputed from ``death_details`` at that second (souls stay at the
    snapshot's values), once with the API's alive counts and once with the engine's."""
    from dlns_live.ml.features import (
        ALL_FEATURE_KEYS,
        WINDOW_S,
        normalize_match,
        snapshot_rows,
    )
    from dlns_live.tools.labels import load_match

    api_rows, eng_rows, meta = [], [], []
    for match_id, scan in games.items():
        payload = load_match(match_id)
        norm = normalize_match(payload)
        snaps = snapshot_rows(payload)
        fight_secs = {
            (team, t)
            for team in (0, 1)
            for a, b, _ in fights(norm.deaths[team])
            for t in range(a, b + FIGHT_TAIL_S + 1)
        }
        live = _engine_series(ticks_by_scan[scan], match_id, until_s=norm.duration_s)
        for t in sorted(live):
            vals = {s: live[t].features.get(f"{s}_alive") for s in SIDES}
            base = next((r for r in reversed(snaps) if r["game_time_s"] <= t), None)
            if base is None or any(v is None for v in vals.values()):
                continue
            api = {k: base[k] for k in ALL_FEATURE_KEYS} | {"game_time_s": float(t)}
            for team, side in enumerate(SIDES):
                enemy = norm.deaths[1 - team]
                api[f"{side}_kills"] = float(sum(1 for dt, _, _ in enemy if dt <= t))
                api[f"{side}_kills_180s"] = float(
                    sum(1 for dt, _, _ in enemy if t - WINDOW_S < dt <= t)
                )
                api[f"{side}_alive"] = float(api_alive_at(norm.deaths[team], t))
            api_rows.append(api)
            eng_rows.append(api | {f"{s}_alive": float(v) for s, v in vals.items()})
            meta.append(
                (
                    BROADCASTS[scan],
                    phase_of(t),
                    any((team, t) in fight_secs for team in (0, 1)),
                    any(eng_rows[-1][f"{s}_alive"] != api[f"{s}_alive"] for s in SIDES),
                )
            )
    if not meta:
        # No second inside the API timeline with an engine alive count (Codex late r3 #4).
        return {"label_source": "api", "seconds": 0, "unscorable": True}
    a, e = pd.DataFrame(api_rows), pd.DataFrame(eng_rows)
    out: dict[str, Any] = {"label_source": "api", "seconds": len(meta)}
    bc = np.array([m[0] for m in meta])
    ph = np.array([m[1] for m in meta])
    fight = np.array([m[2] for m in meta])
    wrong = np.array([m[3] for m in meta])
    for tier in TIERS:
        d = np.abs(_predict(bundle, e, tier) - _predict(bundle, a, tier))
        out[f"tier{tier}"] = summarize(d)
        out[f"tier{tier}|share_over_0.02"] = round(float(np.mean(d > 0.02)), 4)
        out[f"tier{tier}|share_over_0.05"] = round(float(np.mean(d > 0.05)), 4)
        out[f"tier{tier}|share_over_0.10"] = round(float(np.mean(d > 0.10)), 4)
        out[f"tier{tier}|wrong_seconds"] = summarize(d[wrong])
        out[f"tier{tier}|in_fights"] = summarize(d[fight])
        out[f"tier{tier}|in_fights_share_over_0.05"] = (
            round(float(np.mean(d[fight] > 0.05)), 4) if fight.any() else None
        )
        for p, _, _ in PHASES:
            out[f"tier{tier}|{p}"] = summarize(d[ph == p])
            out[f"tier{tier}|{p}|share_over_0.05"] = (
                round(float(np.mean(d[ph == p] > 0.05)), 4) if (ph == p).any() else None
            )
        for b in sorted(set(bc)):
            out[f"tier{tier}|{b}"] = summarize(d[bc == b])
    return out


# -- measurement 2b: simulated alive errors on the DLNS dataset ---------------------------


def _predict(bundle, frame: pd.DataFrame, tier: int) -> np.ndarray:
    return np.asarray(bundle.tiers[tier].predict_frame(frame), dtype=float)


def perturbation_table(bundle, frame: pd.DataFrame) -> dict[str, Any]:
    phase = np.array([phase_of(t) for t in frame["game_time_s"]])
    base = {t: _predict(bundle, frame, t) for t in TIERS}
    groups: dict[str, Any] = {}
    by_phase: dict[str, Any] = {}
    for k in KS:
        for tier in TIERS:
            diffs, changed = [], []
            for side in SIDES:
                for sign in (1, -1):
                    moved = perturb_alive(frame, {side: sign * k})
                    diffs.append(np.abs(_predict(bundle, moved, tier) - base[tier]))
                    changed.append(
                        moved[f"{side}_alive"].to_numpy() != frame[f"{side}_alive"].to_numpy()
                    )
            d = np.concatenate(diffs)
            c = np.concatenate(changed)
            ph = np.concatenate([phase] * 4)
            groups[f"one_side_k{k}|tier{tier}"] = summarize(d[c])
            for p, _, _ in PHASES:
                by_phase[f"one_side_k{k}|tier{tier}|{p}"] = summarize(d[c & (ph == p)])
    # A missed fight: a side with <= 2 alive read as 6 (the engine never saw the deaths).
    missed: dict[str, Any] = {}
    for tier in TIERS:
        diffs, phs = [], []
        for side in SIDES:
            mask = frame[f"{side}_alive"].to_numpy() <= 2
            moved = frame.copy()
            moved.loc[mask, f"{side}_alive"] = 6.0
            diffs.append(np.abs(_predict(bundle, moved, tier) - base[tier])[mask])
            phs.append(phase[mask])
        d, ph = np.concatenate(diffs), np.concatenate(phs)
        missed[f"tier{tier}"] = summarize(d)
        for p, _, _ in PHASES:
            missed[f"tier{tier}|{p}"] = summarize(d[ph == p])
    alive = np.concatenate([frame[f"{s}_alive"].to_numpy() for s in SIDES])
    return {
        "groups": groups,
        "by_phase": by_phase,
        "missed_fight_le2_read_as_6": missed,
        "snapshots_by_phase": {p: int((phase == p).sum()) for p, _, _ in PHASES},
        "side_alive_counts": {str(int(k)): int(v) for k, v in sorted(Counter(alive).items())},
    }


def outcome_metrics(
    bundle, test: pd.DataFrame, error_counts: Mapping[str, int], seed: int
) -> dict[str, Any]:
    """Log loss / Brier on the DLNS test split: API alive against alive with an error drawn
    per side and snapshot from the engine's measured per-second error distribution (known
    seconds; bins -3 / +3 applied as exactly -3 / +3)."""
    from dlns_live.ml.evaluate import paired_bootstrap

    rng = np.random.default_rng(seed)
    values = np.array([int(k) for k in error_counts], dtype=float)
    weights = np.array([error_counts[k] for k in error_counts], dtype=float)
    y = test["label"].to_numpy(dtype=float)
    ids = test["match_id"].to_numpy()
    n = len(test)
    cases = {}
    if weights.sum() > 0:
        weights /= weights.sum()
        cases["engine_error_draw"] = {s: rng.choice(values, n, p=weights) for s in SIDES}
    # (With no scored second there is no error distribution to draw from, Codex late r3 #4.)
    cases["random_sign_1"] = {s: rng.choice([-1.0, 1.0], n) for s in SIDES}
    out: dict[str, Any] = {"rows": n, "matches": int(len(np.unique(ids))), "label_source": "api"}
    if "engine_error_draw" not in cases:
        out["engine_error_draw"] = "unscorable: no engine error measured"
    for tier in TIERS:
        base = _predict(bundle, test, tier)
        for name, deltas in cases.items():
            p = _predict(bundle, perturb_alive(test, deltas), tier)
            boot = paired_bootstrap(
                ids, y, p, base, n_boot=1000, seed=seed, names=("log_loss", "brier")
            )
            out[f"{name}|tier{tier}"] = {
                m: {kk: round(float(vv), 5) for kk, vv in v.items()} for m, v in boot.items()
            }
    return out


def _strip(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", default=str(MODELS_ROOT / "current"))
    ap.add_argument("--dataset", default="dlns_f3", help="DLNS dataset name under data/datasets")
    ap.add_argument("--out", default=str(DATA_ROOT / "eval" / "alive_accuracy.json"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-engine", action="store_true", help="skip the scan replays")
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
        BROADCASTS.clear()
        BROADCASTS.update({s: s for s in SCANS.values()})

    from dlns_live.ml.inference import load_model
    from dlns_live.ml.train import load_data

    model = load_model(args.model)
    data = load_data(stratum=None, suffix=args.dataset.removeprefix("dlns"))
    frame = data.dlns.reset_index(drop=True)
    test = data.dlns_split.test.reset_index(drop=True)
    result: dict[str, Any] = {
        "label_source": "api",
        "model_version": model.model_version,
        "dataset": args.dataset,
        "snapshots": len(frame),
        "matches": int(frame["match_id"].nunique()),
        "seed": args.seed,
        "perturbation": perturbation_table(model.bundle, frame),
    }
    if not args.no_engine:
        from dlns_live.eval.cv_eval import run_engine

        ticks_by_scan = {
            s: run_engine(DATA_ROOT / "scans" / s)[1] for s in sorted(set(SCANS.values()))
        }
        games = {m: engine_vs_api(m, ticks_by_scan[s]) for m, s in SCANS.items()}
        result["engine_vs_api"] = {
            "per_game": {str(m): g for m, g in games.items()},
            "by_broadcast": {
                b: _pool([g for m, g in games.items() if BROADCASTS[SCANS[m]] == b])
                for b in sorted(set(BROADCASTS.values()))
            },
            "all": _pool(list(games.values())),
        }
        # Same comparison with the API truth left out where a titan loss cut the respawn
        # timers on screen (titan_uncertain).
        cut = {m: engine_vs_api(m, ticks_by_scan[s], titan_cut=True) for m, s in SCANS.items()}
        result["engine_vs_api_titan_cut"] = {
            "per_game": {
                str(m): {
                    "pooled": g["pooled"],
                    "sides": {
                        side: {
                            k: g["sides"][side][k]
                            for k in ("gross_runs", "titan_cut_excluded_seconds")
                        }
                        for side in SIDES
                    },
                }
                for m, g in cut.items()
            },
            "all": _pool(list(cut.values())),
        }
        result["engine_alive_cost"] = engine_alive_cost(model.bundle, SCANS, ticks_by_scan)
        result["per_second_cost"] = per_second_cost(model.bundle, SCANS, ticks_by_scan)
        errors = result["engine_vs_api"]["all"]["pooled"]["error"]
        result["outcome_test_split"] = outcome_metrics(model.bundle, test, errors, args.seed)
    result = _strip(result)
    path = writable_path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1))
    print(json.dumps(result["perturbation"]["groups"], indent=1))
    if "engine_vs_api" in result:
        print(json.dumps(result["engine_vs_api"]["all"], indent=1))
        print(json.dumps(result["engine_vs_api_titan_cut"]["all"], indent=1))
        print(json.dumps(result["engine_alive_cost"]["pooled"], indent=1))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

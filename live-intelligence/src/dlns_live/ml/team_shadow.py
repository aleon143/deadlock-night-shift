"""Team strength in the background (docs/reports/team-strength.md, section 5, D57).

A second win probability, computed beside the live one and shown nowhere: the live model's tier
score with a head that also knows the teams' ratings. Everything that could be tuned is frozen in
`team_shadow.json`; only the results behind the ratings grow. Matches that start after the freeze
decide whether it is worth shipping, by the rule in `decide`.

    uv run python -m dlns_live.ml.team_shadow score [--db data/live.sqlite]
    uv run python -m dlns_live.ml.team_shadow freeze --data dlns_f4   # done once, 2026-12-22

Match data originates from the dlns-stats community project.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
import time
import zlib
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.acquire.paths import dlns_archive_dir, dlns_registry_dir
from dlns_live.config import DATA_ROOT, MODELS_ROOT, PROJECT_ROOT, writable_path
from dlns_live.ml.context import GameResult, TeamRatings
from dlns_live.ml.evaluate import paired
from dlns_live.ml.features import normalize_match
from dlns_live.ml.model import ContextHead, TierModel, _sigmoid, derive

FILE = Path(__file__).with_name("team_shadow.json")
# What was found at each look, written once and committed: a later run never repeats a look.
LOOKS_FILE = PROJECT_ROOT / "docs" / "reports" / "team-strength-looks.json"
CAP = 300.0  # largest rating gap used, in Elo points, when fitting and when predicting
C = 10.0  # L2 strength of the rating weights, as in every earlier test
FEATURE = "elo_diff"
# Numbers of rated matches at which the results are looked at, and nowhere in between.
LOOKS = (70, 200, 400)
GO_ON = "go on"
EARLY_S = 600  # the first ten minutes: where team strength helps, and the main measure

Results = dict[int, GameResult]


def _result(start: int, end: int, amber: str, sapphire: str, won: Any) -> GameResult:
    return GameResult(int(start), amber, sapphire, (), (), bool(won), int(end))


def base_digest(tiers: Mapping[int, TierModel]) -> str:
    """Identifies the tier scores a head was fitted on."""
    parts = {
        str(t): [m.kind, list(m.extras)]
        + [None if a is None else [float(v) for v in a] for a in (m.coef, m.scale)]
        for t, m in sorted(tiers.items())
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def calibration(tiers: Mapping[int, TierModel]) -> dict[str, list[float]]:
    return {str(t): [m.cal_a, m.cal_b] for t, m in sorted(tiers.items())}


class TeamShadow:
    def __init__(
        self, frozen: Mapping[str, Any], tiers: Mapping[int, TierModel], later: Results
    ) -> None:
        """``later``: results that are not in the frozen file. A frozen one is never replaced."""
        if base_digest(tiers) != frozen["base_digest"]:
            raise ValueError(f"made for {frozen['base_model_version']}, not for this model")
        self.model_version = str(frozen["model_version"])
        self.frozen_at = int(frozen["frozen_at"])
        self.tiers = tiers
        self.heads = {int(t): ContextHead.from_json(h) for t, h in frozen["heads"].items()}
        self.slopes = {int(t): float(a) for t, a in frozen["slopes_without"].items()}
        self.k, self.half_life = float(frozen["k"]), frozen["half_life_days"]
        self.cap = float(frozen["cap"])
        self.results: Results = later | {int(r[0]): _result(*r[1:]) for r in frozen["results"]}

    def gap(
        self, match_id: int, amber: str, sapphire: str, start: int, evening: Results | None = None
    ) -> float:
        """Amber's rating minus sapphire's at kickoff, capped, in units of 400 points. Only
        games that had ended before ``start`` count, and never the match itself."""
        known = (evening or {}) | self.results
        ratings = TeamRatings(
            [g for i, g in known.items() if i != match_id], self.k, self.half_life
        )
        diff = ratings.rating(amber, start)[0] - ratings.rating(sapphire, start)[0]
        return float(np.clip(diff, -self.cap, self.cap)) / 400.0

    def predict(self, features: Mapping[str, Any], tier: int, gap: float) -> float | None:
        """p(amber), or None for a tier without a head."""
        if tier not in self.heads:
            return None
        model = self.tiers[tier]
        d = derive(lambda key: float(features[key]), tier, model.extras)
        return float(
            np.ravel(_sigmoid(self.heads[tier].logit(model.score(d), d["tmin"], {FEATURE: gap})))[0]
        )


def first_kickoffs(conn: sqlite3.Connection) -> dict[int, int]:
    """The earliest kickoff estimated for each match in any session. A recording shown again
    later gets a later estimate, which would let in the results of that evening (r6 #6)."""
    out: dict[int, int] = {}
    for key, value in conn.execute("SELECT key, value FROM meta WHERE key LIKE 'kickoff_utc:%'"):
        match_id = int(key.rsplit(":", 1)[1])
        out[match_id] = min(int(value), out.get(match_id, int(value)))
    return out


def results_of_evening(conn: sqlite3.Connection) -> Results:
    """Games the analyzer itself saw end in a live capture: teams, winner and length as read from
    the broadcast, start as estimated at the first prediction. A pause makes the end time too
    early, never past the next kickoff of the same broadcast."""
    out: Results = {}
    for r in conn.execute(
        "SELECT o.match_id, CAST(k.value AS INTEGER), o.duration_s, "
        "m.amber_team_id, m.sapphire_team_id, o.winner_side "
        "FROM outcomes o JOIN matches m ON m.match_id = o.match_id "
        "JOIN meta k ON k.key = 'kickoff_utc:' || m.source_id || ':' || m.match_id "
        "WHERE o.label_source = 'broadcast' AND o.duration_s IS NOT NULL "
        "AND m.amber_team_id <> m.sapphire_team_id "
        "AND coalesce(m.side_status, '') <> 'conflict' ORDER BY 2, m.match_key"
    ):
        start = int(r[1])
        out.setdefault(int(r[0]), _result(start, start + r[2], r[3], r[4], r[5] == "amber"))
    return out


def archived_results(skip: Iterable[int], registry: Path, archive: Path) -> Results:
    """Results of registry games with both teams that are archived and not in ``skip``."""
    out: Results = {}
    skip = set(skip)
    with open(registry / "games.csv", encoding="utf-8", newline="") as fh:
        games = [g for g in csv.DictReader(fh) if g["status"] == "eligible" and g["match_id"]]
    for g in games:
        match_id, path = int(g["match_id"]), archive / f"{g['match_id']}.json.gz"
        if match_id in skip or not (g["amber_team"] and g["sapphire_team"]) or not path.exists():
            continue
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                m = normalize_match(json.load(fh))
        # An unusable payload is not a result, and no reason to go without the others.
        except (OSError, EOFError, zlib.error, ValueError, LookupError, TypeError, AttributeError):
            print(f"team strength: the archived file of match {match_id} is unusable", flush=True)
            continue
        if m.winner is not None:
            out[match_id] = _result(
                m.start_time, m.start_time + m.duration_s,
                g["amber_team"], g["sapphire_team"], m.winner == 0,
            )  # fmt: skip
    return out


def unregistered(registry: Path, archive: Path) -> set[str]:
    with open(registry / "games.csv", encoding="utf-8", newline="") as fh:
        known = {g["match_id"] for g in csv.DictReader(fh)}
    return {p.name.removesuffix(".json.gz") for p in archive.glob("*.json.gz")} - known


def load_shadow(model: Any, file: Path = FILE) -> TeamShadow | None:
    """The background model for ``model``, or None (with the reason printed): it must never keep
    the live one from starting. Without registry or archive the frozen results are used."""
    try:
        frozen = json.loads(file.read_text(encoding="utf-8"))
        tiers = {t: model.bundle.tiers[t] for t in (1, 2, 3)}
        # The live arm of the comparison must stay what it was, its calibration too (r6 #5).
        if (model.model_version, calibration(tiers)) != (
            frozen["base_model_version"], frozen["base_calibration"]
        ):  # fmt: skip
            raise ValueError(f"made for {frozen['base_model_version']}, not for this model")
        try:
            registry, archive = dlns_registry_dir(), dlns_archive_dir()
            later = archived_results({r[0] for r in frozen["results"]}, registry, archive)
            missing = len(unregistered(registry, archive))
        except OSError:
            later, missing = {}, 0
        shadow = TeamShadow(frozen, tiers, later)
        newest = max(g.available_at for g in shadow.results.values())
        print(
            f"team strength in the background: {len(shadow.results)} results, the newest from "
            f"{datetime.fromtimestamp(newest, UTC):%Y-%m-%d}", flush=True,
        )  # fmt: skip
        if missing:
            print(
                f"  {missing} archived matches are not in the registry at {registry}: it is out "
                "of date, and so are the ratings (docs/use/obs.md, 'Before a show')", flush=True,
            )  # fmt: skip
        return shadow
    except Exception as exc:
        print(f"team strength in the background: off ({type(exc).__name__}: {exc})", flush=True)
        return None


# -- freezing -------------------------------------------------------------------------------


def freeze(data: str, base: str, now: int) -> dict[str, Any]:
    from dlns_live.ml.context import games_from_context_frame, with_end_times
    from dlns_live.ml.context_fit import tune_elo_games
    from dlns_live.ml.inference import load_model
    from dlns_live.ml.model import fit_context_head
    from dlns_live.ml.train import load_dataset

    frame = load_dataset(data)[0]
    ctx = with_end_times(load_dataset(data.replace("dlns", "dlns_context"))[0], frame)
    model = load_model(MODELS_ROOT / base)
    tiers = {t: model.bundle.tiers[t] for t in (1, 2, 3)}
    elo, _ = tune_elo_games(games_from_context_frame(ctx))
    rated = ctx.dropna(subset=["amber_team", "sapphire_team"])
    columns = ["match_id", "start_time", "end_time", "amber_team", "sapphire_team", "label"]
    frozen = {
        "model_version": f"{base}+team1",
        "base_model_version": model.model_version,
        "base_digest": base_digest(tiers),
        "base_calibration": calibration(tiers),
        "frozen_at": now,
        "k": elo["k"],
        "half_life_days": elo["half_life_days"],
        "cap": CAP,
        "C": C,
        "fit_matches": int(frame["match_id"].nunique()),
        "heads": {},
        "slopes_without": {},
        "results": [
            [v.item() if hasattr(v, "item") else v for v in row]
            for row in rated[columns].itertuples(index=False, name=None)
        ],
    }
    ratings = TeamRatings(
        [_result(*r[1:]) for r in frozen["results"]], elo["k"], elo["half_life_days"]
    )
    gap = {
        r[0]: np.clip(ratings.rating(r[3], r[1])[0] - ratings.rating(r[4], r[1])[0], -CAP, CAP)
        for r in frozen["results"]
    }
    x = frame["match_id"].map(gap).fillna(0.0).to_numpy(float) / 400.0
    y = frame["label"].to_numpy(float)
    for t, m in tiers.items():
        d = m.derive_frame(frame)
        z, tmin = m.score(d), np.asarray(d["tmin"], float)
        frozen["heads"][str(t)] = fit_context_head(
            z, tmin, {FEATURE: x}, y, (FEATURE,), C
        ).to_json()
        frozen["slopes_without"][str(t)] = fit_context_head(z, tmin, {}, y, (), C).a
    return frozen


# -- scoring --------------------------------------------------------------------------------


def score_rows(shadow: TeamShadow, live: Any, frame: pd.DataFrame) -> pd.DataFrame:
    """Snapshots of rated matches that started after the freeze, oldest match first, with the
    probability of each model at tiers 1-3: ``live_t``, ``team_t``, ``slope_t`` (refitted slope
    without ratings, to tell the two changes apart)."""
    rows = frame[
        (frame["start_time"] >= shadow.frozen_at) & frame["match_id"].isin(list(shadow.results))
    ].sort_values(["start_time", "match_id", "game_time_s"], kind="stable")
    rows = rows.reset_index(drop=True)
    gaps = {}
    for i in rows["match_id"].unique():
        g = shadow.results[int(i)]
        gaps[i] = shadow.gap(int(i), str(g.amber_team), str(g.sapphire_team), g.start)
    rows["gap"] = rows["match_id"].map(gaps).astype(float)
    for t, model in shadow.tiers.items():
        d = model.derive_frame(rows)
        z = model.score(d)
        rows[f"live_{t}"] = live.bundle.tiers[t].predict_frame(rows)
        rows[f"team_{t}"] = _sigmoid(
            shadow.heads[t].logit(z, d["tmin"], {FEATURE: rows["gap"].to_numpy()})
        )
        rows[f"slope_{t}"] = _sigmoid(shadow.slopes[t] * z)
    return rows


def first_matches(rows: pd.DataFrame, n: int, seen: Iterable[int] = ()) -> pd.DataFrame:
    """The first ``n`` matches; those of an earlier look (``seen``) stay in, so that a match
    archived late counts at the next look instead of changing an earlier one."""
    ids = list(rows["match_id"].drop_duplicates())
    seen = set(seen)
    order = [i for i in ids if i in seen] + [i for i in ids if i not in seen]
    return rows[rows["match_id"].isin(order[:n])]


def decide(rows: pd.DataFrame, look: int) -> tuple[str, dict[str, Any]]:
    """The rule, written before any new match was scored. ``rows``: the first ``look`` matches.

    Main measure: log loss of the background model minus the live one in the first ten minutes,
    at tiers 1 and 2. *Better*: both intervals entirely below 0 and the difference over the
    whole game below 0 too; can be concluded at the second and third look only, each with a 97.5%
    interval because there are two chances. *Worse*: one interval entirely above 0, at any look.
    Otherwise go on, and after the last look: not shown to be better, so not shipped."""
    early = rows[rows["game_time_s"] < EARLY_S]
    level = 0.95 if look == LOOKS[0] else 0.975
    first = {t: paired(early, f"team_{t}", f"live_{t}", level) for t in (1, 2)}
    whole = {t: paired(rows, f"team_{t}", f"live_{t}", level) for t in (1, 2)}
    if any(r["ci"][0] > 0 for r in first.values()):
        verdict = "worse: drop it"
    elif (
        look > LOOKS[0]
        and all(r["ci"][1] < 0 for r in first.values())
        and all(r["diff"] < 0 for r in whole.values())
    ):
        verdict = "better: propose it to the owner"
    else:
        verdict = "not shown to be better: drop it" if look == LOOKS[-1] else GO_ON
    return verdict, {"first ten minutes": first, "whole game": whole}


def favourites(rows: pd.DataFrame, column: str) -> dict[str, list[float]]:
    """At each match's first snapshot: ``[matches, mean probability shown, share won]`` of
    favourites above 80% and 85%."""
    f = rows.groupby("match_id").first()
    p = np.maximum(f[column], 1 - f[column])
    won = np.where(f[column] > 0.5, f["label"], 1 - f["label"])
    out = {}
    for lo in (0.80, 0.85):
        k = (p > lo).to_numpy()
        if k.any():
            out[str(lo)] = [int(k.sum()), float(p[k].mean()), float(won[k].mean())]
    return out


def digest(rows: pd.DataFrame) -> str:
    values = rows[["match_id", "game_time_s", "label", "live_2", "team_2"]].round(4)
    return hashlib.sha256(values.to_csv(index=False).encode()).hexdigest()[:16]


def look_at(shadow: TeamShadow, rows: pd.DataFrame, look: int) -> dict[str, Any]:
    verdict, parts = decide(rows, look)
    with_cloud9 = [
        "cloud9" in (shadow.results[i].amber_team, shadow.results[i].sapphire_team)
        for i in rows["match_id"].astype(int)
    ]
    others = rows[~np.array(with_cloud9)]
    out: dict[str, Any] = {"look": look, "verdict": verdict} | parts
    # Reported, decides nothing.
    out["ratings alone"] = paired(rows, "team_2", "slope_2")
    if len(others):
        out["without cloud9"] = paired(others, "team_2", "live_2")
    out["favourites"] = {m: favourites(rows, f"{m}_2") for m in ("live", "team")}
    out["match_ids"] = [int(i) for i in rows["match_id"].drop_duplicates()]
    out["digest"] = digest(rows)
    return json.loads(json.dumps(out))  # as it will be read back


def score(
    shadow: TeamShadow, live: Any, frame: pd.DataFrame, looks: list[dict[str, Any]]
) -> dict[str, Any]:
    """The state of the test. ``looks``: what earlier runs found; a look reached since is added
    to it, each in its turn and none after a final verdict (Claude r6 #1). Before the first look,
    and between looks, only the number of matches is given: figures seen early would turn into
    decisions."""
    rows = score_rows(shadow, live, frame)
    n = int(rows["match_id"].nunique())
    changed = []
    for i, look in enumerate(LOOKS):
        if looks and looks[-1]["verdict"] != GO_ON and len(looks) <= i:
            break
        if len(looks) > i:
            same = rows[rows["match_id"].isin(looks[i]["match_ids"])]
            if digest(same) != looks[i]["digest"]:
                changed.append(look)
        elif n >= look:
            seen = looks[-1]["match_ids"] if looks else ()
            looks.append(look_at(shadow, first_matches(rows, look, seen), look))
        else:
            break
    over = bool(looks) and looks[-1]["verdict"] != GO_ON
    return {
        "model_version": shadow.model_version,
        "new rated matches": n,
        "next look at": None if over or len(looks) == len(LOOKS) else LOOKS[len(looks)],
        "looks": looks,
        "data changed since the look at": changed,
    }


def recorded(conn: sqlite3.Connection, shadow: TeamShadow) -> dict[int, dict[str, float]]:
    """Per match the analyzer recorded: frames, and how far its probability was from the one
    computed with every result known today (mean, in points). A large difference means the live
    ratings missed results, so the scorer tests something the live system did not do. It says
    nothing about who won."""
    kickoffs, evening = first_kickoffs(conn), results_of_evening(conn)
    gaps: dict[int, float | None] = {}
    off: dict[int, list[float]] = {}
    for match_id, amber, sapphire, tier, p, features in conn.execute(
        "SELECT m.match_id, m.amber_team_id, m.sapphire_team_id, p.tier, p.p_amber, s.features "
        "FROM predictions p JOIN matches m USING (match_key) "
        "JOIN snapshots s USING (match_key, video_time_ms) "
        "WHERE p.model_version = ? AND m.match_id IS NOT NULL",
        (shadow.model_version,),
    ):
        if match_id not in gaps:
            known = shadow.results.get(match_id)
            start = known.start if known else kickoffs.get(match_id)
            ready = start is not None and amber and sapphire
            gaps[match_id] = (
                shadow.gap(match_id, amber, sapphire, start, evening) if ready else None
            )
        gap = gaps[match_id]
        now = None if gap is None else shadow.predict(json.loads(features), tier, gap)
        off.setdefault(match_id, []).append(np.nan if now is None else abs(now - p) * 100)
    return {
        i: {"frames": len(v), "points from today's value": round(float(np.mean(v)), 2)}
        for i, v in off.items()
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--data", required=True)
    f.add_argument("--base", default="v6")
    s = sub.add_parser("score")
    s.add_argument("--db", help="also list the matches a live database recorded")
    s.add_argument("--out", default=str(DATA_ROOT / "eval" / "team_shadow.json"))
    args = ap.parse_args(argv)
    if args.command == "freeze":
        if FILE.exists():
            raise SystemExit(f"{FILE.name} exists: frozen means frozen")
        frozen = freeze(args.data, args.base, int(time.time()))
        text = json.dumps(frozen, indent=1).split(' "results": [')[0]
        rows = ",\n".join("  " + json.dumps(r) for r in frozen["results"])
        FILE.write_text(f'{text} "results": [\n{rows}\n ]\n}}\n', encoding="utf-8")
        print({k: v for k, v in frozen.items() if k != "results"})
        return
    from dlns_live.ml.dataset import build_dlns
    from dlns_live.ml.inference import load_model

    live = load_model(MODELS_ROOT / json.loads(FILE.read_text())["model_version"].split("+")[0])
    shadow = load_shadow(live)
    if shadow is None:
        raise SystemExit(1)
    looks = json.loads(LOOKS_FILE.read_text(encoding="utf-8")) if LOOKS_FILE.exists() else []
    before = len(looks)
    result = score(shadow, live, build_dlns(dlns_archive_dir(), dlns_registry_dir())[0], looks)
    if len(looks) > before:
        LOOKS_FILE.write_text(json.dumps(looks, indent=1) + "\n", encoding="utf-8")
        print(f"new look written to {LOOKS_FILE}: commit it")
    if args.db:
        conn = sqlite3.connect(f"{Path(args.db).resolve().as_uri()}?mode=ro", uri=True)
        result["recorded live"] = recorded(conn, shadow)
        conn.close()
    text = json.dumps(result, indent=1)
    out = writable_path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

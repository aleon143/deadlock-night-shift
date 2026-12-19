"""Kill feed and banner reader against the API payload (`label_source = api`).

    # 1. cache feed crops for a game (2 fps, from the recording; under DLNS_LIVE_DATA)
    uv run python -m dlns_live.tools.eval_killfeed dump --match 112691800
    # 2. score the reader on the cached crops
    uv run python -m dlns_live.tools.eval_killfeed score --match 112691800

Frames are aligned to game time through the cached scan (`tools.labels.match_frames`: the
engine's trusted clock on frames of this match ID). Games 109111762 and 109130915 (the EU
finals, `qp0mpcj7qYs`) are held out: nothing in `vision/killfeed.py` was tuned on them.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import DATA_ROOT, writable_path

ENGINE_EVAL = {  # the engine's own scoring of the same games (`eval.cv_eval`), for its extras
    112691800: "kSoLtekXbKk/eval.json",
    112714806: "kSoLtekXbKk_g2/eval.json",
    109111762: "qp0mpcj7qYs/eval_109111762.json",
    109130915: "qp0mpcj7qYs/eval_109130915.json",
}
REVIVE_WINDOW = (0.0, 20.0)  # revive line first seen minus the death it undoes
GAMES = {
    112691800: ("kSoLtekXbKk", "kSoLtekXbKk", "dev"),
    112714806: ("kSoLtekXbKk_g2", "kSoLtekXbKk", "dev"),
    109111762: ("qp0mpcj7qYs", "qp0mpcj7qYs", "held_out"),
    109130915: ("qp0mpcj7qYs", "qp0mpcj7qYs", "held_out"),
}
DUMP_FPS = 2.0
CACHE = "killfeed"


def cache_dir(match_id: int) -> Path:
    return DATA_ROOT / CACHE / str(match_id)


@dataclass(frozen=True)
class Alignment:
    """Game time for a video time, from the engine's trusted clock on the scan (1 fps)."""

    video_to_game: dict[float, int]

    def game_time(self, video_time_s: float) -> float | None:
        base = float(np.floor(video_time_s))
        g = self.video_to_game.get(base)
        if g is None:
            return None
        frac = video_time_s - base
        if frac and self.video_to_game.get(base + 1.0) != g + 1:
            return None  # the clock does not run across this second: do not interpolate
        return g + frac

    @property
    def video_range(self) -> tuple[float, float]:
        return min(self.video_to_game), max(self.video_to_game)


def alignment(match_id: int) -> Alignment:
    from dlns_live.tools import scanio
    from dlns_live.tools.labels import match_frames

    scan, _, _ = GAMES[match_id]
    rows = scanio.observations(DATA_ROOT / "scans" / scan, enriched=False)
    v2g: dict[float, int] = {}
    seen_g: set[int] = set()
    for row, t, _amber in match_frames(rows, match_id):
        if t in seen_g:
            continue  # a replayed second: keep the first airing only
        seen_g.add(t)
        v2g[float(row["video_time_s"])] = t
    return Alignment(v2g)


def dump(match_id: int) -> Path:
    from dlns_live.video.source import FfmpegSource
    from dlns_live.vision.killfeed import CACHE_BOX

    _, vod, _ = GAMES[match_id]
    al = alignment(match_id)
    v0, v1 = al.video_range
    out = writable_path(cache_dir(match_id))
    out.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = CACHE_BOX
    src = FfmpegSource(
        DATA_ROOT / "footage" / "vod" / f"{vod}.mp4",
        fps=DUMP_FPS,
        start_s=v0,
        duration_s=v1 - v0 + 1,
    )
    index = []
    for fr in src:
        g = al.game_time(fr.video_time_s)
        if g is None:
            continue
        name = f"{fr.video_time_s:08.1f}.png"
        cv2.imwrite(str(out / name), fr.image[y0:y1, x0:x1])
        index.append({"video_time_s": fr.video_time_s, "game_time_s": g, "file": name})
    (out / "index.json").write_text(json.dumps({"box": CACHE_BOX, "frames": index}))
    return out


FACTION = {0: "amber", 1: "sapphire"}
KILL_WINDOW = (-2.0, 6.0)  # detected first sighting minus API death time
MID_KILLED_WINDOW = (-3.0, 20.0)
MID_CLAIM_WINDOW = (-3.0, 60.0)


def objective_class(team_objective_id: int) -> int:
    """Icon class of an API objective: -1 guardian, -2 walker, -3 anything else."""
    if 1 <= team_objective_id <= 4:
        return -1
    if 5 <= team_objective_id <= 7:
        return -2
    return -3


def api_truth(match_id: int) -> dict:
    from dlns_live.tools.labels import load_match

    m = load_match(match_id)
    by_slot = {p["player_slot"]: p for p in m["players"]}
    deaths = []
    for p in m["players"]:
        for d in p["death_details"]:
            killer = by_slot.get(d.get("killer_player_slot"))
            deaths.append(
                {
                    "t": d["game_time_s"],
                    "victim_faction": FACTION[p["team"]],
                    "victim_hero": p["hero_id"],
                    "killer_faction": FACTION[killer["team"]] if killer else None,
                    "killer_hero": killer["hero_id"] if killer else None,
                    "self": bool(killer and killer["team"] == p["team"]),
                }
            )
    deaths.sort(key=lambda d: d["t"])
    objectives = [
        {
            "t": o["destroyed_time_s"],
            "owner": FACTION[o["team"]],
            "id": o["team_objective_id"],
            "cls": objective_class(o["team_objective_id"]),
        }
        for o in m["objectives"]
        if o.get("destroyed_time_s")
    ]
    mid = [
        {
            "t": x["destroyed_time_s"],
            "killed": FACTION[x["team_killed"]],
            "claimed": FACTION[x["team_claimed"]],
        }
        for x in m.get("mid_boss") or []
    ]
    return {
        "deaths": deaths,
        "objectives": objectives,
        "mid_boss": mid,
        "duration": m["duration_s"],
    }


TOP_STRIP = (320, 56, 1600, 216)  # `tools.scan --strips` top-bar crops (1 fps, JPEG q92)


def cached_frames(match_id: int):
    """(game time, full-size frame) for a dumped game: the cached feed crop (2 fps) and the
    scan's top-bar strip of the same whole second pasted into a black 1920x1080 frame."""
    d = cache_dir(match_id)
    idx = json.loads((d / "index.json").read_text())
    x0, y0, x1, y1 = idx["box"]
    top_dir = DATA_ROOT / "scans" / GAMES[match_id][0] / "top"
    tx0, ty0, tx1, ty1 = TOP_STRIP
    for fr in idx["frames"]:
        crop = cv2.imread(str(d / fr["file"]))
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[y0:y1, x0:x1] = crop
        top = top_dir / f"{np.floor(fr['video_time_s']):09.2f}.jpg"
        if top.exists():
            full[ty0:ty1, tx0:tx1] = cv2.imread(str(top))
        yield fr["game_time_s"], full


def game_heroes(match_id: int) -> dict[str, list[int]]:
    """{faction: hero ids} from the match payload: stands in for the draft/portrait reader
    (contract §6.1 `amber_heroes`/`sapphire_heroes`) when scoring with `--heroes`."""
    from dlns_live.tools.labels import load_match

    out: dict[str, list[int]] = {"amber": [], "sapphire": []}
    for p in load_match(match_id)["players"]:
        out[FACTION[p["team"]]].append(p["hero_id"])
    return out


def read_events(match_id: int, matcher="default", keep_entries: bool = False, heroes=None):
    from dlns_live.vision.killfeed import FeedTracker, read_killfeed

    tracker = FeedTracker(keep_entries=keep_entries)
    times = []
    for t, img in cached_frames(match_id):
        times.append(t)
        tracker.update(t, read_killfeed(img, None, matcher=matcher, heroes=heroes))
    return tracker.finish(), np.array(times)


def _observed(times: np.ndarray, t: float, window: tuple[float, float]) -> bool:
    return int(((times >= t + window[0]) & (times <= t + window[1])).sum()) >= 2


def match_kills(events, deaths) -> list[tuple[int, int]]:
    """Greedy pairing of detected kill events with API deaths inside `KILL_WINDOW`; cost
    prefers the same victim side and hero, then the smallest delay."""
    cands = []
    for i, ev in enumerate(events):
        for j, d in enumerate(deaths):
            dt = ev.first_seen - d["t"]
            if not KILL_WINDOW[0] <= dt <= KILL_WINDOW[1]:
                continue
            cost = abs(dt - 1.0)
            cost += 10 * (ev.victim_faction != d["victim_faction"])
            cost += 10 * (ev.killer_faction != (d["killer_faction"] or ev.killer_faction))
            vh = ev.victim_hero_id
            if vh is not None:
                cost += 3 * (vh != d["victim_hero"])
            cands.append((cost, i, j))
    cands.sort()
    used_i: set[int] = set()
    used_j: set[int] = set()
    pairs = []
    for _, i, j in cands:
        if i in used_i or j in used_j:
            continue
        used_i.add(i)
        used_j.add(j)
        pairs.append((i, j))
    return pairs


MIN_FRAMES = 2  # an event must be seen on this many sampled frames (2 fps) to count


def score(match_id: int, matcher="default", use_heroes: bool = False) -> dict:
    from dlns_live.vision.killfeed import HeroMatcher

    truth = api_truth(match_id)
    heroes = game_heroes(match_id) if use_heroes else None
    events, times = read_events(match_id, matcher, heroes=heroes)
    events = [ev for ev in events if ev.frames >= MIN_FRAMES]
    if isinstance(matcher, str):
        matcher = HeroMatcher.load_default()
    known = set(matcher.classes.tolist()) if matcher is not None else set()
    out: dict = {
        "match_id": match_id,
        "split": GAMES[match_id][2],
        "label_source": "api",
        "frames": len(times),
        "fps": DUMP_FPS,
        "min_frames": MIN_FRAMES,
        "hero_candidates": "api_game_heroes" if use_heroes else None,
        "hero_classes": sorted(int(k) for k in known),
    }
    # ---- mid boss
    mids = []
    for mb in truth["mid_boss"]:
        killed = [
            ev
            for ev in events
            if ev.kind == "mid_boss"
            and ev.detail == "killed"
            and MID_KILLED_WINDOW[0] <= ev.first_seen - mb["t"] <= MID_KILLED_WINDOW[1]
        ]
        claims = [
            ev
            for ev in events
            if ev.kind == "mid_boss"
            and ev.detail == "rejuv_claimed"
            and MID_CLAIM_WINDOW[0] <= ev.first_seen - mb["t"] <= MID_CLAIM_WINDOW[1]
        ]
        votes: dict[str, int] = {}
        for ev in claims:
            votes[ev.killer_faction] = votes.get(ev.killer_faction, 0) + 1
        claim_side = max(votes, key=votes.__getitem__) if votes else None
        mids.append(
            {
                "t": mb["t"],
                "api_killed": mb["killed"],
                "api_claimed": mb["claimed"],
                "observed": _observed(times, mb["t"], (0, 10)),
                "killed_line": bool(killed),
                "killed_side": killed[0].killer_faction if killed else None,
                "killed_delay_s": round(killed[0].first_seen - mb["t"], 1) if killed else None,
                "claim_lines": len(claims),
                "claim_votes": votes,
                "claim_side": claim_side,
                "claim_delay_s": round(claims[0].first_seen - mb["t"], 1) if claims else None,
            }
        )
    out["mid_boss"] = mids
    # ---- kills
    kills = [ev for ev in events if ev.kind == "kill"]
    deaths = truth["deaths"]
    pairs = match_kills(kills, deaths)
    observed = [j for j, d in enumerate(deaths) if _observed(times, d["t"], (0, 5))]
    paired_j = {j for _, j in pairs}
    rows = []
    for i, j in pairs:
        ev, d = kills[i], deaths[j]
        rows.append(
            {
                "t": d["t"],
                "delay": round(ev.first_seen - d["t"], 1),
                "victim_side_ok": ev.victim_faction == d["victim_faction"],
                "killer_side_ok": d["killer_faction"] is None
                or ev.killer_faction == d["killer_faction"],
                "victim_hero": [ev.victim_hero_id, d["victim_hero"]],
                "killer_hero": [ev.killer_hero_id, d["killer_hero"]],
            }
        )
    both_ok = sum(r["victim_side_ok"] and r["killer_side_ok"] for r in rows)
    vh = [r for r in rows if r["victim_hero"][0] is not None]
    kh = [r for r in rows if r["killer_hero"][0] is not None and r["killer_hero"][1] is not None]
    unmatched = [kills[i] for i in set(range(len(kills))) - {i for i, _ in pairs}]
    out["kills"] = {
        "api_deaths": len(deaths),
        "api_observed": len(observed),
        "detected": len(kills),
        "matched": len(pairs),
        "sides_correct": both_ok,
        "precision": round(len(pairs) / max(len(kills), 1), 4),
        "recall": round(len(pairs) / max(len(deaths), 1), 4),
        "recall_observed": round(len(paired_j & set(observed)) / max(len(observed), 1), 4),
        "victim_hero_read": len(vh),
        "victim_hero_correct": sum(r["victim_hero"][0] == r["victim_hero"][1] for r in vh),
        "killer_hero_read": len(kh),
        "killer_hero_correct": sum(r["killer_hero"][0] == r["killer_hero"][1] for r in kh),
        # Same, over deaths whose API hero is one the classifier was trained on.
        "victim_known_hero": sum(r["victim_hero"][1] in known for r in rows),
        "victim_known_read": sum(r["victim_hero"][1] in known for r in vh),
        "victim_known_correct": sum(
            r["victim_hero"][1] in known and r["victim_hero"][0] == r["victim_hero"][1] for r in vh
        ),
        "killer_known_hero": sum(r["killer_hero"][1] in known for r in rows),
        "killer_known_read": sum(r["killer_hero"][1] in known for r in kh),
        "killer_known_correct": sum(
            r["killer_hero"][1] in known and r["killer_hero"][0] == r["killer_hero"][1] for r in kh
        ),
        "delay_median": float(np.median([r["delay"] for r in rows])) if rows else None,
        "unmatched": [
            {"t": ev.first_seen, "killer": ev.killer_faction, "victim": ev.victim_faction}
            for ev in unmatched
        ],
        "missed_observed": [deaths[j]["t"] for j in observed if j not in paired_j],
    }
    # ---- objectives and other lines
    objs = [ev for ev in events if ev.kind == "objective" and ev.detail in ("guardian", "walker")]
    ot = truth["objectives"]
    hit = 0
    side_ok = 0
    for o in ot:
        near = [ev for ev in objs if -2 <= ev.first_seen - o["t"] <= 6]
        if near:
            hit += 1
            side_ok += near[0].victim_faction == o["owner"]
    out["objectives"] = {
        "api_destroyed": len(ot),
        "api_observed": sum(_observed(times, o["t"], (0, 5)) for o in ot),
        "detected_lines": len(objs),
        "api_with_line": hit,
        "owner_side_correct": side_ok,
    }
    # ---- revives: deaths the API leaves out because a Rejuvenator brought the hero back
    revives = [ev for ev in events if ev.detail == "revived"]

    def revive_after(t: float, faction: str | None) -> bool:
        return any(
            REVIVE_WINDOW[0] <= r.first_seen - t <= REVIVE_WINDOW[1] and r.killer_faction == faction
            for r in revives
        )

    engine_extras = []
    ev_path = DATA_ROOT / "scans" / ENGINE_EVAL[match_id]
    if ev_path.exists():
        eng = json.loads(ev_path.read_text())
        amber_screen = eng.get("amber_screen")
        for fp in (eng.get("deaths") or {}).get("false_positives", []):
            screen = fp["subject"].split(":")[1]
            faction = "amber" if screen == amber_screen else "sapphire"
            engine_extras.append(
                {
                    "t": fp["game_time_s"],
                    "faction": faction,
                    "revive_line": revive_after(fp["game_time_s"], faction),
                    "covered": _observed(times, fp["game_time_s"], REVIVE_WINDOW),
                }
            )
    out["revives"] = {
        "revive_lines": [(r.first_seen, r.killer_faction) for r in revives],
        "engine_extras": engine_extras,
        "unmatched_kills_then_revived": sum(
            revive_after(ev.first_seen, ev.victim_faction) for ev in unmatched
        ),
    }
    out["line_counts"] = {}
    for ev in events:
        k = f"{ev.kind}/{ev.detail}"
        out["line_counts"][k] = out["line_counts"].get(k, 0) + 1
    return out


AMBIGUOUS_S = 4  # another death of the same side this close makes a pairing unusable for labels
MAX_PER_CLASS = 120


def icon_samples(match_id: int) -> tuple[list[np.ndarray], list[int], list[int]]:
    """Icon crops labelled from the API (`label_source = api`): victim and killer icons
    of kill lines paired with exactly one API death, and victim icons of kill-shaped lines
    that pair with no death but sit on an objective destruction of the victim's side."""
    from dlns_live.vision.killfeed import icon_crop

    truth = api_truth(match_id)
    events, _ = read_events(match_id, None, keep_entries=True)  # no hero reading
    # Every two-panel line (kill or objective): the API decides which is which here.
    kills = [ev for ev in events if ev.victim_faction is not None]
    deaths = truth["deaths"]
    pairs = match_kills(kills, deaths)
    vecs: list[np.ndarray] = []
    labels: list[int] = []
    roles: list[int] = []

    todo: dict[float, list[tuple[int | None, int | None, object]]] = {}

    def add(ev, label_k: int | None, label_v: int | None) -> None:
        for t, e in ev.entries:
            todo.setdefault(t, []).append((label_k, label_v, e))

    paired_i = set()
    for i, j in pairs:
        ev, d = kills[i], deaths[j]
        paired_i.add(i)
        crowd = [
            x
            for k, x in enumerate(deaths)
            if k != j
            and x["victim_faction"] == d["victim_faction"]
            and abs(x["t"] - d["t"]) <= AMBIGUOUS_S
        ]
        near_obj = any(
            o["owner"] == ev.victim_faction and -2 <= ev.first_seen - o["t"] <= 6
            for o in truth["objectives"]
        )
        if crowd or near_obj or ev.victim_faction != d["victim_faction"]:
            continue
        add(ev, d["killer_hero"], d["victim_hero"])
    for i, ev in enumerate(kills):
        if i in paired_i:
            continue
        objs = [
            o
            for o in truth["objectives"]
            if o["owner"] == ev.victim_faction and -2 <= ev.first_seen - o["t"] <= 6
        ]
        if len(objs) == 1:
            add(ev, None, objs[0]["cls"])
    for t, img in cached_frames(match_id):
        for label_k, label_v, e in todo.get(t, []):
            for label, box, role in ((label_k, e.killer_icon, 0), (label_v, e.victim_icon, 1)):
                if label is None or box is None:
                    continue
                v = icon_crop(img, box)
                if v is not None:
                    vecs.append(v)
                    labels.append(label)
                    roles.append(role)
    return vecs, labels, roles


def fit_matcher(crops: list[np.ndarray], labels: list[int], c: float = 0.1):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    from dlns_live.vision.killfeed import HeroMatcher, icon_descriptor

    x = np.array([icon_descriptor(cr) for cr in crops])
    y = np.array(labels)
    scaler = StandardScaler().fit(x)
    scale = np.where(scaler.scale_ > 0, scaler.scale_, 1.0)
    lr = LogisticRegression(C=c, max_iter=3000).fit((x - scaler.mean_) / scale, y)
    return HeroMatcher(scaler.mean_, scale, lr.coef_, lr.intercept_, lr.classes_)


def train(match_ids: list[int], out: Path) -> dict:
    for m in match_ids:
        if GAMES[m][2] == "held_out":
            raise SystemExit(f"{m} is held out: never fit on it")
    crops, labels = [], []
    for m in match_ids:
        cr, lab, _roles = icon_samples(m)
        crops += cr
        labels += lab
    rng = np.random.default_rng(0)
    lab_a = np.array(labels)
    keep: list[int] = []
    for k in sorted(set(labels)):
        idx = np.flatnonzero(lab_a == k)
        if len(idx) > MAX_PER_CLASS:
            idx = rng.choice(idx, MAX_PER_CLASS, replace=False)
        keep.extend(idx.tolist())
    keep.sort()
    matcher = fit_matcher([crops[i] for i in keep], [labels[i] for i in keep])
    matcher.save(writable_path(out))
    return {
        "matches": match_ids,
        "samples": len(keep),
        "classes": sorted(int(c) for c in matcher.classes),
        "label_source": "api",
    }


def bench(match_id: int, n: int = 600) -> dict:
    """Per-frame latency of `read_killfeed` + `read_banner` on full 1920x1080 frames."""
    import time

    from dlns_live.vision.killfeed import read_banner, read_killfeed

    frames = []
    for i, (_t, img) in enumerate(cached_frames(match_id)):
        if i % 3 == 0:
            frames.append(img)
        if len(frames) >= n:
            break
    read_killfeed(frames[0])  # load the classifier
    ms, cpu, lines = [], [], 0
    for img in frames:
        t0, c0 = time.perf_counter(), time.process_time()
        lines += len(read_killfeed(img))
        read_banner(img)
        ms.append((time.perf_counter() - t0) * 1000)
        cpu.append((time.process_time() - c0) * 1000)
    a = np.array(ms)
    c = np.array(cpu)
    return {
        "cpu_median_ms": round(float(np.median(c)), 2),
        "cpu_p95_ms": round(float(np.percentile(c, 95)), 2),
        "frames": len(a),
        "lines_per_frame": round(lines / len(a), 2),
        "median_ms": round(float(np.median(a)), 2),
        "p95_ms": round(float(np.percentile(a, 95)), 2),
        "max_ms": round(float(a.max()), 2),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("--match", type=int, required=True)
    tr = sub.add_parser("train")
    tr.add_argument("--match", type=int, action="append", required=True)
    tr.add_argument("--out", required=True)
    sc = sub.add_parser("score")
    sc.add_argument("--match", type=int, required=True)
    sc.add_argument("--templates", default=None, help="hero classifier file (default: packaged)")
    sc.add_argument(
        "--heroes", action="store_true", help="restrict icons to the game's heroes (from API)"
    )
    sc.add_argument("--json", default=None)
    bn = sub.add_parser("bench")
    bn.add_argument("--match", type=int, required=True)
    bn.add_argument("--n", type=int, default=600)
    args = ap.parse_args(argv)
    if args.cmd == "bench":
        print(json.dumps(bench(args.match, args.n)))
    elif args.cmd == "dump":
        print(dump(args.match))
    elif args.cmd == "train":
        print(json.dumps(train(args.match, Path(args.out))))
    elif args.cmd == "score":
        from dlns_live.vision.killfeed import HeroMatcher

        matcher = HeroMatcher.load(args.templates) if args.templates else "default"
        res = score(args.match, matcher, args.heroes)
        print(json.dumps(res, indent=1))
        if args.json:
            writable_path(args.json).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()

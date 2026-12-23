"""Extract minimap crops from a VOD and evaluate the minimap reader against API truth.

Two steps, both offline once the video file exists:

    # 1. decode a stretch of video once (1 fps), keep the minimap crop of every in-game frame
    #    and read the clock / match ID by OCR every `--ocr-every` frames
    uv run python -m dlns_live.tools.eval_minimap extract data/footage/vod/kSoLtekXbKk.mp4 \
        --start 3850 --duration 1950 --out data/minimap/kSoLtekXbKk

    # 2. score the reader + tracker against `match_info.objectives` of the archive payload
    uv run python -m dlns_live.tools.eval_minimap eval --crops data/minimap/kSoLtekXbKk/map \
        --clock data/minimap/kSoLtekXbKk/clock.jsonl --match 112714806 \
        --video-range 3850 5800 --json data/minimap/eval_g2.json

`eval` needs the game clock of every crop. It comes from the sparse OCR samples: the offset
`video_time - clock` is constant between pauses, so each crop takes the offset that the clock
samples around it agree on (`game_time_fn`). Frames after the API match duration are dropped:
they are replays. Truth source is always the API payload (`api`); nothing is hand-labelled.
"""

from __future__ import annotations

import argparse
import gzip
import json
import statistics
import time
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import dashboard_archive_dir, writable_path
from dlns_live.vision.minimap import MinimapReader, StructureTracker

# team_objective_id -> key suffix (tier + lane as drawn on the minimap). Ids from the dashboard
# (`src/dlns/domain/objectives.py`); lane 1 = left, 3 = centre, 4 = right (`docs/labeling.md`).
# Shrine index 0/1 = TitanShieldGenerator1/2; which icon is which was measured
# (docs/readers/minimap.md).
OBJECTIVE_KEYS = {
    0: "patron",
    1: "guardian:left",
    3: "guardian:center",
    4: "guardian:right",
    5: "walker:left",
    7: "walker:center",
    8: "walker:right",
    10: "shrine:0",
    11: "shrine:1",
    12: "base_guardian:left",
    14: "base_guardian:center",
    15: "base_guardian:right",
}
SIDES = ("amber", "sapphire")  # index = API team
LABEL_SOURCE = "api"  # contract §5: every evaluation row says where its label came from


def load_truth(match_id: int) -> tuple[dict[str, int], int]:
    """`{structure key: destroyed_time_s (0 = never)}` and the match duration, from the API."""
    path = dashboard_archive_dir() / f"{match_id}.json.gz"
    with gzip.open(path) as fh:
        info = json.load(fh)["match_info"]
    truth = {}
    for o in info["objectives"]:
        suffix = OBJECTIVE_KEYS.get(o["team_objective_id"])
        if suffix is not None:
            truth[f"{SIDES[o['team']]}:{suffix}"] = int(o["destroyed_time_s"])
    return truth, int(info["duration_s"])


# ---------------------------------------------------------------------------- extract


def extract(args: argparse.Namespace) -> None:
    from dlns_live.video.source import FfmpegSource
    from dlns_live.vision.hud import bar_faction, is_in_game
    from dlns_live.vision.layout import PROFILES, crop
    from dlns_live.vision.parse import parse_clock, parse_match_id
    from dlns_live.vision.reader import VisionReader

    out = writable_path(args.out)  # refuses anything outside the project and its data
    layout = PROFILES[args.layout]
    reader = VisionReader()
    (out / "map").mkdir(parents=True, exist_ok=True)
    (out / "neg").mkdir(exist_ok=True)
    (out / "top").mkdir(exist_ok=True)
    source = FfmpegSource(args.video, fps=args.fps, start_s=args.start, duration_s=args.duration)
    started = time.time()
    n = kept = 0
    jpeg = [cv2.IMWRITE_JPEG_QUALITY, 92]
    with open(out / "clock.jsonl", "a", encoding="utf-8") as fh:
        for frame in source:
            stem = f"{frame.video_time_s:09.2f}"
            in_game = is_in_game(bar_faction(frame.image, layout))
            if in_game:
                kept += 1
                cv2.imwrite(
                    str(out / "map" / f"{stem}.jpg"), crop(frame.image, layout.minimap), jpeg
                )
                if n % args.top_every == 0:
                    cv2.imwrite(
                        str(out / "top" / f"{stem}.jpg"), frame.image[56:216, 320:1600], jpeg
                    )
                if n % args.ocr_every == 0:
                    crops = [crop(frame.image, layout.clock), crop(frame.image, layout.match_id)]
                    clock, mid = reader.read(crops, ["clock", "match_id"])
                    row = {
                        "video_time_s": frame.video_time_s,
                        "clock": parse_clock(clock.text),
                        "clock_conf": clock.confidence,
                        "match_id": parse_match_id(mid.text),
                    }
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
            elif n % args.neg_every == 0:
                # Negatives for `is_minimap_visible`: the same screen region outside a game.
                cv2.imwrite(
                    str(out / "neg" / f"{stem}.jpg"), crop(frame.image, layout.minimap), jpeg
                )
            n += 1
            if n % 300 == 0:
                rate = n / (time.time() - started)
                print(
                    f"{frame.video_time_s:8.0f}s frames={n} in_game={kept} {rate:.1f} f/s",
                    flush=True,
                )
    print(f"done frames={n} in_game={kept} seconds={time.time() - started:.0f}")


# ------------------------------------------------------------------------------- eval


def clock_samples(path: Path) -> list[tuple[float, int]]:
    """Confident `(video_time_s, clock_s)` samples from `clock.jsonl` or a scan's `obs.jsonl`."""
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            clock = row.get("clock")
            conf = row.get("clock_conf", 1.0)
            if isinstance(clock, dict):  # obs.jsonl from dlns_live.tools.scan
                clock, conf = clock.get("value"), clock.get("confidence", 0.0)
            if clock is not None and conf >= 0.5:
                out.append((float(row["video_time_s"]), int(clock)))
    return out


def game_time_fn(samples: list[tuple[float, int]], reach_s: float = 30.0):
    """Map a video time to the game clock.

    `video_time - clock` is constant while the game runs, so among the clock samples within
    `reach_s` the offset that most of them agree on (within 1.5 s) wins: OCR misreads and the
    unrelated clocks of replays after the game are outvoted. During a pause every sample has
    its own offset and the nearest one is used.
    """
    times = np.array([v for v, _ in samples])
    offsets = np.array([v - c for v, c in samples])

    def game_time(video_time_s: float) -> float:
        near = np.flatnonzero(np.abs(times - video_time_s) <= reach_s)
        if near.size == 0:
            near = np.array([int(np.argmin(np.abs(times - video_time_s)))])
        off = offsets[near]
        support = (np.abs(off[:, None] - off[None, :]) <= 1.5).sum(axis=1)
        best = near[support == support.max()]
        pick = best[int(np.argmin(np.abs(times[best] - video_time_s)))]
        agree = offsets[near][np.abs(off - offsets[pick]) <= 1.5]
        return video_time_s - float(np.median(agree))

    return game_time


def late_join_row(tracker: StructureTracker, truth: dict[str, int], join_t: float, t: float):
    """Loss counts of a tracker that joined at `join_t`, against the API counts at `t`."""
    names = {"guardian": "guardians", "walker": "walkers", "base_guardian": "base"}
    names["shrine"] = "base"
    api = dict.fromkeys(tracker.lost_counts(), 0)
    for key, destroyed in truth.items():
        side, tier = key.split(":")[:2]
        if tier in names and destroyed and destroyed <= t:
            api[f"{side}_{names[tier]}_lost"] += 1
    got = tracker.lost_counts()
    # A structure that falls while the late tracker is still settling is ordinary detection
    # latency, not a late-join error: such counts are reported as pending, not wrong.
    pending = set()
    for key, destroyed in truth.items():
        side, tier = key.split(":")[:2]
        if tier in names and join_t - 5 <= destroyed <= t:
            pending.add(f"{side}_{names[tier]}_lost")
    wrong = [k for k, v in got.items() if v is not None and v != api[k] and k not in pending]
    return {
        "label_source": LABEL_SOURCE,
        "join_s": join_t,
        "checked_s": t,
        "counts": got,
        "api_counts": api,
        "known": sum(v is not None for v in got.values()),
        "correct": sum(v is not None and v == api[k] for k, v in got.items()),
        "pending": sum(v is not None and v != api[k] and k in pending for k, v in got.items()),
        "wrong": len(wrong),
        "wrong_keys": wrong,
    }


def evaluate(args: argparse.Namespace) -> dict:
    truth, duration = load_truth(args.match)
    samples = clock_samples(Path(args.clock))
    files = sorted(Path(args.crops).glob("*.jpg"))
    if args.video_range:
        lo, hi = args.video_range
        files = [f for f in files if lo <= float(f.stem) <= hi]
        samples = [s for s in samples if lo <= s[0] <= hi]
    game_time = game_time_fn(samples)
    reader = MinimapReader.load_default()
    tracker = StructureTracker()
    # Late-join check: extra trackers that start watching at the given game times.
    joiners = {float(t): [StructureTracker(), None] for t in (args.join_at or [])}

    events: dict[str, tuple[float, float]] = {}
    confusion = {}  # tier -> counts
    latency = []
    frames = visible = 0
    for f in files:
        image = cv2.imread(str(f))
        t = game_time(float(f.stem))
        if t < 0:
            continue
        if t > duration:
            break  # later "in-game" frames are replays and highlights, not this game
        frames += 1
        t0 = time.perf_counter()
        obs = reader.read(image)
        latency.append(time.perf_counter() - t0)
        visible += reader.is_minimap_visible(image)
        reader.commit()  # frames here are the game's own (clock-mapped, before its end)
        for ev in tracker.update(t, obs):
            events[ev.key] = (ev.time_s, ev.declared_s)
        for join_t, slot in joiners.items():
            if t < join_t or slot[1] is not None:
                continue
            slot[0].update(t, obs)
            if t >= join_t + args.join_settle:
                slot[1] = late_join_row(slot[0], truth, join_t, t)
        for o in obs:
            if o.key not in truth:
                continue
            destroyed = truth[o.key]
            # Frames within +-margin of the destruction are ambiguous at 1 fps: skip them.
            if destroyed and abs(t - destroyed) <= args.margin:
                continue
            actual = not (destroyed and t > destroyed)
            tier = o.key.split(":")[1]
            c = confusion.setdefault(
                tier, dict.fromkeys(("tp", "fn", "fp", "tn", "p_none", "a_none"), 0)
            )
            if o.present is None:
                c["p_none" if actual else "a_none"] += 1
            elif actual:
                c["tp" if o.present else "fn"] += 1
            else:
                c["tn" if not o.present else "fp"] += 1

    per_tier: dict[str, dict] = {}
    rows = []
    for key, destroyed in sorted(truth.items()):
        tier = key.split(":")[1]
        s = per_tier.setdefault(
            tier,
            {
                "label_source": LABEL_SOURCE,
                "destroyed": 0,
                "detected": 0,
                "false": 0,
                "errors": [],
                "declared_errors": [],
            },
        )
        detected, declared = events.get(key, (None, None))
        # A destruction in the last seconds cannot be seen: the minimap leaves with the game.
        if destroyed:
            s["destroyed"] += 1
            if detected is not None and detected >= destroyed - args.early:
                s["detected"] += 1
                s["errors"].append(detected - destroyed)
                s["declared_errors"].append(declared - destroyed)
            elif detected is not None:
                s["false"] += 1  # declared well before the API time
        elif detected is not None:
            s["false"] += 1
        rows.append(
            {
                "key": key,
                "label_source": LABEL_SOURCE,
                "api_destroyed_s": destroyed,
                "detected_s": detected,  # first frame of the absence (retrospective)
                "declared_s": declared,  # when the tracker emitted the event (live)
            }
        )
    for tier, s in per_tier.items():
        e = sorted(s["errors"])
        s["median_error_s"] = statistics.median(e) if e else None
        s["p90_error_s"] = float(np.percentile(e, 90)) if e else None
        d = sorted(s["declared_errors"])
        s["median_declared_error_s"] = statistics.median(d) if d else None
        s["p90_declared_error_s"] = float(np.percentile(d, 90)) if d else None
        s["max_declared_error_s"] = d[-1] if d else None
        c = confusion.get(tier, {})
        decided = c.get("tp", 0) + c.get("fn", 0) + c.get("fp", 0) + c.get("tn", 0)
        total = decided + c.get("p_none", 0) + c.get("a_none", 0)
        s["frames"] = c
        s["frame_accuracy_decided"] = (
            (c.get("tp", 0) + c.get("tn", 0)) / decided if decided else None
        )
        s["frame_abstain_rate"] = (total - decided) / total if total else None
    lat = sorted(latency)
    result = {
        "match_id": args.match,
        "truth": LABEL_SOURCE,
        "label_source": LABEL_SOURCE,
        "late_join": [slot[1] for slot in joiners.values() if slot[1] is not None],
        "frames": frames,
        "visible_frames": visible,
        "latency_ms": {
            "median": 1000 * statistics.median(lat) if lat else None,
            "p99": 1000 * lat[int(0.99 * (len(lat) - 1))] if lat else None,
        },
        "tracker": tracker.params(),
        "per_tier": per_tier,
        "structures": rows,
    }
    return result


def print_report(result: dict) -> None:
    lat = result["latency_ms"]
    print(
        f"match {result['match_id']} truth=api frames={result['frames']} "
        f"visible={result['visible_frames']} "
        f"read() median={lat['median']:.2f} ms p99={lat['p99']:.2f} ms"
    )
    for tier, s in result["per_tier"].items():
        acc = s["frame_accuracy_decided"]
        print(
            f"  {tier:14s} [{s['label_source']}] destroyed n={s['destroyed']} "
            f"detected={s['detected']} false={s['false']} "
            f"first-absence err median={s['median_error_s']} p90={s['p90_error_s']} | "
            f"declared err median={s['median_declared_error_s']} "
            f"p90={s['p90_declared_error_s']} max={s['max_declared_error_s']} | "
            f"frame acc={'-' if acc is None else f'{acc:.4f}'} "
            f"abstain={s['frame_abstain_rate']:.3f} {s['frames']}"
        )
    for row in result["structures"]:
        if row["api_destroyed_s"] or row["detected_s"] is not None:
            print(
                f"    {row['key']:30s} api={row['api_destroyed_s']:5d} "
                f"first_absence={row['detected_s']} declared={row['declared_s']}"
            )
    for row in result["late_join"]:
        print(
            f"  late join at {row['join_s']:.0f} s, checked at {row['checked_s']:.0f} s: "
            f"known {row['known']}/6 correct {row['correct']} pending {row['pending']} "
            f"wrong {row['wrong']} {row['wrong_keys']}"
        )


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("extract")
    ex.add_argument("video")
    ex.add_argument("--out", required=True)
    ex.add_argument("--start", type=float, default=0.0)
    ex.add_argument("--duration", type=float, default=None)
    ex.add_argument("--fps", type=float, default=1.0)
    ex.add_argument("--layout", default="dlns_2026")
    ex.add_argument("--ocr-every", type=int, default=10)
    ex.add_argument("--neg-every", type=int, default=20)
    ex.add_argument("--top-every", type=int, default=5)
    ev = sub.add_parser("eval")
    ev.add_argument("--crops", required=True)
    ev.add_argument("--clock", required=True, help="clock.jsonl (extract) or obs.jsonl (scan)")
    ev.add_argument("--match", type=int, required=True)
    ev.add_argument("--video-range", type=float, nargs=2, default=None)
    ev.add_argument(
        "--margin", type=float, default=3.0, help="s around a destruction left unscored"
    )
    ev.add_argument("--early", type=float, default=5.0, help="tolerated early detection, s")
    ev.add_argument("--json", default=None)
    ev.add_argument("--join-at", type=float, nargs="*", help="game times of late-join checks")
    ev.add_argument("--join-settle", type=float, default=60.0, help="s watched before checking")
    args = ap.parse_args(argv)
    if args.cmd == "extract":
        extract(args)
        return
    json_path = writable_path(args.json) if args.json else None  # refuse before any work
    result = evaluate(args)
    print_report(result)
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()

"""Draft reader: build exemplars from a development broadcast and score a recording.

Truth is the league registry's `drafts.csv` (picks and bans per match, from the league's
own draft records; `label_source = registry`).

    # cut exemplar crops from full-draft frames of the development recording
    uv run python -m dlns_live.tools.eval_draft harvest data/footage/vod/kSoLtekXbKk.mp4 \\
        --at 880:112691800 --at 3670:112714806
    # score every N seconds of a stretch against one match's draft
    uv run python -m dlns_live.tools.eval_draft eval data/footage/vod/qp0mpcj7qYs.mp4 \\
        --start 0 --end 1011 --match 109111762 --game-start 1011 --out ...json
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import dashboard_registry_dir, writable_path
from dlns_live.vision import draft as D


def grab(video: str, t: float) -> np.ndarray | None:
    """One 1920x1080 frame at `t` seconds (fast keyframe seek, then exact)."""
    from dlns_live.video.source import ffmpeg_exe

    vf = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2"
    cmd = [
        ffmpeg_exe(), "-loglevel", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", video,
        "-frames:v", "1", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]  # fmt: skip
    raw = subprocess.run(cmd, capture_output=True, check=False).stdout
    n = 1920 * 1080 * 3
    return np.frombuffer(raw[:n], np.uint8).reshape(1080, 1920, 3) if len(raw) >= n else None


def grab_many(video: str, times: list[float], workers: int = 8) -> list[np.ndarray | None]:
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda t: grab(video, t), times))


def truth(match_id: int, registry: Path | None = None) -> dict:
    """{"picks": {faction: [ids]}, "bans": {faction: [ids]}} from drafts.csv."""
    out: dict = {"picks": {"amber": [], "sapphire": []}, "bans": {"amber": [], "sapphire": []}}
    path = (registry or dashboard_registry_dir()) / "drafts.csv"
    with open(path) as fh:
        for row in csv.DictReader(fh):
            if int(row["match_id"]) == match_id:
                out["picks" if row["kind"] == "pick" else "bans"][row["side"]].append(
                    int(row["hero_id"])
                )
    if not any(out["picks"].values()):
        raise SystemExit(f"match {match_id} has no draft in {path}")
    return out


def prior_pool(match_id: int, registry: Path | None = None) -> list[int]:
    """Heroes drafted in league matches before `match_id` (match IDs grow with time): the
    hero pool a live reader could know of, without the evaluated match's own draft."""
    path = (registry or dashboard_registry_dir()) / "drafts.csv"
    with open(path) as fh:
        return sorted(
            {int(r["hero_id"]) for r in csv.DictReader(fh) if int(r["match_id"]) < match_id}
        )


def _restricted(rows: list[dict[int, float] | None], allowed: list[int]) -> list[int | None]:
    from scipy.optimize import linear_sum_assignment

    idx = [i for i, r in enumerate(rows) if r is not None]
    out: list[int | None] = [None] * len(rows)
    if not idx or not allowed:
        return out
    cost = np.array([[-(rows[i] or {}).get(h, -1.0) for h in allowed] for i in idx])
    r, c = linear_sum_assignment(cost)
    for ri, ci in zip(r, c, strict=True):
        out[idx[ri]] = allowed[ci]
    return out


def harvest(video: str, at: list[tuple[float, int]], out: Path, montage: Path | None) -> None:
    """Label every card of full-draft frames with the registry draft (the side's heroes are
    known; which card is which is decided by asset matching restricted to them) and store
    the crops as exemplars. A montage is written for checking the labels by eye."""
    matcher = D.default_matcher(exemplars=False)
    geo = D.DLNS_2026_DRAFT
    ex: dict[str, list[tuple[int, np.ndarray]]] = {"pick": [], "ban": []}
    tiles = []
    for t, match_id in at:
        image = grab(video, t)
        if image is None or D.panel_present(image, geo) < 0.5:
            raise SystemExit(f"no draft panel at {t}s")
        tr = truth(match_id)
        state = D.read_draft(image, "dlns_2026", matcher=matcher)
        assert state is not None
        fos = state.faction_of_screen
        if None in fos.values():
            raise SystemExit(f"factions of the panels are not shown at {t}s")
        for s in D.SCREENS:
            f = fos[s]
            for kind, boxes in (
                (
                    "pick",
                    [(x, geo.pick_y[0], x + geo.pick_w, geo.pick_y[1]) for x in geo.pick_x[s]],
                ),
                ("ban", list(geo.ban_boxes[s])),
            ):
                crops = [D._crop(image, b) for b in boxes]
                rows = [matcher.scores(c, kind) for c in crops]
                heroes = _restricted(rows, tr["picks" if kind == "pick" else "bans"][f])
                for c, h, row in zip(crops, heroes, rows, strict=True):
                    if h is None:
                        continue
                    ex[kind].append((h, D.exemplar_from_crop(c)))
                    tile = cv2.resize(c, (125, 185))
                    cv2.putText(tile, f"{h}", (4, 20), 0, 0.7, (0, 255, 255), 2)
                    cv2.putText(tile, f"{row[h]:.2f}", (4, 180), 0, 0.5, (0, 255, 255), 1)
                    tiles.append(tile)
                    print(f"t={t} {s} {f} {kind} hero={h} asset_score={row[h]:.3f}")
    D.save_exemplars(writable_path(out), ex)
    print(f"saved {len(ex['pick'])} pick and {len(ex['ban'])} ban exemplars to {out}")
    if montage is not None and tiles:
        cols = 8
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        grid = np.vstack([np.hstack(tiles[i : i + cols]) for i in range(0, len(tiles), cols)])
        cv2.imwrite(str(writable_path(montage)), grid)


def score_state(state: D.DraftState, tr: dict) -> dict:
    """Per-faction multiset agreement with the registry draft (on-screen order is not pick
    order, so a hero counts as right when it is in the right faction's list)."""
    res: dict = {}
    for kind, key in (("picks", "picks"), ("bans", "bans")):
        ok = n = 0
        screen_ok = 0
        for f in D.FACTIONS:
            want = list(tr[key][f])
            got = list(getattr(state, kind).get(f, []))
            n += len(want)
            for h in got:
                if h is not None and h in want:
                    want.remove(h)
                    ok += 1
        # ignoring factions: are the heroes on screen the draft's heroes at all
        allw = [h for f in D.FACTIONS for h in tr[key][f]]
        screen = getattr(state, f"screen_{kind}")
        for s in D.SCREENS:
            for h in screen.get(s, []):
                if h is not None and h in allw:
                    allw.remove(h)
                    screen_ok += 1
        res[kind] = {"correct": ok, "of": n, "correct_ignoring_faction": screen_ok}
    return res


def evaluate(
    video: str,
    start: float,
    end: float,
    step: float,
    match_id: int,
    game_start: float | None,
    pool: str = "all",
    exemplars: bool = True,
) -> dict:
    tr = truth(match_id)
    hero_ids = prior_pool(match_id) if pool == "registry" else None
    matcher = D.HeroMatcher.from_dir(
        D.default_card_dir(), hero_ids, D.EXEMPLAR_PATH if exemplars else None
    )
    times = list(np.arange(start, end, step))
    rows = []
    lat = []
    per_hero: dict[str, list[int]] = {}
    for i in range(0, len(times), 32):
        chunk = times[i : i + 32]
        for t, image in zip(chunk, grab_many(video, chunk), strict=True):
            if image is None:
                continue
            t0 = time.perf_counter()
            state = D.read_draft(image, "dlns_2026", matcher=matcher)
            lat.append(time.perf_counter() - t0)
            if state is None:
                rows.append({"t": float(t), "shown": False})
                continue
            sc = score_state(state, tr)
            filled = sum(h is not None for s in D.SCREENS for h in state.screen_picks[s])
            filled += sum(h is not None for s in D.SCREENS for h in state.screen_bans[s])
            rows.append(
                {
                    "t": float(t),
                    "shown": True,
                    "filled": filled,
                    "complete": state.complete,
                    "factions": state.faction_of_screen,
                    "confidence": state.confidence,
                    "score": sc,
                    "picks": state.picks,
                    "bans": state.bans,
                    "screen_picks": state.screen_picks,
                    "screen_bans": state.screen_bans,
                }
            )
    shown = [r for r in rows if r["shown"]]
    full = [r for r in shown if r["complete"] and None not in r["factions"].values()]
    perfect = [
        r for r in full
        if r["score"]["picks"]["correct"] == 12 and r["score"]["bans"]["correct"] == 4
    ]  # fmt: skip
    last = full[-1] if full else None
    if last is not None:
        for f in D.FACTIONS:
            for kind in ("picks", "bans"):
                got = list(last[kind].get(f, []))
                for h in tr[kind][f]:
                    hit = h in got
                    if hit:
                        got.remove(h)
                    per_hero.setdefault(str(h), []).append(int(hit))
    summary = {
        "match_id": match_id,
        "pool": pool,
        "exemplars": exemplars,
        "label_source": "registry (drafts.csv)",
        "frames": len(rows),
        "frames_panel_shown": len(shown),
        "frames_complete_with_factions": len(full),
        "frames_all_16_correct": len(perfect),
        "first_shown_s": shown[0]["t"] if shown else None,
        "first_complete_s": full[0]["t"] if full else None,
        "first_all_correct_s": perfect[0]["t"] if perfect else None,
        "game_start_s": game_start,
        "last_complete": None if last is None else {"t": last["t"], **last["score"]},
        "mean_over_complete_frames": None
        if not full
        else {
            k: round(
                float(np.mean([r["score"][k]["correct"] / r["score"][k]["of"] for r in full])), 4
            )
            for k in ("picks", "bans")
        },
        "per_hero_last_complete": per_hero,
        "latency_ms": {
            "median": round(1000 * float(np.median(lat)), 1) if lat else None,
            "p90": round(1000 * float(np.percentile(lat, 90)), 1) if lat else None,
            "median_panel_shown": round(
                1000 * float(np.median([x for x, r in zip(lat, rows, strict=True) if r["shown"]])),
                1,
            )
            if shown
            else None,
        },
    }
    if game_start is not None and full:
        summary["full_draft_lead_s"] = round(game_start - full[0]["t"], 1)
    if game_start is not None and perfect:
        summary["all_correct_lead_s"] = round(game_start - perfect[0]["t"], 1)
    return {"summary": summary, "rows": rows}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("harvest")
    h.add_argument("video")
    h.add_argument("--at", action="append", required=True, help="seconds:match_id")
    h.add_argument("--out", default=str(D.EXEMPLAR_PATH))
    h.add_argument("--montage", default=None)
    e = sub.add_parser("eval")
    e.add_argument("video")
    e.add_argument("--start", type=float, required=True)
    e.add_argument("--end", type=float, required=True)
    e.add_argument("--step", type=float, default=5.0)
    e.add_argument("--match", type=int, required=True)
    e.add_argument("--game-start", type=float, default=None)
    e.add_argument("--out", default=None)
    e.add_argument("--pool", choices=["all", "registry"], default="all")
    e.add_argument("--no-exemplars", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "harvest":
        at = [(float(a.split(":")[0]), int(a.split(":")[1])) for a in args.at]
        harvest(args.video, at, Path(args.out), Path(args.montage) if args.montage else None)
        return
    res = evaluate(
        args.video, args.start, args.end, args.step, args.match, args.game_start,
        pool=args.pool, exemplars=not args.no_exemplars,
    )  # fmt: skip
    print(json.dumps(res["summary"], indent=1))
    if args.out:
        writable_path(args.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()

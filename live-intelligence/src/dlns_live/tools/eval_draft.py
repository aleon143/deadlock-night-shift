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
    with open(path, encoding="utf-8") as fh:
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
    with open(path, encoding="utf-8") as fh:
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


def _hits(got: list[int | None], want: list[int]) -> tuple[int, list[int]]:
    """Multiset hits and the wanted heroes that were found."""
    want = list(want)
    found = []
    for h in got:
        if h is not None and h in want:
            want.remove(h)
            found.append(h)
    return len(found), found


def score_state(state: D.DraftState, tr: dict) -> dict:
    """Agreement with the registry draft; on-screen order is not pick order, so a hero
    counts when it is in the right side's list.

    `reader`: with the factions the reader decided (no faction, no credit).
    `oracle`: screens mapped to factions by the better of the two assignments, i.e. what
    an engine gets when it maps panels to teams by name through the registry."""
    out: dict = {"reader": {}, "oracle": {}}
    for kind in ("picks", "bans"):
        ok = sum(_hits(getattr(state, kind).get(f, []), tr[kind][f])[0] for f in D.FACTIONS)
        out["reader"][kind] = ok
    best = None
    for left in D.FACTIONS:
        right = "sapphire" if left == "amber" else "amber"
        m = {"left": left, "right": right}
        sc = {
            kind: sum(
                _hits(getattr(state, f"screen_{kind}")[s], tr[kind][m[s]])[0] for s in D.SCREENS
            )
            for kind in ("picks", "bans")
        }
        if best is None or sc["picks"] + sc["bans"] > best[0]["picks"] + best[0]["bans"]:
            best = (sc, m)
    assert best is not None
    out["oracle"] = {**best[0], "left_is": best[1]["left"]}
    out["of"] = {k: sum(len(tr[k][f]) for f in D.FACTIONS) for k in ("picks", "bans")}
    return out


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
    rows: list[dict] = []
    lat, lat_shown = [], []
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
            lat_shown.append(lat[-1])
            filled = sum(h is not None for s in D.SCREENS for h in state.screen_picks[s])
            filled += sum(h is not None for s in D.SCREENS for h in state.screen_bans[s])
            rows.append(
                {
                    "t": float(t),
                    "shown": True,
                    "filled": filled,
                    "factions": state.faction_of_screen,
                    "confidence": state.confidence,
                    "score": score_state(state, tr),
                    "screen_picks": state.screen_picks,
                    "screen_bans": state.screen_bans,
                }
            )
    shown = [r for r in rows if r["shown"]]
    with_cards = [r for r in shown if r["filled"] > 0]

    def all_right(r, mode):
        return (r["score"][mode]["picks"], r["score"][mode]["bans"]) == (12, 4)

    last = with_cards[-1] if with_cards else None
    per_hero: dict[str, list[int]] = {}
    if last is not None:
        m = {"left": last["score"]["oracle"]["left_is"]}
        m["right"] = "sapphire" if m["left"] == "amber" else "amber"
        for s in D.SCREENS:
            for kind in ("picks", "bans"):
                _, found = _hits(last[f"screen_{kind}"][s], tr[kind][m[s]])
                for h in tr[kind][m[s]]:
                    hit = h in found
                    if hit:
                        found.remove(h)
                    per_hero.setdefault(str(h), []).append(int(hit))

    def first(pred):
        hit = [r["t"] for r in with_cards if pred(r)]
        return hit[0] if hit else None

    summary: dict = {
        "match_id": match_id,
        "pool": pool,
        "exemplars": exemplars,
        "label_source": "registry",  # drafts.csv, contracts §5, D26
        "frames": len(rows),
        "frames_panel_shown": len(shown),
        "frames_with_cards": len(with_cards),
        "frames_16_filled": sum(r["filled"] == 16 for r in with_cards),
        "frames_factions_read": sum(None not in r["factions"].values() for r in with_cards),
        "first_shown_s": shown[0]["t"] if shown else None,
        "first_16_filled_s": first(lambda r: r["filled"] == 16),
        "first_all_correct_oracle_s": first(lambda r: all_right(r, "oracle")),
        "first_all_correct_reader_s": first(lambda r: all_right(r, "reader")),
        "first_factions_read_s": first(lambda r: None not in r["factions"].values()),
        "game_start_s": game_start,
        "last_frame": None
        if last is None
        else {
            "t": last["t"],
            "filled": last["filled"],
            "factions": last["factions"],
            **last["score"],
        },
        "per_hero_last_frame_oracle": per_hero,
        "latency_ms": {
            "median_all": round(1000 * float(np.median(lat)), 1) if lat else None,
            "median_panel_shown": round(1000 * float(np.median(lat_shown)), 1)
            if lat_shown
            else None,
            "p90_panel_shown": round(1000 * float(np.percentile(lat_shown, 90)), 1)
            if lat_shown
            else None,
        },
    }
    if game_start is not None:
        for key in (
            "first_16_filled_s",
            "first_all_correct_oracle_s",
            "first_all_correct_reader_s",
        ):
            if summary[key] is not None:
                summary[key.replace("first_", "lead_").replace("_s", "") + "_s"] = round(
                    game_start - summary[key], 1
                )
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

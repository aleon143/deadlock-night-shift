"""Scene classifier: extract features from a recording, train on the development recording,
score on the held-out one.

    # features every 2 s (and contact-sheet thumbnails every 30 s for labelling by eye)
    uv run python -m dlns_live.tools.eval_scene extract data/footage/vod/kSoLtekXbKk.mp4
    # train on the development recording's labels, write vision/scene_model.json
    uv run python -m dlns_live.tools.eval_scene train kSoLtekXbKk
    # confusion matrices on a recording (weak labels from the cached scan, manual labels)
    uv run python -m dlns_live.tools.eval_scene eval qp0mpcj7qYs --scan vod2_hybrid

Label sources, kept apart in every report:
- `weak`: the engine run over the cached per-second scan. Its phase gives in_game (live,
  paused) and replay (clock rules); a frame without the HUD gets no weak label beyond
  "not in game". Weak in_game comes from the soul-bar colours, which are also a feature,
  so weak in_game agreement is close to circular.
- `manual`: frames looked at by eye on contact sheets (`tests/scene/labels/<stem>.csv`).
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import DATA_ROOT, writable_path
from dlns_live.tools.eval_draft import grab_many
from dlns_live.vision import scene as S

LABEL_DIR = Path(__file__).resolve().parents[3] / "tests" / "scene" / "labels"


def scene_dir(stem: str) -> Path:
    return DATA_ROOT / "scene" / stem


def extract(video: str, step: float, thumb_every: float, start: float, end: float | None):
    from dlns_live.video.source import ffmpeg_exe  # noqa: F401  (fail early without ffmpeg)

    stem = Path(video).stem
    out = writable_path(scene_dir(stem))
    (out / "thumbs").mkdir(parents=True, exist_ok=True)
    if end is None:
        import subprocess

        from dlns_live.video.source import ffmpeg_exe as fx

        probe = subprocess.run([fx(), "-i", video], capture_output=True, text=True).stderr
        hms = probe.split("Duration: ")[1].split(",")[0]
        h, m, s = hms.split(":")
        end = int(h) * 3600 + int(m) * 60 + float(s) - 1
    times = list(np.arange(start, end, step))
    xs, ts, lat = [], [], []
    for i in range(0, len(times), 64):
        chunk = times[i : i + 64]
        for t, image in zip(chunk, grab_many(video, chunk), strict=True):
            if image is None:
                continue
            t0 = time.perf_counter()
            xs.append(S.features(image))
            lat.append(time.perf_counter() - t0)
            ts.append(float(t))
            if abs(t / thumb_every - round(t / thumb_every)) < 1e-6:
                cv2.imwrite(
                    str(out / "thumbs" / f"{t:07.1f}.jpg"),
                    cv2.resize(image, (480, 270), interpolation=cv2.INTER_AREA),
                    [cv2.IMWRITE_JPEG_QUALITY, 80],
                )
        print(f"{chunk[-1]:.0f}s  frames={len(ts)}", flush=True)
    np.savez_compressed(out / "feats.npz", t=np.array(ts), x=np.stack(xs))
    print(f"features: median {1000 * np.median(lat):.1f} ms per frame")


def contact_sheets(stem: str, per_sheet: int = 60) -> None:
    """Numbered sheets of the thumbnails, for labelling by eye."""
    d = scene_dir(stem)
    files = sorted((d / "thumbs").glob("*.jpg"))
    for k in range(0, len(files), per_sheet):
        tiles = []
        for f in files[k : k + per_sheet]:
            im = cv2.resize(cv2.imread(str(f)), (320, 180))
            cv2.putText(im, f.stem, (4, 22), 0, 0.7, (0, 255, 255), 2)
            tiles.append(im)
        while len(tiles) % 6:
            tiles.append(np.zeros_like(tiles[0]))
        grid = np.vstack([np.hstack(tiles[i : i + 6]) for i in range(0, len(tiles), 6)])
        cv2.imwrite(str(writable_path(d / f"sheet_{k // per_sheet:02d}.jpg")), grid)


def read_manual(stem: str) -> dict[float, str]:
    """Manual labels: rows `t,label` (point labels) or `start,end,label` (spans, both ends
    looked at; only used for training)."""
    path = LABEL_DIR / f"{stem}.csv"
    out: dict[float, str] = {}
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[float(row["t"])] = row["label"]
    return out


def read_spans(stem: str) -> list[tuple[float, float, str]]:
    path = LABEL_DIR / f"{stem}_spans.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        return [(float(r["start"]), float(r["end"]), r["label"]) for r in csv.DictReader(fh)]


def weak_labels(scans: list[str]) -> dict[float, str]:
    """Engine phase per scanned second: in_game (live, paused, pending) or replay; frames
    without the HUD are `not_in_game`."""
    from dlns_live.engine.engine import Engine
    from dlns_live.tools import scanio
    from dlns_live.vision.hud import observation_from_dict

    engine = Engine("scene-weak", None)
    out: dict[float, str] = {}
    for name in scans:
        folder = DATA_ROOT / "scans" / name
        rows = scanio.observations(folder, enriched=scanio.enrichment_is_current(folder))
        for row in rows:
            tick = engine.process(observation_from_dict(row))
            t = float(row["video_time_s"])
            if not row["in_game"]:
                out[t] = "not_in_game"
            elif tick.phase == "replay":
                out[t] = "replay"
            else:
                out[t] = "in_game"
    return out


def _nearest(times: np.ndarray, labels: dict[float, str], tol: float = 0.6):
    """Label of each feature time from a label dict keyed by time (within `tol` s)."""
    if not labels:
        return [None] * len(times)
    keys = np.array(sorted(labels))
    vals = [labels[k] for k in keys]
    idx = np.clip(np.searchsorted(keys, times), 1, len(keys) - 1)
    out = []
    for t, i in zip(times, idx, strict=True):
        j = i if abs(keys[i] - t) < abs(keys[i - 1] - t) else i - 1
        out.append(vals[j] if abs(keys[j] - t) <= tol else None)
    return out


def training_labels(
    t: np.ndarray, spans: list[tuple[float, float, str]], weak: list[str | None]
) -> tuple[list[str | None], list[str | None]]:
    """Label and provenance of each feature time: the manual span's label (`manual`), except
    in_game seconds the engine's clock rules call a replay, which become `replay` with
    provenance `weak` (engine-derived, never manual)."""
    labels: list[str | None] = []
    sources: list[str | None] = []
    for ti, w in zip(t, weak, strict=True):
        lab = None
        for a, b, lbl in spans:
            if a <= ti <= b:
                lab = lbl
                break
        src = "manual" if lab is not None else None
        if lab == "in_game" and w == "replay":
            lab, src = "replay", "weak"
        labels.append(lab)
        sources.append(src)
    return labels, sources


def train_report(pred: list[str], truth: np.ndarray, sources: np.ndarray) -> dict:
    """Training fit, one entry per label source; never one number over mixed sources
    (contract §5)."""
    out = {}
    for src in ("manual", "weak"):
        sel = sources == src
        if not sel.any():
            continue
        p = np.array(pred)[sel]
        y = truth[sel]
        out[src] = {
            "frames": {lbl: int((y == lbl).sum()) for lbl in S.LABELS if (y == lbl).any()},
            "train_accuracy": round(float(np.mean(p == y)), 4),
        }
    return out


def train(stem: str, scans: list[str], c: float, out: Path) -> dict:
    """Fit on the development recording. Labels are the manual spans (looked at by eye at
    both ends and every 30 s between; `skip` spans, such as a rerun that looks live, are
    left out). Inside in_game spans, seconds the engine's clock rules call a replay are
    labelled replay (the production's instant replays; provenance `weak`)."""
    from sklearn.linear_model import LogisticRegression

    z = np.load(scene_dir(stem) / "feats.npz")
    t, x = z["t"], z["x"]
    spans = read_spans(stem)
    weak = _nearest(t, weak_labels(scans)) if scans else [None] * len(t)
    y, src = training_labels(t, spans, weak)
    keep = [i for i, v in enumerate(y) if v in S.LABELS]
    xk, yk = x[keep], np.array([y[i] for i in keep])
    sk = np.array([src[i] for i in keep])
    mean, scale = xk.mean(0), xk.std(0) + 1e-3
    clf = LogisticRegression(C=c, max_iter=5000, class_weight="balanced")
    clf.fit((xk - mean) / scale, yk)
    coef = np.zeros((len(S.LABELS), x.shape[1]), dtype=np.float32)
    inter = np.full(len(S.LABELS), -30.0, dtype=np.float32)  # absent classes never win
    for k, lbl in enumerate(clf.classes_):
        coef[S.LABELS.index(lbl)] = clf.coef_[k]
        inter[S.LABELS.index(lbl)] = clf.intercept_[k]
    model = S.SceneModel(mean, scale, coef, inter)
    model.save(writable_path(out))
    pred = [model.labels[i] for i in model.proba(xk).argmax(1)]
    report = {"C": c, "by_label_source": train_report(pred, yk, sk)}
    print(json.dumps(report))
    return report


def confusion(truth: list[str], pred: list[str], rows: list[str], cols: list[str]) -> dict:
    m = {r: {c: 0 for c in cols} for r in rows}
    for a, b in zip(truth, pred, strict=True):
        if a in m:
            m[a][b] += 1
    return m


def evaluate(stem: str, scans: list[str], model_path: Path) -> dict:
    model = S.SceneModel.load(model_path)
    z = np.load(scene_dir(stem) / "feats.npz")
    t, x = z["t"], z["x"]
    p = model.proba(x)
    pred = [S.decide(pi, float(xi[-1]), model.labels)[0] for pi, xi in zip(p, x, strict=True)]
    res: dict = {"recording": stem, "frames": len(t)}
    manual = read_manual(stem)
    if manual:
        mt = _nearest(t, manual, tol=1.1)
        pairs = [(a, b) for a, b in zip(mt, pred, strict=True) if a is not None]
        tr, pr = [a for a, _ in pairs], [b for _, b in pairs]
        res["manual"] = {
            "label_source": "manual (by eye, contact sheets)",
            "frames": len(pairs),
            "accuracy": round(float(np.mean(np.array(tr) == np.array(pr))), 4),
            "confusion": confusion(tr, pr, list(S.LABELS), list(S.LABELS)),
        }
    if scans:
        weak = _nearest(t, weak_labels(scans))
        pairs = [(a, b) for a, b in zip(weak, pred, strict=True) if a is not None]
        rows = ["in_game", "replay", "not_in_game"]
        res["weak"] = {
            "label_source": "weak (engine phase over the cached scan)",
            "frames": len(pairs),
            "confusion": confusion(
                [a for a, _ in pairs], [b for _, b in pairs], rows, list(S.LABELS)
            ),
        }
        # Replays the clock rules miss: classifier says replay where the engine says in_game.
        extra = [
            float(ti)
            for ti, w, pr in zip(t, weak, pred, strict=True)
            if w == "in_game" and pr == "replay"
        ]
        res["weak"]["classifier_replay_engine_in_game_times"] = extra
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("video")
    e.add_argument("--step", type=float, default=2.0)
    e.add_argument("--thumb-every", type=float, default=30.0)
    e.add_argument("--start", type=float, default=0.0)
    e.add_argument("--end", type=float, default=None)
    sh = sub.add_parser("sheets")
    sh.add_argument("stem")
    tr = sub.add_parser("train")
    tr.add_argument("stem")
    tr.add_argument("--scan", action="append", default=[])
    tr.add_argument("--C", type=float, default=0.1)
    tr.add_argument("--out", default=str(S.MODEL_PATH))
    ev = sub.add_parser("eval")
    ev.add_argument("stem")
    ev.add_argument("--scan", action="append", default=[])
    ev.add_argument("--model", default=str(S.MODEL_PATH))
    ev.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if args.cmd == "extract":
        extract(args.video, args.step, args.thumb_every, args.start, args.end)
    elif args.cmd == "sheets":
        contact_sheets(args.stem)
    elif args.cmd == "train":
        train(args.stem, args.scan, args.C, Path(args.out))
    else:
        res = evaluate(args.stem, args.scan, Path(args.model))
        text = json.dumps(res, indent=1)
        print(
            text
            if len(text) < 6000
            else json.dumps({k: v for k, v in res.items()}, indent=1)[:6000]
        )
        if args.out:
            writable_path(args.out).write_text(text)


if __name__ == "__main__":
    main()

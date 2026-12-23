"""Train and evaluate the glyph reader (`dlns_live.vision.glyph`) by distillation.

Labels come from Apple Vision readings stored by `dlns_live.tools.scan` (`obs.jsonl` plus
top-bar strips), kept only where a value is consistent with its neighbours in time. Glyph
positions are never labelled by hand: the expected text of a field is aligned to the
over-segmented pieces with the current model (forced alignment), the model is retrained on
the aligned glyphs plus every other candidate span as junk, and this repeats a few rounds.

    uv run python -m dlns_live.tools.train_glyph train            # writes vision/glyph_model.npz
    uv run python -m dlns_live.tools.train_glyph eval    # tables for docs/readers/glyph-reader.md
    uv run python -m dlns_live.tools.train_glyph collect VIDEO --start S --duration D --out NAME

Data lives under `data/` (git-ignored); see docs/readers/glyph-reader.md for the splits.
"""

from __future__ import annotations

import argparse
import gzip
import json
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import writable_path
from dlns_live.vision import glyph as G
from dlns_live.vision.layout import DLNS_2026, LayoutProfile
from dlns_live.vision.parse import parse_clock, parse_player_souls, parse_team_souls

TOP_STRIP = (320, 56, 1600, 216)  # as saved by dlns_live.tools.scan
SCREENS = ("left", "right")
PARSERS = {
    "clock": parse_clock,
    "team_souls": parse_team_souls,
    "player_souls": parse_player_souls,
}
MODEL_PATH = Path(G.__file__).with_name(G.MODEL_FILE)


@dataclass(frozen=True)
class Split:
    """A set of frames from one match. Splits are grouped by verified match ID: the same
    match aired twice is not a second match."""

    rel: str  # directory under the data root (obs.jsonl and top/)
    t0: float  # first video second
    t1: float  # last video second (exclusive)
    match_id: int
    role: str  # train | same_match (later part of a training match) | repeat | independent


# kSoLtekXbKk shows 112691800, then 112714806, then 112714806 a second time (its "game 3").
# qp0mpcj7qYs shows 109111762, then 109130915 (and 109130915 again from 7991 s, not used).
SPLITS: dict[str, Split] = {
    "g1_train": Split("scans/kSoLtekXbKk", 0.0, 2100.0, 112691800, "train"),
    "g2": Split("glyph/g2", 0.0, 1e9, 112714806, "train"),
    "g1_late": Split("scans/kSoLtekXbKk", 2100.0, 1e9, 112691800, "same_match"),
    "g3": Split("glyph/g3", 0.0, 1e9, 112714806, "repeat"),
    "ind_a": Split("scans/qp0mpcj7qYs", 1000.0, 2950.0, 109111762, "independent"),
    "ind_b": Split("scans/qp0mpcj7qYs", 4250.0, 6500.0, 109130915, "independent"),
}
TRAIN_SPLITS = ("g1_train", "g2")
LABEL_SOURCE_TEACHER = "weak"  # contract section 5: teacher-derived labels
LABEL_SOURCE_API = "api"


def check_splits(splits: dict[str, Split] = SPLITS, train: tuple[str, ...] = TRAIN_SPLITS) -> None:
    """Raise unless every split called independent is a match no training split contains."""
    trained = {splits[name].match_id for name in train}
    for name, split in splits.items():
        if name in train:
            if split.role != "train":
                raise ValueError(f"{name} is trained on but has role {split.role}")
        elif split.match_id in trained and split.role == "independent":
            raise ValueError(f"{name} is match {split.match_id}, which is in the training set")


@dataclass
class FieldRec:
    source: str
    t: float
    slot: str  # clock, team_left, pl_right_3 ...
    kind: str
    crop: np.ndarray
    teacher: int | None  # parsed Apple Vision value
    label: str | None = None  # expected text when the teacher value is trusted

    @property
    def family(self) -> str:
        return self.kind.split(":", 1)[0]


def default_data_root() -> Path:
    """The scans are shared from the lead worktree when this worktree has none."""
    here = Path(__file__).resolve().parents[3] / "data"
    if (here / "scans").exists():
        return here
    for parent in Path(__file__).resolve().parents:
        shared = parent.parent / "live-intelligence" / "live-intelligence" / "data"
        if parent.name.startswith("li-") and shared.exists():
            return shared
    return here


def strip_crop(strip: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return strip[y0 - TOP_STRIP[1] : y1 - TOP_STRIP[1], x0 - TOP_STRIP[0] : x1 - TOP_STRIP[0]]


def frame_fields(
    obs: dict, strip: np.ndarray, source: str, layout: LayoutProfile = DLNS_2026
) -> list[FieldRec]:
    """The 15 numeric fields of one frame, in the order `read_hud` sends them to a reader."""
    t = obs["video_time_s"]
    factions = obs["bar_faction"]
    out = [FieldRec(source, t, "clock", "clock", strip_crop(strip, layout.clock), None)]
    out[0].teacher = (obs.get("clock") or {}).get("value")
    for s in SCREENS:
        box = layout.team_souls[s]
        value = obs["team_souls"][s]["value"]
        out.append(
            FieldRec(
                source, t, f"team_{s}", f"team_souls:{factions[s]}", strip_crop(strip, box), value
            )
        )
    for s in SCREENS:
        for i in range(6):
            box = layout.player_souls_box(s, i)
            value = obs["player_souls"][s][i]["value"]
            kind = f"player_souls:{factions[s]}"
            out.append(FieldRec(source, t, f"pl_{s}_{i}", kind, strip_crop(strip, box), value))
    return out


def expected_text(family: str, value: int) -> str:
    """What the HUD shows for a value (the form `glyph.canonical` returns)."""
    if family == "clock":
        return f"{value // 60}:{value % 60:02d}"
    if family == "team_souls":
        return f"{value // 1000}k"
    if value < 1000:
        return str(value)
    if value < 10000:
        return f"{value // 1000}.{value % 1000 // 100}k"
    return f"{value // 1000}k"


def load_split(root: Path, name: str) -> list[list[FieldRec]]:
    """Frames of a split, each a list of 15 fields, with trusted teacher labels attached."""
    split = SPLITS[name]
    base = root / split.rel
    if not (base / "obs.jsonl").exists():
        return []
    seen: set[float] = set()
    frames: list[list[FieldRec]] = []
    with open(base / "obs.jsonl", encoding="utf-8") as fh:
        for line in fh:
            try:
                obs = json.loads(line)
            except json.JSONDecodeError:
                continue  # the last line of a scan that is still being written
            t = obs["video_time_s"]
            if not obs["in_game"] or t in seen or not split.t0 <= t < split.t1:
                continue
            seen.add(t)
            strip = None
            for ext in ("png", "jpg"):
                path = base / "top" / f"{t:09.2f}.{ext}"
                if path.exists():
                    strip = cv2.imread(str(path))
                    break
            if strip is None:
                continue
            frames.append(frame_fields(obs, strip, name))
    return cut_and_label(frames, split.t0, split.t1)


def cut_and_label(frames: list[list[FieldRec]], t0: float, t1: float) -> list[list[FieldRec]]:
    """Cut the split first, then label inside it: a label never depends on an observation
    from another split, and the label filter's history starts empty in every split."""
    kept = sorted((f for f in frames if t0 <= f[0].t < t1), key=lambda f: f[0].t)
    for frame in kept:
        for rec in frame:
            rec.label = None
    label_consistent(kept)
    return kept


def label_consistent(frames: list[list[FieldRec]], max_gap_s: float = 8.0) -> None:
    """Trust a teacher value only when the previous and next frames agree with it.

    The clock must advance by exactly the elapsed video time against one neighbour (it also
    stops during pauses, so equal values are accepted when both neighbours show it). Souls
    never fall, so a value must lie between its neighbours, which must be close to each other
    (within 15 % plus two display steps)."""
    for k in range(len(frames[0]) if frames else 0):
        series = [f[k] for f in frames]
        recent: list[int] = []
        for n, rec in enumerate(series):
            if not 0 < n < len(series) - 1:
                continue
            prev, nxt = series[n - 1], series[n + 1]
            if rec.t - prev.t > 60.0:
                recent.clear()  # a long gap in the in-game frames: possibly another game
            if rec.teacher is None:
                continue
            if prev.teacher is None or nxt.teacher is None:
                continue
            if rec.t - prev.t > max_gap_s or nxt.t - rec.t > max_gap_s:
                continue
            v, a, b = rec.teacher, prev.teacher, nxt.teacher
            if rec.family == "clock":
                running = v - a == round(rec.t - prev.t) and b - v == round(nxt.t - rec.t)
                paused = a == v == b
                ok = running or paused
            else:
                step = 1000 if rec.family == "team_souls" or v >= 10000 else 100
                ok = a <= v <= b and b - a <= 0.15 * v + 2 * step
            if ok and rec.family != "clock":
                # Souls never fall: a value below the recent trusted ones is a misreading
                # that repeats (the teacher reads `24k` as `241` for many frames in a row).
                ok = len(recent) < 3 or v >= statistics.median(recent)
                if ok:
                    recent.append(v)
                    del recent[:-9]
            if ok:
                rec.label = expected_text(rec.family, v)


def to_720p(crop: np.ndarray) -> np.ndarray:
    """What the crop looks like when the broadcast is 720p: down to 2/3 and back up."""
    h, w = crop.shape[:2]
    small = cv2.resize(crop, (round(w * 2 / 3), round(h * 2 / 3)), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


# --- forced alignment -----------------------------------------------------------------------


def align(
    pieces: G.Pieces, label: str, proba: np.ndarray | None
) -> tuple[float, list[tuple[int, int]]] | None:
    """Assign the label's glyphs to spans. Returns (weakest probability, [(span, class)]).

    Pieces before the first glyph and after the last one are noise, the `k` class (the
    suffix, or specks at the ends of the plate). Without a model (first round) only fields whose
    unbroken ink runs match the glyphs one to one are used."""
    body = label.rstrip("k")
    tail = G.CLASSES.index("k")
    n = len(pieces.bounds)
    if proba is None:
        n_runs = pieces.runs[-1] + 1
        if not len(body) <= n_runs <= len(body) + (2 if label.endswith("k") else 0):
            return None
        index = {span: k for k, span in enumerate(pieces.spans)}
        path = []
        for run in range(n_runs):
            members = [i for i in range(n) if pieces.runs[i] == run]
            k = index.get((members[0], members[-1] + 1))
            if k is None:
                return None
            # Height of the run as a fraction of the band: digits are tall, the point and
            # the suffix are not. This keeps a speck before "5k" from being labelled "5".
            height = float(pieces.features[k, -3])
            char = body[run] if run < len(body) else "k"
            if (char.isdigit() and height < 0.72) or (char in ".k" and height > 0.68):
                return None
            if char == "k":
                # Noise is labelled piece by piece, as the model-based alignment does.
                path.extend((index[(i, i + 1)], tail) for i in members)
            else:
                path.append((k, G.CLASSES.index(char)))
        return 1.0, path
    # A linear automaton: noise*, the glyphs in order, noise*.
    classes = [G.CLASSES.index(c) for c in body]
    noise = len(classes)
    table = {0: [(noise, 0), (0, 1)]}
    for g in range(1, len(classes)):
        table[g] = [(g, g + 1)]
    table[len(classes)] = [(noise, len(classes))]
    scores = np.concatenate([proba[:, classes], G.noise_scores(pieces, proba)[:, None]], axis=1)
    weakest, path = G.search(n, pieces.spans, scores, G._automaton(table, {len(classes)}))
    if not path:
        return None
    return weakest, [(k, tail if symbol == noise else classes[symbol]) for k, symbol in path]


def fit_mlp(
    x: np.ndarray, y: np.ndarray, seed: int, hidden: int, epochs: int
) -> dict[str, np.ndarray]:
    from sklearn.neural_network import MLPClassifier

    clf = MLPClassifier(
        hidden_layer_sizes=(hidden,),
        alpha=1e-4,
        batch_size=256,
        learning_rate_init=2e-3,
        max_iter=epochs,
        random_state=seed,
        early_stopping=False,
        tol=0.0,
        n_iter_no_change=epochs,
    )
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # "not converged" after the fixed number of epochs
        clf.fit(x, y)
    n_classes = len(G.CLASSES)
    w2 = np.zeros((hidden, n_classes), dtype=np.float32)
    b2 = np.full(n_classes, -30.0, dtype=np.float32)  # classes never seen stay impossible
    for col, cls in enumerate(clf.classes_):
        w2[:, cls] = clf.coefs_[1][:, col]
        b2[cls] = clf.intercepts_[1][col]
    return {
        "w1": clf.coefs_[0].astype(np.float32),
        "b1": clf.intercepts_[0].astype(np.float32),
        "w2": w2,
        "b2": b2,
        "classes": np.array(G.CLASSES),
    }


def train(
    frames: list[list[FieldRec]],
    *,
    rounds: int = 4,
    seed: int = 0,
    hidden: int = 128,
    epochs: int = 40,
    min_align: float = 0.5,
    log=print,
) -> dict[str, np.ndarray]:
    """Alternate forced alignment and training. Every labelled field is used twice: as is and
    as its 720p round trip, so a lower-resolution broadcast is inside the training data."""
    items: list[tuple[G.Pieces, str]] = []
    for frame in frames:
        for rec in frame:
            if rec.label is None:
                continue
            for crop in (rec.crop, to_720p(rec.crop)):
                field = G.field_ink(crop, G.SPECS[rec.family])
                pieces = G.split_pieces(field) if field is not None else None
                if pieces is not None:
                    items.append((pieces, rec.label))
    log(f"labelled fields with a readable plate (incl. 720p copies): {len(items)}")
    rng = np.random.default_rng(seed)
    arrays: dict[str, np.ndarray] | None = None
    for rnd in range(rounds):
        model = G.GlyphModel(arrays) if arrays is not None else None
        xs: list[np.ndarray] = []
        ys: list[int] = []
        used = 0
        for pieces, label in items:
            proba = model.predict_proba(pieces.features) if model is not None else None
            hit = align(pieces, label, proba)
            if model is not None and (hit is None or hit[0] < min_align):
                # The model contradicts the label. Fall back to the model-free alignment,
                # or a glyph the first model got wrong would never be trained on again.
                hit = align(pieces, label, None)
            if hit is None:
                continue
            used += 1
            chosen = dict(hit[1])
            for k in range(len(pieces.spans)):
                if k in chosen:
                    xs.append(pieces.features[k])
                    ys.append(chosen[k])
                elif rng.random() < 0.6:
                    xs.append(pieces.features[k])
                    ys.append(G.JUNK)
        x, y = np.stack(xs), np.array(ys)
        log(f"round {rnd}: aligned {used}/{len(items)} fields, {len(y)} glyph samples")
        arrays = fit_mlp(x, y, seed + rnd, hidden, epochs)
    assert arrays is not None
    return arrays


# --- evaluation -----------------------------------------------------------------------------


def read_frames(reader: G.GlyphReader, frames: list[list[FieldRec]], transform=None) -> list[list]:
    out = []
    for frame in frames:
        crops = [transform(r.crop) if transform else r.crop for r in frame]
        out.append(reader.read(crops, [r.kind for r in frame]))
    return out


def accuracy_rows(frames, readings, thresholds=(0.0, 0.5, 0.8, 0.9, 0.95, 0.99)) -> list[dict]:
    """Per field family: coverage over all fields and over teacher-labelled fields, and the
    exact-match rate of the parsed value against the teacher label, per confidence threshold."""
    rows = []
    for family in G.SPECS:
        recs = [
            (rec, rd)
            for frame, rds in zip(frames, readings, strict=True)
            for rec, rd in zip(frame, rds, strict=True)
            if rec.family == family
        ]
        if not recs:
            continue
        parse = PARSERS[family]
        labelled = [(rec, rd) for rec, rd in recs if rec.label is not None]
        for th in thresholds:
            read_all = sum(1 for _, rd in recs if rd.text and rd.confidence >= th)
            read = [(rec, rd) for rec, rd in labelled if rd.text and rd.confidence >= th]
            right = sum(1 for rec, rd in read if parse(rd.text) == parse(rec.label))
            rows.append(
                {
                    "family": family,
                    "threshold": th,
                    "n_fields": len(recs),
                    "coverage_all": read_all / len(recs),
                    "n_labelled": len(labelled),
                    "coverage_labelled": len(read) / max(1, len(labelled)),
                    "n_read": len(read),
                    "n_right": right,
                    "precision": right / max(1, len(read)),
                    "label_source": LABEL_SOURCE_TEACHER,
                }
            )
    return rows


def print_rows(title: str, rows: list[dict]) -> None:
    sources = {r["label_source"] for r in rows}
    if len(sources) > 1:
        raise ValueError(f"one table mixes label sources: {sorted(sources)}")
    print(f"\n## {title}")
    print("family        thr   fields cov_all  labelled cov_lab  read  right  precision  source")
    for r in rows:
        print(
            f"{r['family']:<13} {r['threshold']:<5} {r['n_fields']:>6} {r['coverage_all']:>7.3f} "
            f"{r['n_labelled']:>9} {r['coverage_labelled']:>7.3f} {r['n_read']:>5} "
            f"{r['n_right']:>6} {r['precision']:>10.4f}  {r['label_source']}"
        )


def print_disagreements(frames, readings, threshold: float, top: int = 12) -> None:
    """Most frequent (teacher label, glyph text) pairs that differ, to adjudicate by eye."""
    pairs: dict[tuple[str, str, str], list[FieldRec]] = defaultdict(list)
    for frame, rds in zip(frames, readings, strict=True):
        for rec, rd in zip(frame, rds, strict=True):
            if rec.label is None or not rd.text or rd.confidence < threshold:
                continue
            if PARSERS[rec.family](rd.text) != PARSERS[rec.family](rec.label):
                pairs[(rec.family, rec.label, rd.text)].append(rec)
    ranked = sorted(pairs.items(), key=lambda kv: -len(kv[1]))
    total = sum(len(v) for v in pairs.values())
    print(f"\n## disagreements with the teacher at threshold {threshold}: {total}")
    for (family, label, text), recs in ranked[:top]:
        where = ", ".join(f"{r.t:.0f}s/{r.slot}" for r in recs[:3])
        print(f"{len(recs):>4}  {family:<13} teacher={label:<6} glyph={text:<6} e.g. {where}")


def all_fields_rate(readings, threshold: float) -> float:
    """Share of frames where all 15 numeric fields were read at the threshold (frames that
    need no fallback call in a `HybridReader` that retries rejected fields)."""
    full = sum(all(rd.text and rd.confidence >= threshold for rd in rds) for rds in readings)
    return full / max(1, len(readings))


def g1_clock_truth(payload: dict, video_time_s: float, kickoff_s: float = 928.0) -> int | None:
    """Game clock of game 1 at a video time, from the API pause list. None close to a pause
    boundary (the broadcast and the API need not agree to the second there)."""
    pauses: dict[int, int] = defaultdict(int)
    for p in payload["match_info"]["match_pauses"]:
        pauses[p["game_time_s"]] = max(pauses[p["game_time_s"]], p["pause_duration_s"])
    clock = video_time_s - kickoff_s
    for game_t in sorted(pauses):
        if clock < game_t - 3:
            break
        if clock <= game_t + pauses[game_t] + 3:
            return None
        clock -= pauses[game_t]
    duration = payload["match_info"]["duration_s"]
    return int(round(clock)) if 0 <= clock <= duration else None


def g1_api_souls(payload: dict, slotmap: dict[str, list[int]]) -> dict[int, dict[str, int]]:
    """API net worth at each snapshot as the HUD would show it: {game time: {slot: value}}.
    Team 0 (amber) is on the left in game 1."""
    out: dict[int, dict[str, int]] = defaultdict(dict)
    totals: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    by_slot = {}
    for s in SCREENS:
        for i, player_slot in enumerate(slotmap[s]):
            by_slot[player_slot] = f"pl_{s}_{i}"
    for p in payload["match_info"]["players"]:
        for st in p["stats"]:
            ts, nw = st["time_stamp_s"], st["net_worth"]
            totals[ts][p["team"]] += nw
            shown = nw if nw < 1000 else (nw // 100 * 100 if nw < 10000 else nw // 1000 * 1000)
            out[ts][by_slot[p["player_slot"]]] = shown
    for ts, (left, right) in totals.items():
        out[ts]["team_left"] = left // 1000 * 1000
        out[ts]["team_right"] = right // 1000 * 1000
    return out


def eval_api(reader, frames, readings, payload, slotmap, threshold: float) -> None:
    """Game 1 against the API: the clock on every frame, souls at the 180 s snapshots."""
    exact = near = read = total = 0
    teacher_exact = teacher_read = 0
    for frame, rds in zip(frames, readings, strict=True):
        truth = g1_clock_truth(payload, frame[0].t)
        if truth is None:
            continue
        total += 1
        if frame[0].teacher is not None:
            teacher_read += 1
            teacher_exact += abs(frame[0].teacher - truth) <= 1
        rd = rds[0]
        if not rd.text or rd.confidence < threshold:
            continue
        read += 1
        value = parse_clock(rd.text)
        exact += value == truth
        near += value is not None and abs(value - truth) <= 1
    print(
        f"\n## game 1 clock vs api, label_source=api (threshold {threshold}): "
        f"frames={total} read={read} "
        f"exact={exact} within_1s={near}; teacher read={teacher_read} within_1s={teacher_exact}"
    )
    souls = g1_api_souls(payload, slotmap)
    by_truth_clock: dict[int, list[tuple[list[FieldRec], list]]] = defaultdict(list)
    for frame, rds in zip(frames, readings, strict=True):
        truth = g1_clock_truth(payload, frame[0].t)
        if truth is not None:
            by_truth_clock[truth].append((frame, rds))
    for prefix in ("team", "pl"):
        n = right = got = t_right = t_got = 0
        for ts, shown in sorted(souls.items()):
            for frame, rds in by_truth_clock.get(ts, []):
                for rec, rd in zip(frame, rds, strict=True):
                    if not rec.slot.startswith(prefix):
                        continue
                    n += 1
                    parse = PARSERS[rec.family]
                    if rec.teacher is not None:
                        t_got += 1
                        t_right += rec.teacher == shown[rec.slot]
                    if rd.text and rd.confidence >= threshold:
                        got += 1
                        right += parse(rd.text) == shown[rec.slot]
        print(
            f"## game 1 {prefix} souls vs api at snapshots, label_source=api "
            f"(threshold {threshold}): fields={n} "
            f"glyph read={got} right={right}; teacher read={t_got} right={t_right}"
        )


def latency(
    reader: G.GlyphReader, frames: list[list[FieldRec]], repeats: int = 3
) -> tuple[float, float]:
    """Milliseconds per frame (all 15 numeric fields): median and 95th percentile."""
    times: list[float] = []
    for _ in range(repeats):
        for frame in frames:
            crops = [r.crop for r in frame]
            kinds = [r.kind for r in frame]
            start = time.perf_counter()
            reader.read(crops, kinds)
            times.append((time.perf_counter() - start) * 1000.0)
    times.sort()
    return statistics.median(times), times[int(0.95 * (len(times) - 1))]


def cmd_train(args) -> None:
    out_path = writable_path(args.out)  # refuse a bad destination before any work
    check_splits(train=tuple(args.splits))
    root = Path(args.data) if args.data else default_data_root()
    frames = [f for name in args.splits for f in load_split(root, name)]
    print(f"training frames: {len(frames)} from {args.splits}")
    arrays = train(
        frames, rounds=args.rounds, seed=args.seed, hidden=args.hidden, epochs=args.epochs
    )
    # float16 halves the file; the reader computes in float32.
    packed = {k: (v.astype(np.float16) if v.dtype == np.float32 else v) for k, v in arrays.items()}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_path, **packed)
    print(f"wrote {out_path} ({out_path.stat().st_size / 1024:.0f} kB)")


def cmd_eval(args) -> None:
    root = Path(args.data) if args.data else default_data_root()
    with np.load(args.model, allow_pickle=False) as data:
        # Threshold 0.0 on purpose: the tables apply every threshold themselves.
        reader = G.GlyphReader(G.GlyphModel({k: data[k] for k in data.files}), min_confidence=0.0)
    for name in args.splits:
        frames = load_split(root, name)
        if not frames:
            print(f"\n## {name}: no data")
            continue
        readings = read_frames(reader, frames)
        split = SPLITS[name]
        print_rows(
            f"{name} (match {split.match_id}, {split.role}): {len(frames)} frames, "
            "truth = teacher (Apple Vision, consistent)",
            accuracy_rows(frames, readings),
        )
        print_disagreements(frames, readings, args.threshold)
        print(
            f"\n## {name}: frames with all 15 fields read at {args.threshold}: "
            f"{all_fields_rate(readings, args.threshold):.3f}"
        )
        low = read_frames(reader, frames, to_720p)
        print_rows(f"{name} at 720p round trip", accuracy_rows(frames, low, thresholds=(0.0, 0.9)))
        med, p95 = latency(reader, frames[:: max(1, len(frames) // 300)])
        print(f"\n## {name} latency per frame (15 fields): median {med:.2f} ms, p95 {p95:.2f} ms")
        if name.startswith("g1") and args.api and Path(args.api).exists():
            with gzip.open(args.api) as fh:
                payload = json.load(fh)
            slotmap = json.loads((root / "scans/kSoLtekXbKk/slotmap_g1.json").read_text())
            for th in (0.0, args.threshold):
                eval_api(reader, frames, readings, payload, slotmap, th)


def cmd_collect(args) -> None:
    """Decode a segment, keep in-game frames as PNG strips with Apple Vision readings."""
    import dataclasses

    from dlns_live.video.source import FfmpegSource
    from dlns_live.vision.hud import read_hud
    from dlns_live.vision.layout import crop
    from dlns_live.vision.reader import VisionReader

    root = Path(args.data) if args.data else default_data_root()
    out = writable_path(root / "glyph" / args.out)
    (out / "top").mkdir(parents=True, exist_ok=True)
    reader = VisionReader()
    source = FfmpegSource(args.video, fps=args.fps, start_s=args.start, duration_s=args.duration)
    kept = 0
    with open(out / "obs.jsonl", "a", encoding="utf-8") as fh:
        for frame in source:
            obs = read_hud(frame.image, frame.video_time_s, DLNS_2026, reader)
            if not obs.in_game:
                continue
            fh.write(json.dumps(dataclasses.asdict(obs)) + "\n")
            cv2.imwrite(
                str(out / "top" / f"{frame.video_time_s:09.2f}.png"), crop(frame.image, TOP_STRIP)
            )
            kept += 1
    print(f"kept {kept} in-game frames in {out}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("train")
    p.add_argument("--data", default=None)
    p.add_argument("--splits", nargs="+", default=list(TRAIN_SPLITS))
    p.add_argument("--out", default=str(MODEL_PATH))
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--hidden", type=int, default=128)
    p.add_argument("--epochs", type=int, default=40)
    p.set_defaults(func=cmd_train)
    p = sub.add_parser("eval")
    p.add_argument("--data", default=None)
    p.add_argument("--model", default=str(MODEL_PATH))
    p.add_argument("--splits", nargs="+", default=list(SPLITS))
    p.add_argument("--api", default=None, help="match payload (.json.gz) of game 1")
    p.add_argument("--threshold", type=float, default=0.9)
    p.set_defaults(func=cmd_eval)
    p = sub.add_parser("collect")
    p.add_argument("video")
    p.add_argument("--data", default=None)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--fps", type=float, default=0.25)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_collect)
    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()

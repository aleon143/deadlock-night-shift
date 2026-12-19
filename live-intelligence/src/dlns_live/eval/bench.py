"""Per-stage timing of the live path on real frames.

    uv run python -m dlns_live.eval.bench data/footage/vod/kSoLtekXbKk.mp4 --start 1500 --frames 120

Decodes frames first, then times each stage on the same frames: reading the HUD (OCR and the
dead-portrait classifier), the engine, the model and the database write. Numbers depend on
what else the machine is doing; the report records the load average next to them.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import time

import numpy as np

from dlns_live.config import writable_path
from dlns_live.db.store import Store
from dlns_live.pipeline import Pipeline
from dlns_live.run import build_reader, default_reader, load_win_model
from dlns_live.video.source import FfmpegSource
from dlns_live.vision.hud import read_hud
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import DeadClassifier


def summary(ms: list[float]) -> dict:
    a = np.array(ms)
    return {
        "n": len(ms),
        "median_ms": round(float(np.median(a)), 1),
        "p95_ms": round(float(np.percentile(a, 95)), 1),
        "max_ms": round(float(a.max()), 1),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--reader", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    layout = PROFILES["dlns_2026"]
    reader_name = args.reader or default_reader()
    reader = build_reader(reader_name)
    dead = DeadClassifier.load_default()
    began = time.perf_counter()
    source = FfmpegSource(
        args.video, fps=args.fps, start_s=args.start, duration_s=args.frames / args.fps
    )
    frames = list(source)
    decode_s = time.perf_counter() - began

    read_ms = []
    for i, frame in enumerate(frames):
        t0 = time.perf_counter()
        read_hud(
            frame.image,
            frame.video_time_s,
            layout,
            reader,
            read_static=i % 10 == 0,
            dead_model=dead,
        )
        read_ms.append((time.perf_counter() - t0) * 1000)

    model = load_win_model(args.model)
    pipeline = Pipeline("bench", Store(":memory:"), layout, reader, dead_model=dead, model=model)
    total_ms = []
    for frame in frames:
        t0 = time.perf_counter()
        pipeline.process_frame(frame)
        total_ms.append((time.perf_counter() - t0) * 1000)

    whole = summary(total_ms)
    result = {
        "machine": f"{platform.machine()} {platform.system()} {platform.release()}",
        "cpu_count": os.cpu_count(),
        "load_average_1m": round(os.getloadavg()[0], 1),
        "reader": reader_name,
        "model": getattr(model, "model_version", None),
        "frames": len(frames),
        "decode_and_resize_s_per_frame": round(decode_s / max(len(frames), 1), 4),
        "read_hud": summary(read_ms),
        "whole_frame": whole,
        "engine_model_store_median_ms": round(
            whole["median_ms"] - summary(read_ms)["median_ms"], 1
        ),
        "sustainable_fps": round(1000 / whole["p95_ms"], 1),
    }
    print(json.dumps(result, indent=1))
    if args.json:
        writable_path(args.json).write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()

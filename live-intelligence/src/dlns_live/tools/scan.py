"""Scan a video once and cache what the vision layer saw.

Writes `obs.jsonl` (one `HudObservation` per sampled frame) and, optionally, JPEG strips of
the top bar and the minimap so later experiments (death indicators, minimap objectives, the
glyph reader) do not have to decode the video again.

    uv run python -m dlns_live.tools.scan data/footage/vod/kSoLtekXbKk.mp4 --fps 1
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time
from pathlib import Path

import cv2

from dlns_live.config import DATA_ROOT, writable_path
from dlns_live.run import build_reader, file_fingerprint
from dlns_live.tools import scanio
from dlns_live.video.source import FfmpegSource
from dlns_live.vision.hud import read_hud
from dlns_live.vision.layout import PROFILES, crop

TOP_STRIP = (320, 56, 1600, 216)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video")
    ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--layout", default="dlns_2026")
    ap.add_argument("--static-every", type=int, default=10, help="read match ID every N frames")
    ap.add_argument("--strips", action="store_true", help="save top-bar and minimap crops")
    ap.add_argument("--reader", default="vision", choices=["vision", "glyph", "hybrid"])
    ap.add_argument(
        "--extras",
        nargs="*",
        default=[],
        help="second-iteration readers to run as well: portraits killfeed draft scene",
    )
    ap.add_argument("--out", default=None)
    ap.add_argument(
        "--replace",
        action="store_true",
        help="discard the observations already in the output instead of merging by timestamp",
    )
    args = ap.parse_args(argv)

    layout = PROFILES[args.layout]
    reader = build_reader(args.reader)
    from dlns_live.vision import extra_readers

    args.hooks = extra_readers.build(args.extras)
    out = writable_path(args.out if args.out else DATA_ROOT / "scans" / Path(args.video).stem)
    out.mkdir(parents=True, exist_ok=True)
    video = Path(args.video)
    if video.is_file():
        # One folder, one recording, with or without --replace: its rows and its strip
        # images then always come from the same video. A folder that already holds rows
        # without a recording marker is refused.
        scanio.bind_source(out, file_fingerprint(video))
    elif (out / scanio.OBS).exists() or (out / scanio.SOURCE_META).exists():
        raise SystemExit(
            f"{args.video} is not a local file, so it cannot be told apart from the recording "
            f"already scanned into {out}; use another --out"
        )
    if args.strips:
        for name in ("top", "map"):
            writable_path(out / name).mkdir(exist_ok=True)  # a symlink leading out is refused

    source = FfmpegSource(args.video, fps=args.fps, start_s=args.start, duration_s=args.duration)
    # Rows go to a part file while the scan runs and are merged into obs.jsonl at the end
    # (also when interrupted), one row per timestamp: running a scan twice adds nothing.
    part = writable_path(out / "obs.part.jsonl")
    target = out / scanio.OBS
    try:
        _scan(source, args, layout, reader, out, part)
    except BaseException:
        # Interrupted or failed. Merging keeps every earlier row, so partial work is added
        # to the cache; a replacement is not published: the earlier scan stays as it was
        # and the partial rows stay in obs.part.jsonl for inspection.
        if part.exists() and not args.replace:
            old = scanio.read_rows(target) if target.exists() else []
            scanio.write_rows(target, scanio.merge_rows(old, scanio.read_rows(part)))
            part.unlink()
        raise
    new = scanio.read_rows(part)
    if args.replace and not new and target.exists():
        part.unlink()
        raise SystemExit("the scan produced no frames; the earlier scan was left as it was")
    old = scanio.read_rows(target) if target.exists() and not args.replace else []
    scanio.write_rows(target, scanio.merge_rows(old, new))
    part.unlink()


def _scan(source, args, layout, reader, out: Path, part: Path) -> None:
    started = time.time()
    n = in_game = 0
    with open(part, "w", encoding="utf-8") as fh:
        for frame in source:
            static = n % args.static_every == 0
            obs = read_hud(frame.image, frame.video_time_s, layout, reader, read_static=static)
            for hook in args.hooks:
                hook(frame.image, layout, obs)
            fh.write(json.dumps(dataclasses.asdict(obs)) + "\n")
            if obs.in_game:
                in_game += 1
                if args.strips:
                    stem = f"{frame.video_time_s:09.2f}"
                    params = [cv2.IMWRITE_JPEG_QUALITY, 92]
                    cv2.imwrite(
                        str(out / "top" / f"{stem}.jpg"), crop(frame.image, TOP_STRIP), params
                    )
                    cv2.imwrite(
                        str(out / "map" / f"{stem}.jpg"), crop(frame.image, layout.minimap), params
                    )
            n += 1
            if n % 300 == 0:
                rate = n / (time.time() - started)
                print(
                    f"{frame.video_time_s:8.0f}s  frames={n} in_game={in_game} {rate:.1f} f/s",
                    flush=True,
                )
    print(f"done frames={n} in_game={in_game} seconds={time.time() - started:.0f}")


if __name__ == "__main__":
    main()

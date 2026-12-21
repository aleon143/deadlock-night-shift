"""Run the live system on a video file, a stream URL or a capture device.

    # recorded-video demonstration (plays a VOD segment at real-time speed, serves the overlay)
    uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 \\
        --start 928 --realtime --serve

    # as fast as possible, no service: fills the database for evaluation
    uv run python -m dlns_live.run --source <video> --start 928 --duration 1800

    # OBS Virtual Camera (device index) or a live stream URL
    uv run python -m dlns_live.run --source device:0 --serve
    uv run python -m dlns_live.run --source "$(yt-dlp -g -f 299 <url>)" --realtime --serve

Overlay: http://127.0.0.1:8765/overlay/   Developer view: http://127.0.0.1:8765/debug/
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from dlns_live.config import DATA_ROOT, MODELS_ROOT, dashboard_registry_dir
from dlns_live.db.store import Store
from dlns_live.pipeline import Pipeline
from dlns_live.video.source import open_source
from dlns_live.vision import extra_readers
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import DeadClassifier


def file_fingerprint(path: Path) -> str:
    """Identifies a recording by its content: its size and 64 KiB read at each of 64 evenly
    spaced positions (the whole file when it is small). A renamed or moved copy keeps it.
    It is a sample, not a hash of every byte: two recordings of equal size that differ only
    between the sampled positions would share it."""
    size = path.stat().st_size
    chunk, points = 1 << 16, 64
    h = hashlib.sha256(str(size).encode())
    with path.open("rb") as fh:
        if size <= chunk * points:
            h.update(fh.read())
        else:
            for k in range(points):
                fh.seek((size - chunk) * k // (points - 1))
                h.update(fh.read(chunk))
    return h.hexdigest()[:16]


def new_session_id() -> str:
    """Unique per call: the time for reading, random bits so two in a second differ."""
    return f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"


def source_id_for(spec: str, session: str | None = None) -> tuple[str, str]:
    """An ID for a source, and its kind. A file is identified by its content alone, so a
    second run resumes it whatever it is called. A device or stream has no stable timeline
    (each capture starts near zero), so every session gets its own ID."""
    session = session or new_session_id()
    if spec.startswith("device:"):
        return f"{spec}@{session}", "device"
    path = Path(spec)
    if path.is_file():
        return f"file:{file_fingerprint(path)}", "file"
    digest = hashlib.sha1(spec.split("?")[0].encode()).hexdigest()[:12]
    return f"url:{digest}@{session}", "live"


def build_reader(name: str):
    if name == "vision":
        from dlns_live.vision.reader import VisionReader

        return VisionReader()
    try:
        from dlns_live.vision.glyph import GlyphReader, HybridReader
    except ImportError as exc:
        raise SystemExit(
            f"--reader {name} needs dlns_live.vision.glyph, which this checkout does not "
            "have. Use --reader vision (macOS)."
        ) from exc

    glyph = GlyphReader.load_default()
    if name == "glyph":
        return glyph
    from dlns_live.vision.reader import VisionReader

    return HybridReader(glyph, VisionReader())


def default_reader() -> str:
    try:
        import dlns_live.vision.glyph  # noqa: F401
    except ImportError:
        return "vision"
    return "hybrid" if sys.platform == "darwin" else "glyph"


def load_minimap():
    try:
        from dlns_live.vision.minimap import MinimapReader, StructureTracker
    except ImportError:
        return None
    return MinimapReader.load_default(), StructureTracker


def load_postgame():
    """The scoreboard reader needs Apple Vision; without it match ends are not read."""
    try:
        from dlns_live.vision.postgame import PostGameReader

        return PostGameReader()
    except ImportError:
        return None


def load_win_model(name: str | None):
    if name == "none":
        return None
    from dlns_live.ml.inference import load_model

    if name:
        return load_model(Path(name) if Path(name).exists() else MODELS_ROOT / name)
    default = MODELS_ROOT / "current"
    if not default.exists():
        # No `current` link: take the most recently trained model that is not a debug build.
        dated = []
        for manifest in MODELS_ROOT.glob("*/manifest.json"):
            if "debug" in manifest.parent.name:
                continue
            dated.append((json.loads(manifest.read_text()).get("trained_at", ""), manifest.parent))
        if not dated:
            return None
        default = max(dated)[1]
    return load_model(default)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--source", required=True, help="video file, URL, or device:<index>")
    ap.add_argument(
        "--live",
        action="store_true",
        help="the URL is a game being played now (not a recording): enables pre-game "
        "team ratings before the match ID is read",
    )
    ap.add_argument("--source-id", default=None)
    # 1 fps: every engine evaluation ran at 1 fps; at 2 fps the live trial on week 57 counted
    # one death up to three times (10 extra kills against 2; D47).
    ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument(
        "--realtime",
        action="store_true",
        help="pace a file like a live feed and drop frames when behind",
    )
    ap.add_argument("--layout", default="dlns_2026", choices=sorted(PROFILES))
    ap.add_argument("--reader", default=None, choices=["vision", "glyph", "hybrid"])
    ap.add_argument("--model", default=None, help="model directory or name; 'none' disables")
    ap.add_argument("--no-minimap", action="store_true")
    ap.add_argument("--no-extras", action="store_true", help="first-iteration readers only")
    ap.add_argument(
        "--skip", nargs="*", default=[], help="readers to leave out: portraits killfeed draft scene"
    )
    ap.add_argument("--db", default=str(DATA_ROOT / "live.sqlite"))
    ap.add_argument(
        "--fresh",
        action="store_true",
        help="forget stored observations of this source instead of resuming",
    )
    ap.add_argument("--serve", action="store_true", help="serve overlay and debug view")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--linger",
        type=float,
        default=0.0,
        help="keep serving this many seconds after the source ends",
    )
    args = ap.parse_args(argv)

    source_id, kind = source_id_for(args.source)
    source_id = args.source_id or source_id
    store = Store(args.db)
    registry = dashboard_registry_dir()
    if registry.is_dir():
        store.load_registry(registry)
    stored = store.conn.execute(
        "SELECT count(*) FROM observations WHERE source_id=?", (source_id,)
    ).fetchone()[0]
    if kind != "file" and stored and not args.fresh:
        # A capture's clock starts at zero each time: writing a second session under the
        # same ID would overwrite the first one's frames.
        raise SystemExit(
            f"source {source_id} already has {stored} stored frames from an earlier capture. "
            "Drop --source-id to record this session under its own ID, or add --fresh to "
            "discard the earlier one."
        )
    store.add_source(source_id, kind, args.source if kind == "file" else None)
    if args.fresh:
        store.clear_derived(source_id)
        store.conn.execute("DELETE FROM observations WHERE source_id=?", (source_id,))
        store.conn.execute(  # live kickoffs belong to the session being discarded
            "DELETE FROM meta WHERE key LIKE ?", (f"kickoff_utc:{source_id}:%",)
        )
        store.clear_finished(source_id)  # the replacement has not ended (Codex week-52 r4 F)
        store.commit()

    model = load_win_model(args.model)
    if model is not None:
        store.register_model(
            model.model_version,
            str(args.model or "default"),
            dict(getattr(model.bundle, "meta", {})),
        )
    bus = server = None
    reader_name = args.reader or default_reader()
    pipeline = Pipeline(
        source_id,
        store,
        PROFILES[args.layout],
        build_reader(reader_name),
        dead_model=DeadClassifier.load_default(),
        minimap=None if args.no_minimap else load_minimap(),
        postgame=load_postgame(),
        model=model,
        fps=args.fps,
        live_capture=kind == "device" or args.live,
        extra_readers=extra_readers.build(
            [] if args.no_extras else [r for r in extra_readers.ALL if r not in args.skip]
        ),
    )
    if args.serve:
        from dlns_live.serve import StateBus, start_server_thread

        bus = StateBus()
        pipeline.bus = bus
        server = start_server_thread(
            bus, host=args.host, port=args.port, debug_frame_provider=pipeline.debug_frame
        )
        print(f"overlay  http://{args.host}:{args.port}/overlay/", flush=True)
        print(f"debug    http://{args.host}:{args.port}/debug/", flush=True)

    start = args.start
    if not args.fresh and kind == "file":
        # Derived rows are rebuilt from the stored observations; more frames follow.
        last = pipeline.resume(continuing=True)
        if last is not None and last + 1.0 / args.fps > start:
            start = last + 1.0 / args.fps
            print(f"resuming {source_id} after {last:.1f}s of stored observations", flush=True)
    duration = args.duration
    if duration is not None:
        duration = max(args.start + duration - start, 0.0)
    live = kind != "file"
    source = open_source(
        args.source,
        fps=args.fps,
        start_s=start,
        duration_s=duration,
        realtime=args.realtime and not live,
    )
    print(
        f"source={source_id} reader={reader_name} model={model.model_version if model else None}",
        flush=True,
    )
    began = time.time()
    try:
        n = pipeline.run(
            source, realtime=args.realtime or live, ends_recording=args.duration is None
        )
    except KeyboardInterrupt:
        n = -1
    finally:
        store.commit()
    print(f"frames={n} seconds={time.time() - began:.0f}", flush=True)
    if server is not None:
        with contextlib.suppress(KeyboardInterrupt):
            time.sleep(args.linger)
        server.stop()
    store.close()


if __name__ == "__main__":
    main()

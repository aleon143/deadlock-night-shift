"""Run the live system on a video file, a stream URL or a capture device.

    # recorded-video demonstration (plays a VOD segment at real-time speed, serves the overlay)
    uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 \\
        --start 928 --realtime --serve

    # as fast as possible, no service: fills the database for evaluation
    uv run python -m dlns_live.run --source <video> --start 928 --duration 1800

    # OBS Virtual Camera (device index) or a live stream URL
    uv run python -m dlns_live.run --source device:0 --serve
    uv run python -m dlns_live.run --source "$(yt-dlp -g -f 299 <url>)" --realtime --serve

    # after a crash or a restart during a broadcast: continue the last session of that device
    uv run python -m dlns_live.run --source device:0 --serve --resume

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

from dlns_live import process
from dlns_live.config import DATA_ROOT, MODELS_ROOT, dashboard_registry_dir
from dlns_live.db.store import Store
from dlns_live.ml.team_shadow import FILE as SHADOW_FILE
from dlns_live.ml.team_shadow import load_shadow
from dlns_live.pipeline import Pipeline
from dlns_live.video.source import LiveBuffer, open_source
from dlns_live.vision import extra_readers
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import DeadClassifier

# Every frame is committed when it is processed: a killed process loses the frame in work and
# no more (measured in docs/reports/live-resume.md).
COMMIT_EVERY = 1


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


# A stored session older than this is not continued. A restart, even with a reboot of the
# machine and of OBS, takes minutes; a Night Shift game lasts 25 to 50 minutes and the break
# between two games of a series about 10. Within 30 minutes the stored game is usually still
# being played, or is the one just before the game on screen, so its history belongs to this
# broadcast. Beyond it the stored game is over, nothing kept would describe the game on
# screen, and the session may be another evening's on the same device.
RESUME_MAX_GAP_S = 30 * 60.0
FIRST_FRAME_WAIT_S = 60.0  # a device or stream that gives no frame in this time is not there


def origin_for(spec: str) -> str:
    """What a capture is recorded from, without the session: `device:0`, `url:<digest>`."""
    return source_id_for(spec, session="-")[0].split("@")[0]


def elapsed_since(last: dict, wall_s: float, mono_s: float) -> float | None:
    """Seconds from a stored frame to the moment with these clocks, or None when neither
    clock can say. The wall clock can be set back or forward between two processes. The
    monotonic clock cannot go back, but it starts over at a reboot and stands still while the
    machine sleeps, so a positive difference of it is never more than the true time. The
    larger of the two is taken: a wall clock set back is corrected by the monotonic one (same
    boot), and an error that remains makes the gap longer, which only costs completeness."""
    spans = [wall_s - last["wall_s"]]
    if last.get("mono_s") is not None:
        spans.append(mono_s - last["mono_s"])
    spans = [x for x in spans if x > 0]
    return max(spans) if spans else None


def resume_target(
    store: Store,
    spec: str,
    kind: str,
    named: str | None,
    now: tuple[float, float] | None = None,
) -> tuple[str, dict]:
    """The stored session `--resume` continues, and its last frame, with its age (`age_s`) at
    a moment of this process's monotonic clock (`at_mono_s`); refuses with the reason
    when there is none that can be this broadcast. Without `--source-id` it is the session of
    this same device or address with the newest frame. A session named with `--source-id` must
    be of the same kind, and of the same device; a stream may come from another address
    (addresses of a live stream are signed anew each time), which is said."""
    if kind == "file":
        raise SystemExit("--resume is for a device or a stream; a video file resumes by itself.")
    origin = origin_for(spec)
    if named is None:
        sessions = store.sessions_of(origin)
        if not sessions:
            raise SystemExit(
                f"nothing to resume: no stored session of {origin} in {store.path}. Drop "
                "--resume to start one, or name a session with --source-id."
            )
        source_id = sessions[0]
    else:
        source_id = named
    last = store.last_frame(source_id)
    if last is None:
        raise SystemExit(f"nothing to resume: {source_id} has no stored frames in {store.path}.")
    was_kind, was = store.source_kind(source_id), store.origin(source_id)
    if was_kind != kind or (was != origin and (kind == "device" or was is None)):
        raise SystemExit(
            f"cannot resume {source_id}: it was recorded from {was or was_kind}, not from "
            f"{origin}. Drop --resume to record this source as a new session."
        )
    if was != origin:
        print(
            f"note: {source_id} was recorded from another stream address; continuing it "
            "because it was named with --source-id",
            flush=True,
        )
    wall_s, mono_s = now or (time.time(), time.monotonic())
    age = elapsed_since(last, wall_s, mono_s)
    if age is None:
        raise SystemExit(
            f"cannot resume {source_id}: its last frame is dated after the present, so this "
            "machine's clock was set back and the gap cannot be measured. Drop --resume to "
            "start a new session."
        )
    if age > RESUME_MAX_GAP_S:
        raise SystemExit(
            f"cannot resume {source_id}: its last frame is {age / 60:.0f} minutes old, over the "
            f"{RESUME_MAX_GAP_S / 60:.0f}-minute limit for the same broadcast. Drop --resume to "
            "start a new session."
        )
    return source_id, {**last, "age_s": age, "at_mono_s": mono_s}


def resumed_offset(
    last: dict,
    age_s: float,
    at_mono_s: float,
    first: tuple[float, tuple[float, float]],
    fps: float,
    *,
    may_overlap: bool = False,
) -> float:
    """What to add to the new capture's frame times so that they continue the stored
    timeline. The last stored frame was `age_s` old when this process looked (`at_mono_s` on
    its monotonic clock); the first new one came that much later, or, for a stream that starts
    again some segments back, was shown before that moment. A device shows only the present, so
    its first frame is at least one frame period after the last stored one. A stream may begin
    with what is already stored (`may_overlap`), and its delay may differ from the last
    run's, so for it this is only an estimate: `Pipeline.rejoin` places its frames."""
    gap = age_s + first[1][1] - at_mono_s
    if not may_overlap:
        gap = max(gap, 1.0 / fps)
    return last["video_time_s"] + gap - first[0]


READERS = ("vision", "glyph", "hybrid", "portable")


def text_reader(name: str):
    """What reads free text: Apple Vision for `hybrid`, RapidOCR for `portable`."""
    if name == "portable":
        from dlns_live.vision.rapid import RapidReader

        return RapidReader()
    from dlns_live.vision.reader import VisionReader

    return VisionReader()


def build_reader(name: str):
    """Numbers are read by the glyph reader; match ID and team names by a text reader."""
    try:
        if name == "vision":
            return text_reader(name)
        from dlns_live.vision.glyph import GlyphReader, HybridReader

        glyph = GlyphReader.load_default()
        return glyph if name == "glyph" else HybridReader(glyph, text_reader(name))
    except ImportError as exc:
        raise SystemExit(
            f"--reader {name} cannot be used here ({exc}). Use --reader portable, or on macOS "
            "--reader vision."
        ) from exc


def default_reader() -> str:
    """Apple Vision exists only on macOS; the portable reader matched it on six games
    (docs/reports/text-readers.md)."""
    return "hybrid" if sys.platform == "darwin" else "portable"


def load_minimap():
    try:
        from dlns_live.vision.minimap import MinimapReader, StructureTracker
    except ImportError:
        return None
    return MinimapReader.load_default(), StructureTracker


def load_postgame(reader: str | None = None):
    """The scoreboard reader that goes with a text reader. The glyph reader alone reads no
    scoreboard: match ends are then not seen."""
    reader = reader or default_reader()
    if reader == "glyph":
        return None
    if reader == "portable":
        from dlns_live.vision.rapid import RapidPostGameReader

        return RapidPostGameReader()
    from dlns_live.vision.postgame import PostGameReader

    return PostGameReader()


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
    ap.add_argument("--reader", default=None, choices=READERS)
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
    ap.add_argument(
        "--resume",
        action="store_true",
        help="device or stream: continue the stored session of this source with the newest "
        "frame (or the one named with --source-id) instead of starting a new one; refused if "
        f"it is over {RESUME_MAX_GAP_S / 60:.0f} minutes old",
    )
    ap.add_argument("--serve", action="store_true", help="serve overlay and debug view")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--keep-open",
        action="store_true",
        help="the end of the source is not the end of the recording: a live stream may come "
        "back (used by dlns_live.live)",
    )
    ap.add_argument(
        "--stop-with-parent",
        type=int,
        nargs="?",
        const=0,
        metavar="PID",
        help="stop when this process, or the one that started this one, is gone (used by "
        "dlns_live.live)",
    )
    ap.add_argument(
        "--linger",
        type=float,
        default=0.0,
        help="keep serving this many seconds after the source ends",
    )
    args = ap.parse_args(argv)
    if args.resume and args.fresh:
        ap.error("--resume continues a stored session and --fresh discards it: give one")
    process.plain_output()
    if args.stop_with_parent is not None:
        process.follow_parent(args.stop_with_parent or None)
        process.take_children_along()

    source_id, kind = source_id_for(args.source)
    source_id = args.source_id or source_id
    store = Store(args.db)
    registry = dashboard_registry_dir()
    if registry.is_dir():
        store.load_registry(registry)
    last_stored = None
    if args.resume:
        source_id, last_stored = resume_target(store, args.source, kind, args.source_id)
    stored = store.conn.execute(
        "SELECT count(*) FROM observations WHERE source_id=?", (source_id,)
    ).fetchone()[0]
    if kind != "file" and stored and not args.fresh and not args.resume:
        # A capture's clock starts at zero each time: writing a second session under the
        # same ID would overwrite the first one's frames.
        raise SystemExit(
            f"source {source_id} already has {stored} stored frames from an earlier capture. "
            "Drop --source-id to record this session under its own ID, add --resume to "
            "continue the earlier one, or add --fresh to discard it."
        )
    store.add_source(source_id, kind, args.source if kind == "file" else None)
    if args.fresh:
        store.clear_derived(source_id)
        store.conn.execute("DELETE FROM observations WHERE source_id=?", (source_id,))
        store.conn.execute(  # live kickoffs belong to the session being discarded
            "DELETE FROM meta WHERE key LIKE ?", (f"kickoff_utc:{source_id}:%",)
        )
        store.conn.execute(
            "DELETE FROM meta WHERE key IN (?, ?)",
            (f"capture_clock:{source_id}", f"origin:{source_id}"),
        )
        store.drop_checkpoint(source_id)
        store.clear_finished(source_id)  # the replacement has not ended (Codex week-52 r4 F)
    if kind != "file":
        store.set_origin(source_id, origin_for(args.source))
    store.commit()

    # A resumed capture is read from now on, while the readers load and the stored session
    # is rebuilt: only the time to get here is lost, not the whole start-up.
    buffer = None
    if args.resume:
        buffer = LiveBuffer(
            open_source(args.source, fps=args.fps, start_s=args.start, duration_s=args.duration)
        )
    try:
        _run(args, store, source_id, kind, last_stored, buffer)
    except BaseException:
        if buffer is not None:
            buffer.cancel()
        raise


def _run(args, store: Store, source_id: str, kind: str, last_stored, buffer) -> None:
    live = kind != "file"
    model = load_win_model(args.model)
    shadow = load_shadow(model) if model is not None else None
    if shadow is not None:
        store.register_model(shadow.model_version, str(SHADOW_FILE), {})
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
        postgame=load_postgame(reader_name),
        model=model,
        shadow=shadow,
        fps=args.fps,
        live_capture=kind == "device" or args.live,
        keep_capture_clock=live,
        commit_every=COMMIT_EVERY,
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
    backlog = None
    if buffer is not None:
        if not pipeline.resume_from_checkpoint():
            print("no usable saved state: replaying the whole session", flush=True)
            pipeline.resume(continuing=True)
        stream = kind != "device"
        first = buffer.wait_first(FIRST_FRAME_WAIT_S)
        if first is None:
            store.conn.rollback()  # a session that had ended stays as it was stored
            raise SystemExit(f"cannot resume {source_id}: the source gave no frame.")
        at, age, mono = (last_stored[k] for k in ("video_time_s", "age_s", "at_mono_s"))
        buffer.offset = resumed_offset(last_stored, age, mono, first, args.fps, may_overlap=stream)
        if stream:
            pipeline.rejoin(at)  # it may start again with what is stored
        gap = buffer.offset + first[0] - at
        what = (
            f"the feed went unread for {gap:.1f}s"
            if gap > 0
            else "the stream starts again in what is already stored"
        )
        print(f"resuming {source_id} after {at:.1f}s: {what}", flush=True)
        source, backlog = buffer, buffer.backlog()
    else:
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
            source,
            realtime=args.realtime or live,
            ends_recording=args.duration is None and not args.keep_open,
            backlog=backlog,
        )
    except KeyboardInterrupt:
        n = -1
    finally:
        store.commit()
    print(f"frames={n} seconds={time.time() - began:.0f}", flush=True)
    if buffer is not None and buffer.dropped:
        print(f"dropped {buffer.dropped} frames that waited too long during start-up", flush=True)
    if server is not None:
        with contextlib.suppress(KeyboardInterrupt):
            time.sleep(args.linger)
        server.stop()
    store.close()


if __name__ == "__main__":
    main()

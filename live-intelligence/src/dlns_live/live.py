"""One command for a broadcast: check the set-up, start the analyzer, keep it running.

    uv run python -m dlns_live.live --source device:2            # check, start, restart on failure
    uv run python -m dlns_live.live --source device:2 --check    # only check
    uv run python -m dlns_live.live --source device:2 --resume   # go on with the last session
    uv run python -m dlns_live.live --self-test                  # load everything, no camera

The analyzer (`dlns_live.run --serve`) runs as a child process. When it dies, or stops
publishing, it is started again on the same session (`--resume`), so the game goes on with its
kills, events and graph. Ctrl-C stops both. Options after `--` go to `dlns_live.run`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from dlns_live import process
from dlns_live.config import DATA_ROOT
from dlns_live.db.store import Store
from dlns_live.run import (
    READERS,
    build_reader,
    default_reader,
    load_minimap,
    load_win_model,
    resume_target,
    source_id_for,
)
from dlns_live.video.source import camera_names, open_source
from dlns_live.vision import extra_readers

PROBE_WAIT_S = 20.0  # for one frame of the source; the first start may ask for permission
# Nothing published for this long, after something was: the analyzer hangs. A camera delivers
# steadily, but the first draft panel takes long to read: 4.36 s without a new state in the OBS
# trial, else at most 1.6 s (Claude r4 #2). A freeze cost 5.6 s more than this limit there, and
# the kill count stays complete only below 12 s unread. A stream may stop to buffer.
STALL_S = {"device": 5.0, "live": 20.0}
# While it reads a frame without a game, and still answers, it may take this long: that first
# draft panel took 87% of the limit on the Mac it was measured on (Claude r5 #1). No kill can be
# missed then.
SLOW_READ_S = 30.0
END_WAIT_S = 300.0  # how long a stream that ended may take to come back
# A run at least this long shows that the stream really came back. A playlist that has ended
# can stay up and give its last segments again and again (Claude r2 C).
BACK_S = 120.0
NEW_START_S = 120.0  # for the first published state of a new session
RESUME_START_S = 900.0  # a session without a usable saved state is replayed: ~50 s an hour
BACKOFF_S = (0.0, 1.0, 2.0, 5.0, 10.0)  # before restarts that follow each other without success
BAD_RESUMES = 3  # resumed starts that failed in a row, with a working source: a new session
STEADY_S = 10.0  # publishing for this long is a start that worked
STOP_WAIT_S = 10.0
FREE_DISK_GB = 2.0
OWN = ("--source", "--source-id", "--resume", "--fresh", "--db", "--host", "--port", "--serve",
       "--model", "--keep-open", "--stop-with-parent")  # fmt: skip


def say(text: str) -> None:
    print(f"[live {time.strftime('%H:%M:%S')}] {text}", flush=True)


def stored(db: Path, session: str) -> bool:
    store = Store(db)
    try:
        return store.last_frame(session) is not None
    finally:
        store.close()


# --- checks ---------------------------------------------------------------------------------


STILL = "a picture that does not move: is the OBS Virtual Camera started?"
BLACK = "a black picture: is the video showing?"


def probe(source: str, wait_s: float = PROBE_WAIT_S, *, moves: bool = False) -> tuple[bool, str]:
    """Whether the source gives a picture now, and what was seen. With `moves`, two frames a
    second apart are compared: a Virtual Camera that is off gives OBS's logo, always the same."""
    result: list[tuple[bool, str]] = []
    try:
        feed = open_source(source, fps=1.0)
    except Exception as exc:
        return False, f"cannot open it: {exc}"

    def read() -> None:
        before = None
        try:
            for frame in feed:
                if before is not None:
                    if np.array_equal(before, frame.image):
                        result[0] = (True, STILL)
                    return
                light = float(frame.image.mean())
                result.append((True, "a picture" if light >= 3.0 else BLACK))
                if light < 3.0 or not moves:
                    return
                before = frame.image.copy()
            if result:
                return
            result.append((False, "it ended without a frame"))
        except Exception as exc:
            result[:] = [(False, str(exc))]

    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    worker.join(wait_s)
    feed.cancel()
    worker.join(3.0)
    return result[0] if result else (False, f"no frame in {wait_s:.0f} s")


def port_free(host: str, port: int) -> bool:
    with socket.socket() as s:
        # On Windows SO_REUSEADDR would let two programs share the port.
        option = "SO_EXCLUSIVEADDRUSE" if process.WINDOWS else "SO_REUSEADDR"
        s.setsockopt(socket.SOL_SOCKET, getattr(socket, option), 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def check(
    source: str | None,
    host: str,
    port: int,
    db: Path,
    model: str | None,
    reader: str | None = None,
    skip: Sequence[str] = (),
) -> bool:
    """Print one line per check; False if the analyzer could not work. Without a source, port and
    picture are left out."""
    good = True

    def line(ok: bool | None, what: str, detail: str) -> None:
        nonlocal good
        good = good and ok is not False
        print(
            f"  {'ok  ' if ok else 'warn' if ok is None else 'FAIL'}  {what}: {detail}", flush=True
        )

    say("checking the set-up")
    free = source is not None and port_free(host, port)
    if source is not None:
        text = "is free" if free else "is in use: is an analyzer running?"
        line(free, "port", f"{port} {text}")
    if source is not None and free:  # another analyzer may hold the source
        ok, text = probe(source, moves=True)
        line(
            None if ok and text in (BLACK, STILL) else ok,
            "source",
            f"{source} gives {text}" if ok else text,
        )
    try:
        loaded = load_win_model(model)
        line(True if loaded else None, "model",
             loaded.model_version if loaded else "none found: no win probability")  # fmt: skip
    except Exception as exc:
        line(False, "model", f"cannot be loaded: {exc}")
    try:
        found = load_minimap() is not None
        line(True if found else None, "minimap", "ready" if found else "no reader: no structures")
    except Exception as exc:
        line(False, "minimap", f"cannot be loaded: {exc}")
    try:
        name = reader or default_reader()
        build_reader(name)
        line(True, "text", f"reader {name} ready")
    except (Exception, SystemExit) as exc:
        line(False, "text", f"no reader for match ID and team names: {exc}")
    broken = []
    names = [n for n in extra_readers.ALL if n not in skip]
    if "draft" in names and extra_readers.draft_left_out():
        names.remove("draft")
    for n in names:
        try:
            extra_readers.BUILDERS[n]()
        except Exception as exc:
            broken.append(f"{n} cannot be loaded: {exc}")
    line(not broken, "screen", "; ".join(broken) or f"readers {', '.join(names) or 'none'} ready")
    gb = shutil.disk_usage(next(p for p in (db, *db.parents) if p.exists())).free / 1e9
    line(True if gb >= FREE_DISK_GB else None, "disk", f"{gb:.0f} GB free")
    return good


# --- the analyzer process -------------------------------------------------------------------


def health(host: str, port: int) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=2) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def one_answer(
    ask: Callable[[], dict | None],
) -> tuple[Callable[[], int | None], Callable[[], bool]]:
    """`published` and `slow_read` for the supervisor, the second from the same answer as the
    first: asked again, a slow read that ended in between looks like a hang (Claude r6 #3). One
    request without an answer does not end a slow read, two in a row do (Claude r7 #5)."""
    last: dict = {}
    unanswered = 0

    def published() -> int | None:
        nonlocal unanswered
        answer = ask()
        unanswered = 0 if answer else unanswered + 1
        if unanswered == 1:
            last.pop("published", None)
        else:
            last.clear()
            last.update((answer or {}).get("bus") or {})
        return last.get("published")

    return published, lambda: bool(last.get("slow_read"))


class Supervisor:
    """Starts `command(session, resume)` and starts it again whenever it fails."""

    def __init__(
        self,
        source: str,
        db: Path,
        command: Callable[[str, bool], list[str]],
        published: Callable[[], int | None],
        *,
        source_works: Callable[[], bool],
        on_ready: Callable[[], None] = lambda: None,
        sleep: Callable[[float], None] = time.sleep,
        poll_s: float = 0.5,
        stall_s: float | None = None,
        end_wait_s: float = END_WAIT_S,
        back_s: float = BACK_S,
        over: Callable[[], bool] = lambda: False,
        slow_read: Callable[[], bool] = lambda: False,
        slow_read_s: float = SLOW_READ_S,
        steady_s: float = STEADY_S,
        start_s: float = NEW_START_S,
        resume_start_s: float = RESUME_START_S,
    ) -> None:
        self.source, self.db = source, db
        self.command, self.published = command, published
        self.source_works, self.on_ready, self.sleep = source_works, on_ready, sleep
        self.poll_s, self.steady_s, self.end_wait_s = poll_s, steady_s, end_wait_s
        self.back_s, self.over = back_s, over
        self.slow_read, self.slow_read_s = slow_read, slow_read_s
        self.start_s, self.resume_start_s = start_s, resume_start_s
        self.session, self.kind = source_id_for(source)
        self.stall_s = STALL_S[self.kind] if stall_s is None else stall_s
        self.child: subprocess.Popen | None = None

    def next_start(self) -> bool:
        """Whether to go on with the session. If it cannot be, a new one is named."""
        store = Store(self.db)
        try:
            if store.last_frame(self.session) is None:
                return False  # died before its first frame: the same, empty session
            resume_target(store, self.source, self.kind, self.session)
            return True
        except SystemExit as why:
            say(f"starting a new session: {why}")
            self.session, _ = source_id_for(self.source)
            return False
        finally:
            store.close()

    def watch(self, resume: bool) -> tuple[str, bool]:
        """Until the child ends or hangs: (what happened, whether it had worked)."""
        assert self.child is not None
        began = moved = time.monotonic()
        seen: int | None = None
        first = float("inf")  # when it first published
        while True:
            code = self.child.poll()
            if code is not None:
                what = "ended" if code == 0 else f"stopped with code {code}"
                return what, time.monotonic() - first >= self.steady_s
            count, now = self.published(), time.monotonic()
            if count and count != seen:
                if not seen:
                    first = now
                    self.on_ready()
                seen, moved = count, now
            limit = self.stall_s if seen else self.resume_start_s if resume else self.start_s
            still = now - (moved if seen else began)
            if seen and limit < still <= self.slow_read_s and self.slow_read():
                pass
            elif still > limit:
                return f"published nothing for {still:.0f} s", now - first >= self.steady_s
            self.sleep(self.poll_s)

    def stop_child(self, *, gently: bool = False) -> None:
        """End the child and what it started (ffmpeg): see `process.kill_tree`."""
        child, self.child = self.child, None
        if child is None:
            return
        if gently and child.poll() is None:
            process.ask_to_stop(child)
            # A second Ctrl-C while waiting ends the wait, not the clean-up.
            with contextlib.suppress(subprocess.TimeoutExpired, KeyboardInterrupt):
                child.wait(STOP_WAIT_S)
        process.kill_tree(child)
        child.wait()

    def comes_back(self, until: float) -> bool:
        while time.monotonic() < until:
            if self.source_works():
                return True
            self.sleep(1.0)
        return False

    def run(self, resume: bool = False) -> int:
        until: float | None = None  # when a stream that ended is given up
        ends = 0  # in a row
        failed = bad_resumes = 0  # starts in a row that did not work
        try:
            while True:
                began = time.monotonic()
                self.child = process.start(self.command(self.session, resume))
                what, worked = self.watch(resume)
                self.stop_child()
                if until is None or time.monotonic() - began >= self.back_s:
                    until, ends = None, 0
                if what == "ended":
                    # A lost connection looks the same as the end of the broadcast.
                    if self.over():
                        say("the broadcast is over: done")
                        return 0
                    if until is None:
                        say(f"the stream ended; waiting up to {self.end_wait_s:.0f} s for it")
                        until = time.monotonic() + self.end_wait_s
                    if ends:
                        self.sleep(BACKOFF_S[min(ends, len(BACKOFF_S) - 1)])
                    ends += 1
                    if not self.comes_back(until):
                        say("it did not come back: done")
                        return 0
                    what, worked = "is needed again", True
                elif what.startswith("published nothing") and self.kind == "live":
                    # The analyzer hangs, or the stream does: a playlist that is no longer
                    # written to stays up and gives its last segments to every new run.
                    if until is None:
                        until = time.monotonic() + self.end_wait_s
                    elif self.over() or time.monotonic() >= until:
                        say("the stream stands still: done")
                        return 0
                failed = 0 if worked else failed + 1
                say(f"the analyzer {what}; starting it again")
                self.sleep(BACKOFF_S[min(failed, len(BACKOFF_S) - 1)])
                if worked:
                    bad_resumes = 0
                elif not self.source_works():
                    # The session is not at fault: keep it, and wait for the source.
                    say(f"{self.source} gives no picture: is OBS running and its camera started?")
                elif resume:
                    bad_resumes += 1
                resume = self.next_start()
                if resume and bad_resumes >= BAD_RESUMES:
                    say(f"the session could not be resumed {bad_resumes} times: starting a new one")
                    self.session, _ = source_id_for(self.source)
                    resume, bad_resumes = False, 0
        except KeyboardInterrupt:
            say("stopping")
            return 0
        finally:
            self.stop_child(gently=True)


def playlist_over(source: str) -> bool:
    """Whether an HLS playlist says that its broadcast has ended. False when in doubt."""
    if not source.startswith(("http://", "https://")):
        return False
    url = source
    for _ in range(2):  # a master playlist names the media playlists
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                lines = r.read(4_000_000).decode(errors="replace").splitlines()
                url = r.url
        except Exception:  # whatever a server that is going down answers
            return False
        if not lines or not lines[0].startswith("#EXTM3U"):
            return False
        if any(x.startswith("#EXT-X-ENDLIST") for x in lines):
            return True
        if not any(x.startswith("#EXT-X-STREAM-INF") for x in lines):
            return False
        url = urllib.parse.urljoin(
            url, next((x for x in lines if x.strip() and not x.startswith("#")), "")
        )
    return False


def list_cameras() -> int:
    if not process.WINDOWS:
        say("only Windows can list them: try device:0, device:1, ... with --check")
        return 1
    names = camera_names()
    for n, name in enumerate(names):
        print(f"  device:{n}  {name}", flush=True)
    if not names:
        say("no camera found: is the OBS Virtual Camera installed?")
    return 0 if names else 1


def obs_camera() -> str:
    """Windows: the source `obs`. The number of the OBS camera changes with the cameras there."""
    if not process.WINDOWS:
        raise ValueError("--source obs works on Windows only: use device:<n>")
    names = camera_names()
    for n, name in enumerate(names):
        if "obs virtual camera" in name.lower():
            return f"device:{n}"
    raise ValueError(
        "no OBS Virtual Camera found: is OBS installed? Cameras here: "
        + (", ".join(names) or "none")
    )


def last_session(db: Path, source: str, named: str | None) -> tuple[str | None, str]:
    """The session `--resume` would continue, or why there is none."""
    store = Store(db)
    try:
        return resume_target(store, source, source_id_for(source)[1], named)[0], ""
    except SystemExit as why:
        return None, str(why)
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--source", help="device:<n>, a live stream URL, or obs (Windows)")
    ap.add_argument("--cameras", action="store_true", help="Windows: list the cameras and stop")
    ap.add_argument("--check", action="store_true", help="check the set-up and stop")
    ap.add_argument("--self-test", action="store_true", help="load everything, without a camera")
    ap.add_argument("--resume", action="store_true", help="go on with the source's last session")
    ap.add_argument("--source-id", default=None, help="name the session (default: a new ID)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default=str(DATA_ROOT / "live.sqlite"))
    ap.add_argument("--model", default=None)
    ap.add_argument("rest", nargs="*", help="after --: more options for dlns_live.run")
    args = ap.parse_args(argv)
    process.plain_output()
    if args.cameras:
        return list_cameras()
    if args.self_test:
        ok = check(None, args.host, args.port, Path(args.db), args.model)
        if ok and load_win_model(args.model) is None:
            ok = False
        say("everything needed is here" if ok else "something needed is missing: see above")
        return 0 if ok else 1
    if args.source is None:
        ap.error("--source is needed: device:<n> or a live stream URL")
    if args.source == "obs":
        try:
            args.source = obs_camera()
        except ValueError as why:
            say(f"not started: {why}")
            return 1
        say(f"the OBS Virtual Camera is {args.source}")
    if source_id_for(args.source)[1] == "file":
        ap.error("this is for a device or a live stream; use dlns_live.run for a video file")

    for option in args.rest:
        name = option.split("=")[0]
        if name.startswith("--") and any(x.startswith(name) for x in OWN):
            ap.error(f"{name} is set here, not after --")

    db = Path(args.db)
    chosen = argparse.ArgumentParser(add_help=False)
    chosen.add_argument("--reader", choices=READERS)
    chosen.add_argument("--skip", nargs="*", default=[])
    chosen.add_argument("--no-extras", action="store_true")
    run_with = chosen.parse_known_args(args.rest)[0]
    skip = extra_readers.ALL if run_with.no_extras else run_with.skip
    if not check(args.source, args.host, args.port, db, args.model, run_with.reader, skip):
        say("not started: fix what says FAIL first")
        return 1
    if args.check:
        say("ready to start")
        return 0

    def command(session: str, resume: bool) -> list[str]:
        cmd = [sys.executable, "-m", "dlns_live.run", "--source", args.source, "--serve"]
        cmd += ["--keep-open", "--stop-with-parent", str(os.getpid())]
        cmd += ["--host", args.host, "--port", str(args.port), "--db", args.db]
        cmd += ["--source-id", session, *(["--model", args.model] if args.model else [])]
        return cmd + (["--resume"] if resume else []) + args.rest

    published, slow_read = one_answer(lambda: health(args.host, args.port))

    def on_ready() -> None:
        say(f"running. Overlay for OBS: http://{args.host}:{args.port}/overlay/")
        say(f"check that it reads the right picture: http://{args.host}:{args.port}/debug/")

    supervisor = Supervisor(
        args.source, db, command, published,
        source_works=lambda: probe(args.source)[0], on_ready=on_ready,
        over=lambda: playlist_over(args.source), slow_read=slow_read,
    )  # fmt: skip
    session, why = last_session(db, args.source, args.source_id)
    if args.resume:
        if session is None:
            say(f"not started: {why}")
            return 1
        supervisor.session = session
    elif args.source_id is not None:
        if stored(db, args.source_id):
            say(f"not started: {args.source_id} is stored already. Add --resume to go on with it,")
            say("or choose another name.")
            return 1
        supervisor.session = args.source_id
    elif session is not None:
        say("a session of this source from the last 30 minutes is stored; this starts a new one.")
        say("To go on with that one instead: Ctrl-C, then the same command with --resume")
        say("(2-start.cmd: with -Resume).")

    def terminate(*_) -> None:
        raise KeyboardInterrupt

    for wanted in process.stop_signals():  # also: the terminal was closed
        signal.signal(wanted, terminate)
    return supervisor.run(args.resume)


if __name__ == "__main__":
    raise SystemExit(main())

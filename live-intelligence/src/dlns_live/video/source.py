"""Frame sources.

`FfmpegSource` decodes a file, an HTTP(S) URL or an HLS playlist through the ffmpeg binary
bundled with imageio-ffmpeg and samples at a fixed rate, so a 60 fps broadcast costs the same
as a 2 fps one downstream. `DeviceSource` reads a capture device (for example the OBS Virtual
Camera) through OpenCV. Both yield `Frame`s with the source timestamp of the frame, which is
kept distinct from the game clock and from wall time everywhere else in the project.
"""

from __future__ import annotations

import re
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np


class SourceError(RuntimeError):
    """The decoder or the capture device failed: the frames did not simply run out."""


@dataclass(frozen=True)
class Frame:
    index: int  # sequence number within this run of the source
    video_time_s: float  # position in the source video (or seconds since capture start)
    image: np.ndarray  # BGR, height x width x 3
    # When this process received the frame: (wall clock, time.monotonic()), in seconds. Stored
    # with a live session's frames so that a later process can measure the gap to its own first
    # frame (`run --resume`). None from a source that does not say; it means nothing for a file.
    captured: tuple[float, float] | None = None


def capture_clock() -> tuple[float, float]:
    return time.time(), time.monotonic()


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


class FfmpegSource:
    """Sample frames from anything ffmpeg can open.

    start_s:   seek before decoding (fast, keyframe based, then exact).
    realtime:  pace reading at the source's native rate (simulates a live feed from a file).
    hwaccel:   use VideoToolbox decoding on macOS; falls back to software if ffmpeg refuses.
               Other systems decode in software.
    """

    def __init__(
        self,
        url: str | Path,
        *,
        fps: float = 2.0,
        width: int = 1920,
        height: int = 1080,
        start_s: float = 0.0,
        duration_s: float | None = None,
        realtime: bool = False,
        hwaccel: bool = True,
    ) -> None:
        self.url = str(url)
        self.fps = fps
        self.width = width
        self.height = height
        self.start_s = start_s
        self.duration_s = duration_s
        self.realtime = realtime
        self.hwaccel = hwaccel and sys.platform == "darwin"
        self._proc: subprocess.Popen[bytes] | None = None
        self._cancelled = False

    def _command(self, hwaccel: bool) -> list[str]:
        cmd = [ffmpeg_exe(), "-loglevel", "error", "-nostdin"]
        if hwaccel:
            cmd += ["-hwaccel", "videotoolbox"]
        if self.realtime:
            cmd += ["-re"]
        if self.start_s > 0:
            cmd += ["-ss", f"{self.start_s:.3f}"]
        cmd += ["-i", self.url]
        if self.duration_s is not None:
            cmd += ["-t", f"{self.duration_s:.3f}"]
        # Letterbox to the working size so other aspect ratios keep their geometry.
        vf = (
            f"fps={self.fps},scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
            f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2"
        )
        cmd += ["-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        return cmd

    def __iter__(self) -> Iterator[Frame]:
        size = self.width * self.height * 3
        attempts = [True, False] if self.hwaccel else [False]
        self._cancelled = False
        for attempt, hw in enumerate(attempts):
            proc = subprocess.Popen(
                self._command(hw), stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=size
            )
            self._proc = proc
            # Only the last lines of what ffmpeg says are kept, however much it says.
            tail: deque[bytes] = deque(maxlen=12)
            drain = threading.Thread(target=_drain, args=(proc.stderr, tail), daemon=True)
            drain.start()
            assert proc.stdout is not None
            index = 0
            code = None
            try:
                while True:
                    buf = proc.stdout.read(size)
                    if len(buf) < size:
                        break
                    image = np.frombuffer(buf, dtype=np.uint8).reshape(self.height, self.width, 3)
                    yield Frame(index, self.start_s + index / self.fps, image, capture_clock())
                    index += 1
                code = proc.wait()  # reached only when the stream ended by itself
            finally:
                self.close()
                drain.join(timeout=1.0)
            if self._cancelled:
                return  # stopped on purpose: not a failure
            last = attempt == len(attempts) - 1
            if index == 0 and not last:
                continue  # hardware decoding gave nothing: try software
            if code not in (0, None):
                lines = [redact(x.decode(errors="replace").rstrip()) for x in tail]
                detail = "\n".join(lines).strip()[-1500:]
                raise SourceError(
                    f"ffmpeg ended with code {code} after {index} frames from "
                    f"{redact(self.url)}" + (f": {detail}" if detail else "")
                )
            return

    def cancel(self) -> None:
        """Stop from another thread: ends a read that is blocked waiting for the stream."""
        self._cancelled = True
        self.close()

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def _drain(stream, tail: deque) -> None:
    # At most 2,000 bytes are held per read, however long a line ffmpeg writes.
    for line in iter(lambda: stream.readline(2000), b""):
        tail.append(line)
    stream.close()


def redact(text: str) -> str:
    """Remove what a URL may carry as a secret: user info, query string and fragment."""
    return re.sub(r"(\w+://)(?:[^/\s@]+@)?([^/\s?#]+)([^\s?#]*)(?:[?#]\S*)?", r"\1\2\3", text)


class DeviceSource:
    """A capture device opened with OpenCV (AVFoundation on macOS, DirectShow on
    Windows, where the OBS Virtual Camera is known only to DirectShow)."""

    def __init__(self, device: int, *, fps: float = 2.0, width: int = 1920, height: int = 1080):
        self.device = device
        self.fps = fps
        self.width = width
        self.height = height

    def __iter__(self) -> Iterator[Frame]:
        import cv2

        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.device, backend)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not cap.isOpened():
            raise SourceError(f"capture device {self.device} could not be opened")
        self._cancelled = False
        start = time.monotonic()
        period = 1.0 / self.fps
        next_due = start
        index = 0
        try:
            while not self._cancelled:
                ok, image = cap.read()
                if not ok:
                    if self._cancelled:
                        break
                    # A device has no end: a read that fails is a failure, not a finish.
                    raise SourceError(
                        f"capture device {self.device} stopped delivering frames after {index}"
                    )
                now = time.monotonic()
                if now < next_due:
                    continue  # drain the device buffer so frames stay fresh
                next_due = max(next_due + period, now)
                if image.shape[1] != self.width or image.shape[0] != self.height:
                    image = cv2.resize(image, (self.width, self.height))
                yield Frame(index, now - start, image, (time.time(), now))
                index += 1
        finally:
            cap.release()

    def cancel(self) -> None:
        self._cancelled = True


BACKLOG_FRAMES = 90  # 1080p frames held while the state is rebuilt: about 560 MB at most


class LiveBuffer:
    """Reads a live source from the moment it is made, so that the frames arriving while the
    process loads its readers and rebuilds a resumed session are kept, not lost.

    `backlog()` hands out the frames waiting, oldest first, and returns when none is waiting;
    iterating then gives frames as they arrive. At most `max_frames` wait: when the consumer is
    further behind than that, the oldest is dropped and counted, which the timeline shows as
    the gap it is. `offset` is added to every frame's time on the way out: a capture starts
    its own time near zero, a resumed session continues the stored one."""

    def __init__(self, source, *, max_frames: int = BACKLOG_FRAMES) -> None:
        self.source = source
        self.max_frames = max_frames
        self.offset = 0.0
        self.dropped = 0
        self._first_v: float | None = None  # the capture's own time at its first frame
        self._lead = (float("inf"), float("inf"))  # least (clock - own time) seen, per clock
        self._frames: deque[Frame] = deque()
        self._cond = threading.Condition()
        self._done = False
        self._stop = False
        self._failure: BaseException | None = None
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        try:
            for frame in self.source:
                if frame.captured is None:
                    frame = replace(frame, captured=capture_clock())
                with self._cond:
                    if self._stop:
                        break
                    if self._first_v is None:
                        self._first_v = frame.video_time_s
                    assert frame.captured is not None
                    wall, mono = (c - frame.video_time_s for c in frame.captured)
                    self._lead = (min(self._lead[0], wall), min(self._lead[1], mono))
                    if len(self._frames) >= self.max_frames:
                        self._frames.popleft()
                        self.dropped += 1
                    self._frames.append(frame)
                    self._cond.notify_all()
        except Exception as exc:  # raised to the consumer: a lost device is not a clean end
            self._failure = exc
        finally:
            with self._cond:
                self._done = True
                self._cond.notify_all()

    def wait_first(self, timeout_s: float) -> tuple[float, tuple[float, float]] | None:
        """The first frame's own time and the clocks at its capture, once there is one. None
        if the source ended, or gave nothing in `timeout_s`; a source that failed raises its
        error. A decoder hands out its first frames late and then catches up, so the clocks
        are taken from the frame read soonest after its own time, counted back to the first:
        never earlier than the first frame was really shown, and as close to it as is known."""
        with self._cond:
            end = time.monotonic() + timeout_s
            while not self._cond.wait_for(lambda: self._first_v is not None or self._done, 0.5):
                if time.monotonic() >= end:
                    break
            if self._first_v is None:
                if self._failure is not None:
                    raise self._failure
                return None
            v = self._first_v
            return v, (v + self._lead[0], v + self._lead[1])

    def _out(self, frame: Frame) -> Frame:
        return replace(frame, video_time_s=frame.video_time_s + self.offset)

    def backlog(self) -> Iterator[Frame]:
        """Ends when nothing waits, or after twice the frames that waited at first: a consumer
        slower than the source would never empty it, and must go on with the newest frame."""
        with self._cond:
            left = 2 * len(self._frames)
        while left > 0:
            with self._cond:
                if not self._frames:
                    return
                frame = self._out(self._frames.popleft())
            left -= 1
            yield frame

    def __iter__(self) -> Iterator[Frame]:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._frames or self._done)
                if not self._frames:
                    if self._failure is not None:
                        raise self._failure
                    return
                frame = self._out(self._frames.popleft())
            yield frame

    def cancel(self) -> None:
        with self._cond:
            self._stop = True
        cancel = getattr(self.source, "cancel", None) or getattr(self.source, "close", None)
        if cancel is not None:
            cancel()
        self._thread.join(timeout=3.0)


def camera_names() -> list[str]:
    """Windows: the names of the cameras, in the order of their `device:<n>` numbers. Both
    ffmpeg and OpenCV list them as DirectShow does."""
    out = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
        capture_output=True,
        timeout=20,
    ).stderr.decode(errors="replace")
    return parse_cameras(out)


AUDIO_INPUT = "{33D9A762-90C8-11D0-BD43-00A0C911CE86}"  # DirectShow's category of microphones


def parse_cameras(listing: str) -> list[str]:
    """ffmpeg marks a camera `(video)`, or `(none)` when it could not ask it what it gives. A
    microphone can be `(none)` too: only its second line, the device path, tells it apart."""
    entry = r'"([^"\n]+)" \(([^)\n]*)\)(?:\s+\[[^\]\n]*\]\s+Alternative name "([^"\n]*)")?'
    return [
        name
        for name, kind, path in re.findall(entry, listing)
        if ("video" in kind or kind == "none") and AUDIO_INPUT not in path.upper()
    ]


def open_source(spec: str, **kwargs) -> FfmpegSource | DeviceSource:
    """`device:0` opens a capture device; anything else goes to ffmpeg."""
    if spec.startswith("device:"):
        kwargs.pop("start_s", None)
        kwargs.pop("duration_s", None)
        kwargs.pop("realtime", None)
        kwargs.pop("hwaccel", None)
        return DeviceSource(int(spec.split(":", 1)[1]), **kwargs)
    return FfmpegSource(spec, **kwargs)

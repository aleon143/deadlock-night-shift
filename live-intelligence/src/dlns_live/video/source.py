"""Frame sources.

`FfmpegSource` decodes a file, an HTTP(S) URL or an HLS playlist through the ffmpeg binary
bundled with imageio-ffmpeg and samples at a fixed rate, so a 60 fps broadcast costs the same
as a 2 fps one downstream. `DeviceSource` reads a capture device (for example the OBS Virtual
Camera) through OpenCV. Both yield `Frame`s with the source timestamp of the frame, which is
kept distinct from the game clock and from wall time everywhere else in the project.
"""

from __future__ import annotations

import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np


class SourceError(RuntimeError):
    """The decoder or the capture device failed: the frames did not simply run out."""


@dataclass(frozen=True)
class Frame:
    index: int  # sequence number within this run of the source
    video_time_s: float  # position in the source video (or seconds since capture start)
    image: np.ndarray  # BGR, height x width x 3


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


class FfmpegSource:
    """Sample frames from anything ffmpeg can open.

    start_s:   seek before decoding (fast, keyframe based, then exact).
    realtime:  pace reading at the source's native rate (simulates a live feed from a file).
    hwaccel:   use VideoToolbox decoding on macOS; falls back to software if ffmpeg refuses.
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
        self.hwaccel = hwaccel
        self._proc: subprocess.Popen[bytes] | None = None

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
        for attempt, hw in enumerate(attempts):
            # stderr goes to a file, not a pipe: nothing reads it while frames flow.
            with tempfile.TemporaryFile() as errors:
                self._proc = subprocess.Popen(
                    self._command(hw), stdout=subprocess.PIPE, stderr=errors, bufsize=size
                )
                assert self._proc.stdout is not None
                index = 0
                code = None
                try:
                    while True:
                        buf = self._proc.stdout.read(size)
                        if len(buf) < size:
                            break
                        image = np.frombuffer(buf, dtype=np.uint8).reshape(
                            self.height, self.width, 3
                        )
                        yield Frame(index, self.start_s + index / self.fps, image)
                        index += 1
                    code = self._proc.wait()  # reached only when the stream ended by itself
                finally:
                    self.close()
                errors.seek(0)
                detail = errors.read()[-2000:].decode(errors="replace").strip()
            last = attempt == len(attempts) - 1
            if index == 0 and not last:
                continue  # hardware decoding gave nothing: try software
            if code not in (0, None):
                raise SourceError(
                    f"ffmpeg ended with code {code} after {index} frames from {self.url!r}"
                    + (f": {detail}" if detail else "")
                )
            return

    def close(self) -> None:
        if self._proc is not None:
            if self._proc.poll() is None:
                self._proc.kill()
            self._proc.wait()
            self._proc = None


class DeviceSource:
    """A capture device opened with OpenCV (AVFoundation on macOS), e.g. OBS Virtual Camera."""

    def __init__(self, device: int, *, fps: float = 2.0, width: int = 1920, height: int = 1080):
        self.device = device
        self.fps = fps
        self.width = width
        self.height = height

    def __iter__(self) -> Iterator[Frame]:
        import cv2

        cap = cv2.VideoCapture(self.device)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not cap.isOpened():
            raise RuntimeError(f"capture device {self.device} could not be opened")
        start = time.monotonic()
        period = 1.0 / self.fps
        next_due = start
        index = 0
        try:
            while True:
                ok, image = cap.read()
                if not ok:
                    break
                now = time.monotonic()
                if now < next_due:
                    continue  # drain the device buffer so frames stay fresh
                next_due = max(next_due + period, now)
                if image.shape[1] != self.width or image.shape[0] != self.height:
                    image = cv2.resize(image, (self.width, self.height))
                yield Frame(index, now - start, image)
                index += 1
        finally:
            cap.release()


def open_source(spec: str, **kwargs) -> FfmpegSource | DeviceSource:
    """`device:0` opens a capture device; anything else goes to ffmpeg."""
    if spec.startswith("device:"):
        kwargs.pop("start_s", None)
        kwargs.pop("duration_s", None)
        kwargs.pop("realtime", None)
        kwargs.pop("hwaccel", None)
        return DeviceSource(int(spec.split(":", 1)[1]), **kwargs)
    return FfmpegSource(spec, **kwargs)

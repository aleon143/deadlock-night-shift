"""The real launcher and the real analyzer on a live stream made here, on any system: the
analyzer is killed and must come back on the same session, and Ctrl-C must end everything."""

import http.server
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest
from helpers import alive

from dlns_live import live, process
from dlns_live.video.source import ffmpeg_exe, parse_cameras


@pytest.fixture
def stream():
    """A broadcast without a game: each request gets a moving test picture in real time."""
    encoders = []

    class Broadcast(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            p = subprocess.Popen(
                [ffmpeg_exe(), "-loglevel", "error", "-nostdin", "-re", "-f", "lavfi", "-i",
                 "testsrc=size=640x360:rate=10", "-g", "10", "-c:v", "libx264", "-preset",
                 "ultrafast", "-tune", "zerolatency", "-f", "mpegts", "-"],
                stdout=subprocess.PIPE,
            )  # fmt: skip
            encoders.append(p)
            try:
                while data := p.stdout.read1(65536):
                    self.wfile.write(data)
            except OSError:
                pass  # the reader is gone
            finally:
                p.kill()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Broadcast)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/live.ts"
    for p in encoders:
        p.kill()
    server.shutdown()


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def test_the_launcher_brings_a_killed_analyzer_back_and_ends_cleanly(tmp_path, stream):
    port, log = free_port(), tmp_path / "log"
    # The analyzer says its process ID in the log through this file, put before the package.
    (tmp_path / "sitecustomize.py").write_text(
        "import os, sys\n"
        "if '--stop-with-parent' in getattr(sys, 'orig_argv', []):\n"
        "    print('analyzer', os.getpid(), flush=True)\n",
        encoding="utf-8",
    )
    path = os.pathsep.join(filter(None, [str(tmp_path), os.environ.get("PYTHONPATH")]))
    text = lambda: log.read_text(encoding="utf-8", errors="replace")  # noqa: E731

    def wait(what, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if found := what():
                return found
            assert launcher.poll() is None, text()
            time.sleep(0.2)
        pytest.fail(f"nothing in {seconds} s:\n{text()}")

    def published():
        return ((live.health("127.0.0.1", port) or {}).get("bus") or {}).get("published")

    with log.open("w", encoding="utf-8") as out:
        launcher = subprocess.Popen(
            [sys.executable, "-m", "dlns_live.live", "--source", stream, "--port", str(port),
             "--db", str(tmp_path / "live.sqlite")],
            stdout=out, stderr=out, env={**os.environ, "PYTHONPATH": path, "PYTHONUNBUFFERED": "1"},
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if process.WINDOWS else 0,
        )  # fmt: skip
    try:
        wait(lambda: (published() or 0) >= 3, 150)
        first = int(re.findall(r"analyzer (\d+)", text())[-1])
        os.kill(first, signal.SIGTERM if process.WINDOWS else signal.SIGKILL)
        wait(lambda: "starting it again" in text(), 30)
        wait(lambda: re.findall(r"analyzer (\d+)", text())[-1] != str(first), 60)
        wait(lambda: "the feed went unread for" in text() or "stream starts again" in text(), 90)
        wait(lambda: (published() or 0) >= 3, 90)
        second = int(re.findall(r"analyzer (\d+)", text())[-1])
        began = time.monotonic()
        process.ask_to_stop(launcher)
        assert launcher.wait(30) == 0, text()
        assert time.monotonic() - began < live.STOP_WAIT_S, "it had to be killed:\n" + text()
    finally:
        process.kill_tree(launcher) if process.WINDOWS else launcher.kill()
    assert "frames=" in text()  # the analyzer closed its session itself
    assert not alive(second)
    sessions = set(re.findall(r"source=(\S+) reader=(\S+)", text()))
    assert len(sessions) == 1, sessions


def test_cameras_are_named_in_order():
    listing = """[dshow @ 0001] "Integrated Camera" (video)
[dshow @ 0001]   Alternative name "@device_pnp_x"
[dshow @ 0001] "OBS Virtual Camera" (none)
[dshow @ 0001]   Alternative name "@device_sw_y"
[dshow @ 0001] "Microphone (Realtek Audio)" (audio)
[dshow @ 0001]   Alternative name "@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\\wave_1"
[dshow @ 0001] "Busy microphone" (none)
[dshow @ 0001]   Alternative name "@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\\wave_2"
[in#0 @ 0002] Error opening input: Immediate exit requested
"""
    assert parse_cameras(listing) == ["Integrated Camera", "OBS Virtual Camera"]
    assert json.dumps(parse_cameras("")) == "[]"

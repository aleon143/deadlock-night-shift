"""`dlns_live.live`: the analyzer is started, watched and started again on the same session. The
analyzer here is a small script that plays a part: no camera, model or service."""

import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest
from helpers import alive

from dlns_live import live, process
from dlns_live.db.store import Store
from dlns_live.run import origin_for

SOURCE = "device:7"
ACTOR = textwrap.dedent(
    """
    import json, sys, time
    log, count, part = sys.argv[1:4]
    with open(log, "a") as f: f.write(json.dumps(sys.argv[4:]) + "\\n")
    if part == "dies": sys.exit(3)
    for k in range(1, 10_000):
        with open(count, "w") as f: f.write(str(k))
        time.sleep(0.02)
        if part == "crashes" and k == 15: sys.exit(1)
        if part == "crashes at once" and k == 2: sys.exit(1)
        if part == "ends" and k == 15: sys.exit(0)
        if part == "hangs" and k == 15: time.sleep(600)
    """
)


@pytest.fixture
def play(tmp_path):
    """Runs a supervisor whose analyzer plays `parts` in turn; returns the starts it saw."""
    db, log, count = tmp_path / "live.sqlite", tmp_path / "log", tmp_path / "count"

    def store_frame(session, source, ago=1.0):
        s = Store(db)
        s.add_source(session, live.source_id_for(source)[1], None)
        s.set_origin(session, origin_for(source))
        s.put_observation({
            "source_id": session, "video_time_ms": 5000, "run_id": "r", "processed_at": "2026",
            "match_key": None, "in_game": 0, "clock_status": None, "game_time_s": None,
            "payload": "{}",
        })  # fmt: skip
        s.put_capture_clock(session, 5.0, time.time() - ago, time.monotonic() - ago)
        s.close()

    def go(
        parts,
        *,
        source_works=True,
        end_wait_s=0.0,
        over=False,
        source=SOURCE,
        stores=True,
        ago=1.0,
        resume=False,
    ):
        waits, children = [], []

        def command(session, resume):
            count.unlink(missing_ok=True)
            part = parts[len(children)]
            children.append(session)
            if stores:
                store_frame(session, source, ago)
            return [sys.executable, "-c", ACTOR, str(log), str(count), part, session, str(resume)]

        def published():
            text = count.read_text() if count.exists() else ""
            return int(text) if text else None

        works = source_works if callable(source_works) else lambda: source_works
        s = live.Supervisor(
            source, db, command, published, source_works=works,
            sleep=lambda x: (waits.append(x) if x != 0.01 else None, time.sleep(min(x, 0.01))),
            poll_s=0.01, stall_s=1.0, end_wait_s=end_wait_s, steady_s=0.1, start_s=5.0,
            resume_start_s=5.0, over=lambda: over,
        )  # fmt: skip
        assert s.run(resume) == 0 and s.child is None
        return [json.loads(x) for x in log.read_text().splitlines()], waits

    return go


def test_a_crash_is_followed_at_once_by_a_resume_of_the_same_session(play, capsys):
    starts, waits = play(["crashes", "crashes", "ends"])
    session = starts[0][0]
    assert starts == [[session, "False"], [session, "True"], [session, "True"]]
    assert waits == [0.0, 0.0]
    assert "stopped with code 1; starting it again" in capsys.readouterr().out


def test_an_analyzer_that_hangs_is_killed_and_resumed(play, capsys):
    starts, _ = play(["hangs", "ends"])
    assert [r for _, r in starts] == ["False", "True"] and starts[0][0] == starts[1][0]
    assert "published nothing for " in capsys.readouterr().out


@pytest.mark.parametrize(
    "answers, seconds", [(lambda t: True, 3.0), (lambda t: False, 1.0), (lambda t: t < 2.0, 2.0)]
)
def test_a_slow_read_without_a_game_gets_more_time(tmp_path, monkeypatch, answers, seconds):
    """A slower PC takes longer than 5 s for the first draft panel (Claude r5 #1). A process that
    is frozen, or leaves that read, does not answer so: it gets the usual limit."""
    now = [0.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])
    s = live.Supervisor(
        SOURCE, tmp_path / "x", lambda *_: [], lambda: 7, source_works=lambda: True,
        sleep=lambda x: now.__setitem__(0, now[0] + 0.1), stall_s=1.0, slow_read_s=3.0,
        slow_read=lambda: answers(now[0]),
    )  # fmt: skip
    s.child = type("Child", (), {"poll": lambda self: None})()
    assert s.watch(False)[0].startswith("published nothing")
    assert now[0] == pytest.approx(seconds, abs=0.25)


def test_a_slow_read_that_ends_between_two_looks_is_not_a_hang(tmp_path, monkeypatch):
    """Both values come from one answer; whatever the moment of the look (Claude r6 #3)."""
    now = [0.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])

    def ask():
        t = now[0]  # reads for 6 s, then publishes every second
        now[0] += 0.02
        return {"bus": {"published": 7 + max(0, int(t - 5)), "slow_read": t < 6}}

    for i in range(200):
        now[0] = i * 0.0026
        published, slow_read = live.one_answer(ask)
        s = live.Supervisor(
            SOURCE, tmp_path / "x", lambda *_: [], published, source_works=lambda: True,
            sleep=lambda x: now.__setitem__(0, now[0] + x), stall_s=5.0, slow_read=slow_read,
        )  # fmt: skip
        s.child = type("Child", (), {"poll": lambda self: 0 if now[0] > 12 else None})()
        assert s.watch(False)[0] == "ended"


@pytest.mark.parametrize("silent, killed", [(1, False), (2, True)])
def test_one_request_without_an_answer_does_not_end_a_slow_read(
    tmp_path, monkeypatch, silent, killed
):
    """Claude r7 #5: a busy PC answers late once. Two in a row are a hang."""
    now = [0.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])
    left = [silent]

    def ask():
        if now[0] > 7 and left[0]:
            left[0] -= 1
            now[0] += 2.0
            return None
        return {"bus": {"published": 7 + max(0, int(now[0] - 11)), "slow_read": now[0] < 12}}

    published, slow_read = live.one_answer(ask)
    s = live.Supervisor(
        SOURCE, tmp_path / "x", lambda *_: [], published, source_works=lambda: True,
        sleep=lambda x: now.__setitem__(0, now[0] + x), stall_s=5.0, slow_read=slow_read,
    )  # fmt: skip
    s.child = type("Child", (), {"poll": lambda self: 0 if now[0] > 20 else None})()
    assert s.watch(False)[0].startswith("published nothing") == killed


def test_the_message_names_the_time_that_passed(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live.time, "monotonic", lambda: now[0])
    s = live.Supervisor(
        SOURCE, tmp_path / "x", lambda *_: [], lambda: 7, source_works=lambda: True,
        sleep=lambda x: now.__setitem__(0, now[0] + x), stall_s=5.0, slow_read=lambda: True,
    )  # fmt: skip
    s.child = type("Child", (), {"poll": lambda self: None})()
    assert s.watch(False)[0] in ("published nothing for 30 s", "published nothing for 31 s")


def test_a_reader_that_does_not_exist_is_refused(capsys):
    with pytest.raises(SystemExit):
        live.main(["--source", SOURCE, "--check", "--", "--reader", "bogus"])
    assert "invalid choice" in capsys.readouterr().err


def test_a_start_that_stored_nothing_is_simply_repeated(play):
    starts, waits = play(["dies", "dies", "ends"], stores=False)
    assert [r for _, r in starts] == ["False"] * 3 and len({s for s, _ in starts}) == 1
    assert waits == [1.0, 2.0]


@pytest.mark.parametrize("part", ["dies", "crashes at once"])
def test_a_session_that_cannot_be_resumed_is_given_up_for_a_new_one(play, capsys, part):
    starts, waits = play(["crashes", part, part, part, "ends"])
    assert [r for _, r in starts] == ["False", "True", "True", "True", "False"]
    assert len({s for s, _ in starts[:4]}) == 1 and starts[4][0] != starts[0][0]
    assert waits == [0.0, 1.0, 2.0, 5.0]
    assert "could not be resumed 3 times" in capsys.readouterr().out


def test_a_source_that_is_off_never_costs_the_session(play, capsys):
    starts, _ = play(["crashes", *["dies"] * 6, "ends"], source_works=False)
    assert len({s for s, _ in starts}) == 1
    assert [r for _, r in starts[1:]] == ["True"] * 7
    assert "is OBS running" in capsys.readouterr().out


def test_a_session_too_old_to_resume_is_followed_by_a_new_one(play, capsys):
    starts, _ = play(["crashes", "ends"], ago=31 * 60.0)
    assert starts[0][0] != starts[1][0] and starts[1][1] == "False"
    assert "31 minutes old" in capsys.readouterr().out


def test_a_stream_that_comes_back_goes_on_with_the_session(play, capsys):
    answers = iter([False, False, True])  # then gone for good
    starts, _ = play(["ends", "ends"], source_works=lambda: next(answers, False), end_wait_s=0.5)
    assert [r for _, r in starts] == ["False", "True"] and starts[0][0] == starts[1][0]
    assert "it did not come back: done" in capsys.readouterr().out


def test_a_playlist_that_ended_but_stays_up_is_given_up(play, capsys):
    # The source always answers, and every run gives the same last seconds.
    starts, waits = play(["ends"] * 200, end_wait_s=2.0)
    assert 1 < len(starts) < 20 and waits[:4] == [0.0, 1.0, 0.0, 2.0]
    assert "it did not come back: done" in capsys.readouterr().out


def test_a_stream_that_stands_still_is_given_up_but_a_camera_is_not(play, capsys):
    url = "http://127.0.0.1:9/live.m3u8"
    starts, _ = play(["hangs"] * 50, end_wait_s=3.0, source=url)
    assert 2 <= len(starts) <= 4 and "stands still: done" in capsys.readouterr().out
    # One stall, then a run that works: the broadcast goes on.
    starts, _ = play(["hangs", "ends"], source=url)
    assert starts[-1][1] == "True" and "stands still" not in capsys.readouterr().out
    before = len(starts)
    starts, _ = play(["hangs"] * 5 + ["ends"], end_wait_s=0.0)
    assert len(starts) - before == 6


def test_a_broadcast_that_says_it_is_over_is_not_waited_for(play, capsys):
    starts, _ = play(["ends"], end_wait_s=60.0, over=True)
    assert len(starts) == 1 and "the broadcast is over" in capsys.readouterr().out


@pytest.mark.parametrize("last, over", [("#EXT-X-ENDLIST", True), ("", False)])
def test_playlist_over_reads_the_end_marker(tmp_path, last, over):
    import functools
    import http.server
    import threading

    media = "#EXTM3U\n#EXTINF:5,\na.ts\n" + last
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "media.m3u8").write_text(media)
    (tmp_path / "master.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nv/media.m3u8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(tmp_path))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        at = f"http://127.0.0.1:{server.server_address[1]}"
        assert live.playlist_over(f"{at}/v/media.m3u8") is over
        assert live.playlist_over(f"{at}/master.m3u8") is over
        assert not live.playlist_over(f"{at}/none.m3u8")
        server.shutdown()
    assert not live.playlist_over("device:2")


@pytest.mark.parametrize(
    "reply",
    [b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\n#EXTM3U", b"nonsense\r\n\r\n"],
)
def test_a_broken_playlist_reply_is_no_end(reply):
    import socket
    import threading

    with socket.create_server(("127.0.0.1", 0)) as server:

        def answer():
            conn, _ = server.accept()
            with conn:
                conn.recv(4096)
                conn.sendall(reply)

        threading.Thread(target=answer, daemon=True).start()
        assert not live.playlist_over(f"http://127.0.0.1:{server.getsockname()[1]}/x.m3u8")


@pytest.mark.parametrize("output", [None, subprocess.PIPE])  # a pipe breaks with the launcher
def test_an_analyzer_stops_when_its_launcher_is_gone(tmp_path, output):
    child = (
        "import os, sys, time\n"
        "from dlns_live.process import follow_parent\n"
        "follow_parent(int(sys.argv[1]))\n"
        f"open({str(tmp_path / 'pid')!r}, 'w').write(str(os.getpid()))\n"
        "try:\n    time.sleep(60)\nexcept KeyboardInterrupt:\n"
        f"    open({str(tmp_path / 'said')!r}, 'w').write('stopped')\n"
    )
    launcher = (
        "import os, sys, time\n"
        "from dlns_live import process\n"
        f"process.start([sys.executable, '-c', {child!r}, str(os.getpid())])\n"
        "time.sleep(60)"
    )
    p = subprocess.Popen([sys.executable, "-c", launcher], stdout=output, stderr=output)
    end = time.monotonic() + 60
    while not (tmp_path / "pid").exists() and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.3)
    p.kill()
    if output:
        p.stdout.close()
        p.stderr.close()
    p.wait()
    while not (tmp_path / "said").exists() and time.monotonic() < end:
        time.sleep(0.05)
    assert (tmp_path / "said").read_text() == "stopped"


def test_a_hanging_camera_analyzer_is_replaced_within_the_kill_count_limit():
    from dlns_live.engine.engine import GAP_BREAKS_KILLS_S

    # Measured with OBS: a freeze costs 5.6 s on top of the limit, and a healthy analyzer once
    # published nothing for 4.36 s (the first draft panel); the launcher looks every 0.5 s.
    assert live.STALL_S["device"] + 5.6 + 1.0 < GAP_BREAKS_KILLS_S
    assert live.STALL_S["device"] > 4.36 + 0.5


def test_ctrl_c_stops_the_analyzer_too(tmp_path):
    out = tmp_path / "said"
    code = f"""
import time
from dlns_live.process import follow_parent
follow_parent({os.getpid()})
open({str(tmp_path / "up")!r}, "w").close()
try:
    time.sleep(600)
except KeyboardInterrupt:
    open({str(out)!r}, "w").write("stopped")
"""
    waited = []

    def sleep(_):
        time.sleep(0.02)
        if (tmp_path / "up").exists() and not waited:
            waited.append(1)
            raise KeyboardInterrupt

    s = live.Supervisor(
        SOURCE, tmp_path / "db.sqlite", lambda *_: [sys.executable, "-c", code], lambda: None,
        source_works=lambda: True, sleep=sleep,
    )  # fmt: skip
    assert s.run() == 0 and out.read_text() == "stopped" and s.child is None


# --- checks ---------------------------------------------------------------------------------


@pytest.fixture
def set_up(monkeypatch, tmp_path):
    monkeypatch.setattr(live, "probe", lambda source, **_: (True, "a picture"))
    monkeypatch.setattr(live, "port_free", lambda host, port: True)
    monkeypatch.setattr(live, "load_win_model", lambda name: None)
    monkeypatch.setattr(live, "load_minimap", lambda: None)
    monkeypatch.setattr(live, "build_reader", lambda name: None)
    started = []
    monkeypatch.setattr(live.Supervisor, "run", lambda self, resume: started.append(resume) or 0)
    monkeypatch.setattr(signal, "signal", lambda *a: None)
    args = ["--source", SOURCE, "--db", str(tmp_path / "live.sqlite")]
    return lambda *more: (live.main([*args, *more]), started)


def test_nothing_starts_when_a_check_fails(set_up, monkeypatch, capsys):
    monkeypatch.setattr(live, "probe", lambda source, **_: (False, "no frame in 20 s"))
    assert set_up() == (1, [])
    assert "FAIL  source: no frame in 20 s" in capsys.readouterr().out


def test_a_busy_port_is_named_and_the_source_is_left_alone(set_up, monkeypatch, capsys):
    monkeypatch.setattr(live, "port_free", lambda host, port: False)
    monkeypatch.setattr(live, "probe", lambda source, **_: pytest.fail("source opened"))
    assert set_up() == (1, [])
    assert "is an analyzer running?" in capsys.readouterr().out


def test_check_only_and_warnings_do_not_stop_a_start(set_up, capsys):
    assert set_up("--check") == (0, [])
    assert set_up() == (0, [False])
    assert "warn  model: none found" in capsys.readouterr().out


def test_the_reader_that_will_be_used_is_the_one_checked(set_up, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(live, "build_reader", asked.append)
    assert set_up("--", "--reader", "portable")[0] == 0 and asked == ["portable"]

    def missing(name):
        raise SystemExit("--reader hybrid cannot be used here")

    monkeypatch.setattr(live, "build_reader", missing)
    assert set_up("--", "--reader=hybrid")[0] == 1
    assert "FAIL  text" in capsys.readouterr().out


def test_the_self_test_needs_no_camera_but_a_model_and_every_reader(set_up, monkeypatch, capsys):
    monkeypatch.setattr(live, "probe", lambda source, **_: pytest.fail("source opened"))
    assert live.main(["--self-test"]) == 1  # no model
    monkeypatch.setattr(live, "load_win_model", lambda name: type("M", (), {"model_version": "x"}))
    assert live.main(["--self-test"]) == 0
    assert "ok    screen: readers portraits, killfeed" in capsys.readouterr().out

    def broken():
        raise FileNotFoundError("arrow.png")

    monkeypatch.setitem(live.extra_readers.BUILDERS, "killfeed", broken)
    assert live.main(["--self-test"]) == 1
    assert "FAIL  screen: killfeed cannot be loaded: arrow.png" in capsys.readouterr().out
    # One that is switched off does not stop a start (Claude r8 #2).
    monkeypatch.setattr(live, "probe", lambda source, **_: (True, "a picture"))
    assert set_up("--check")[0] == 1
    assert set_up("--check", "--", "--skip", "scene", "killfeed")[0] == 0
    assert set_up("--check", "--", "--no-extras")[0] == 0


def test_resume_needs_a_session(set_up, capsys):
    assert set_up("--resume") == (1, [])
    assert "nothing to resume" in capsys.readouterr().out


@pytest.mark.parametrize("option", ["--source-id", "--resume", "--db=x", "--fre", "--port"])
def test_options_the_launcher_sets_are_refused_after_the_dashes(set_up, option):
    with pytest.raises(SystemExit):
        set_up("--", option)
    assert set_up("--", "--no-minimap", "--skip", "draft") == (0, [False])


def test_a_named_session_is_the_one_supervised(set_up, monkeypatch, capsys):
    named = []
    monkeypatch.setattr(live.Supervisor, "run", lambda self, resume: named.append(self.session))
    set_up("--source-id", "finals")
    assert named == ["finals"]
    monkeypatch.setattr(live, "stored", lambda db, session: True)
    assert set_up("--source-id", "finals")[0] == 1 and named == ["finals"]
    assert "Add --resume to go on" in capsys.readouterr().out


def test_a_video_file_is_refused(tmp_path):
    (tmp_path / "game.mp4").write_bytes(b"x")
    with pytest.raises(SystemExit):
        live.main(["--source", str(tmp_path / "game.mp4")])


def test_probe_reports_what_the_source_gives(monkeypatch):
    import numpy as np

    from dlns_live.video.source import Frame

    class Feed:
        def __init__(self, level):
            self.level = level

        def __iter__(self):
            if self.level is None:
                raise RuntimeError("no such device")
            yield Frame(0, 0.0, np.full((4, 4, 3), self.level, dtype=np.uint8))

        def cancel(self):
            pass

    for level, expected in ((90, (True, "a picture")), (None, (False, "no such device"))):
        monkeypatch.setattr(live, "open_source", lambda s, fps, level=level: Feed(level))
        assert live.probe(SOURCE) == expected
    monkeypatch.setattr(live, "open_source", lambda s, fps: Feed(0))
    ok, text = live.probe(SOURCE)
    assert ok and "black" in text


def test_a_camera_that_is_off_is_noticed_by_its_still_picture(monkeypatch, tmp_path, capsys):
    """OBS's Virtual Camera gives a logo when it is off, which passed for the game."""
    import numpy as np

    from dlns_live.video.source import Frame

    monkeypatch.setattr(live, "port_free", lambda host, port: True)
    monkeypatch.setattr(live, "load_win_model", lambda name: None)
    monkeypatch.setattr(live, "load_minimap", lambda: None)
    monkeypatch.setattr(live, "build_reader", lambda name: None)

    class Feed(list):
        def cancel(self):
            pass

    def feed(*levels):
        return Feed(
            Frame(i, float(i), np.full((4, 4, 3), v, np.uint8)) for i, v in enumerate(levels)
        )

    for levels, moves, expected in (
        ((90, 90), True, live.STILL),
        ((90, 91), True, "a picture"),
        ((90,), True, "a picture"),  # a stream that ends after one frame
        ((90, 90), False, "a picture"),  # between restarts one frame is enough
    ):
        monkeypatch.setattr(live, "open_source", lambda s, fps, levels=levels: feed(*levels))
        assert live.probe(SOURCE, moves=moves) == (True, expected)
    monkeypatch.setattr(live, "open_source", lambda s, fps: feed(90, 90))
    assert (
        live.main(["--source", SOURCE, "--check", "--db", str(tmp_path / "x.sqlite")]) == 0
    )  # a still picture may be meant
    assert "warn  source: device:7 gives a picture that does not move" in capsys.readouterr().out


@pytest.mark.parametrize("how", ["killed by the launcher", "dies"])
def test_what_an_analyzer_started_ends_with_it(tmp_path, how):
    """An ffmpeg left behind would keep the stream, or the camera, open."""
    code = (
        "import os, subprocess, sys, time\n"
        "from dlns_live import process\n"
        "process.take_children_along()\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
        f"open({str(tmp_path / 'pid.part')!r}, 'w').write(str(p.pid))\n"
        f"os.replace({str(tmp_path / 'pid.part')!r}, {str(tmp_path / 'pid')!r})\n"
        + ("os._exit(1)" if how == "dies" else "time.sleep(120)")
    )
    child = process.start([sys.executable, "-c", code])
    end = time.monotonic() + 60
    while not (tmp_path / "pid").exists() and time.monotonic() < end:
        time.sleep(0.05)
    if how == "dies":
        child.wait(30)
    process.kill_tree(child)  # the launcher does this after a crash too
    child.wait(30)
    pid = int((tmp_path / "pid").read_text())
    while alive(pid) and time.monotonic() < end:
        time.sleep(0.05)
    assert not alive(pid)


def test_a_port_in_use_is_not_free():
    import socket

    with socket.create_server(("127.0.0.1", 0)) as server:
        assert not live.port_free("127.0.0.1", server.getsockname()[1])


def test_an_analyzer_started_from_the_background_still_ends_on_sigint():
    """A shell starts a background job with SIGINT ignored, and children inherit that."""
    code = (
        "import signal, time\n"
        "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
        "from dlns_live import run\n"
        "def wait(source):\n    print('ready', flush=True)\n    time.sleep(60)\n"
        "run.source_id_for = wait\n"
        "try:\n    run.main(['--source', 'device:7', '--stop-with-parent'])\n"
        "except KeyboardInterrupt:\n    print('stopped')"
    )
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if process.WINDOWS else 0
    p = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, creationflags=flags
    )
    assert p.stdout.readline() == "ready\n"
    process.ask_to_stop(p)
    try:
        assert p.communicate(timeout=20)[0] == "stopped\n"
    finally:
        p.kill()


def test_the_help_runs_as_a_module():
    out = subprocess.run(
        [sys.executable, "-m", "dlns_live.live", "--help"], capture_output=True, text=True
    )
    assert out.returncode == 0 and "--check" in out.stdout


def test_the_obs_camera_is_found_by_its_name(monkeypatch, capsys):
    monkeypatch.setattr(live.process, "WINDOWS", True)
    monkeypatch.setattr(live, "camera_names", lambda: ["Logitech", "OBS Virtual Camera"])
    assert live.obs_camera() == "device:1"
    monkeypatch.setattr(live, "camera_names", lambda: ["Logitech"])
    assert live.main(["--source", "obs"]) == 1
    assert "Cameras here: Logitech" in capsys.readouterr().out
    monkeypatch.setattr(live.process, "WINDOWS", False)
    assert live.main(["--source", "obs"]) == 1
    assert "Windows only" in capsys.readouterr().out

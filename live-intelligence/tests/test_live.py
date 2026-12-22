"""`dlns_live.live`: the analyzer is started, watched and started again on the same session. The
analyzer here is a small script that plays a part: no camera, model or service."""

import json
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from dlns_live import live
from dlns_live.db.store import Store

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

    def store_frame(session, ago=1.0):
        s = Store(db)
        s.add_source(session, "device", None)
        s.set_origin(session, SOURCE)
        s.put_observation({
            "source_id": session, "video_time_ms": 5000, "run_id": "r", "processed_at": "2026",
            "match_key": None, "in_game": 0, "clock_status": None, "game_time_s": None,
            "payload": "{}",
        })  # fmt: skip
        s.put_capture_clock(session, 5.0, time.time() - ago, time.monotonic() - ago)
        s.close()

    def go(parts, *, source_works=True, end_wait_s=0.0, stores=True, ago=1.0, resume=False):
        waits, children = [], []

        def command(session, resume):
            count.unlink(missing_ok=True)
            part = parts[len(children)]
            children.append(session)
            if stores:
                store_frame(session, ago)
            return [sys.executable, "-c", ACTOR, str(log), str(count), part, session, str(resume)]

        def published():
            text = count.read_text() if count.exists() else ""
            return int(text) if text else None

        works = source_works if callable(source_works) else lambda: source_works
        s = live.Supervisor(
            SOURCE, db, command, published, source_works=works,
            sleep=lambda x: (waits.append(x) if x != 0.01 else None, time.sleep(min(x, 0.01))),
            poll_s=0.01, stall_s=1.0, end_wait_s=end_wait_s, steady_s=0.1, start_s=5.0,
            resume_start_s=5.0,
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
    assert "published nothing for 1 s" in capsys.readouterr().out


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


def test_a_hanging_camera_analyzer_is_replaced_within_the_kill_count_limit():
    from dlns_live.engine.engine import GAP_BREAKS_KILLS_S

    assert live.STALL_S["device"] + 4.5 < GAP_BREAKS_KILLS_S  # 4.5 s: the longest measured


def test_ctrl_c_stops_the_analyzer_too(tmp_path):
    out = tmp_path / "said"
    code = f"""
import signal, sys, time
def bye(*_):
    open({str(out)!r}, "w").write("stopped"); sys.exit(0)
signal.signal(signal.SIGINT, bye)
open({str(tmp_path / "up")!r}, "w").close()
time.sleep(600)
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
    monkeypatch.setattr(live, "probe", lambda source: (True, "a picture"))
    monkeypatch.setattr(live, "port_free", lambda host, port: True)
    monkeypatch.setattr(live, "load_win_model", lambda name: None)
    monkeypatch.setattr(live, "load_minimap", lambda: None)
    started = []
    monkeypatch.setattr(live.Supervisor, "run", lambda self, resume: started.append(resume) or 0)
    monkeypatch.setattr(signal, "signal", lambda *a: None)
    args = ["--source", SOURCE, "--db", str(tmp_path / "live.sqlite")]
    return lambda *more: (live.main([*args, *more]), started)


def test_nothing_starts_when_a_check_fails(set_up, monkeypatch, capsys):
    monkeypatch.setattr(live, "probe", lambda source: (False, "no frame in 20 s"))
    assert set_up() == (1, [])
    assert "FAIL  source: no frame in 20 s" in capsys.readouterr().out


def test_a_busy_port_is_named_and_the_source_is_left_alone(set_up, monkeypatch, capsys):
    monkeypatch.setattr(live, "port_free", lambda host, port: False)
    monkeypatch.setattr(live, "probe", lambda source: pytest.fail("source opened"))
    assert set_up() == (1, [])
    assert "is an analyzer running?" in capsys.readouterr().out


def test_check_only_and_warnings_do_not_stop_a_start(set_up, capsys):
    assert set_up("--check") == (0, [])
    assert set_up() == (0, [False])
    assert "warn  model: none found" in capsys.readouterr().out


def test_resume_needs_a_session(set_up, capsys):
    assert set_up("--resume") == (1, [])
    assert "nothing to resume" in capsys.readouterr().out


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


def test_the_help_runs_as_a_module():
    out = subprocess.run(
        [sys.executable, "-m", "dlns_live.live", "--help"], capture_output=True, text=True
    )
    assert out.returncode == 0 and "--check" in out.stdout

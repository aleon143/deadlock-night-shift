"""`run --resume`: a device or stream session killed during a broadcast is continued by the
next process (docs/reports/live-resume.md). The first process is the pipeline's own write path
on synthetic observations; the second is `run.main` with a scripted capture in place of the
device and of the picture reading (label_source = synthetic). Nothing here opens a camera, a
socket or a video.
"""

import contextlib
import json
import time

import numpy as np
import pytest
from helpers import ScriptedReader, game, obs
from test_kill_gap import write_bundle

from dlns_live import pipeline as pipeline_module
from dlns_live import run
from dlns_live.db.store import Store
from dlns_live.pipeline import Pipeline, Rejoin
from dlns_live.video.source import Frame, LiveBuffer, SourceError
from dlns_live.vision.layout import DLNS_2026

CAM = "device:7@20261221T200000-aaaaaaaa"
GAME_1, GAME_2 = 112691800, 112714806

# Windows' monotonic clock moves in steps of about 16 ms.
TICK = 0.05


def record(db, observations, *, ended, source_id=CAM, kind="device", origin="device:7"):
    """A first process that stored `observations` and was killed; its last frame was captured
    at `ended` = (wall clock, monotonic clock), the earlier ones one second apart before it."""
    store = Store(db)
    store.add_source(source_id, kind, None)
    store.set_origin(source_id, origin)
    p = Pipeline(
        source_id, store, DLNS_2026, ScriptedReader(), fps=1.0, keep_capture_clock=True,
        commit_every=1,
    )  # fmt: skip
    last_v = observations[-1].video_time_s
    for o in observations:
        d = o.video_time_s - last_v
        p._advance(o, persist_obs=True, publish=False, captured=(ended[0] + d, ended[1] + d))
        p._n += 1
    store.conn.close()  # no last commit: the process was killed


class Capture:
    """A device that gives the scripted frames at once, its own time starting at zero, and is
    then cut (the second process is killed too). Frame k carries k in its first pixel."""

    def __init__(self, n, began):
        self.n, self.began = n, began

    def __iter__(self):
        for k in range(self.n):
            image = np.zeros((4, 4, 3), dtype=np.uint8)
            image[0, 0, 0], image[0, 0, 1] = k % 256, k // 256
            yield Frame(k, 0.25 + k, image, (self.began[0] + k, self.began[1] + k))
        raise SourceError("feed cut")

    def cancel(self):
        pass


class WholeBacklog(LiveBuffer):
    def wait_first(self, timeout_s):
        self._thread.join(10)  # the scripted capture has given everything: no frame can drop
        return super().wait_first(timeout_s)


@pytest.fixture
def restart(tmp_path, monkeypatch):
    """Runs the second process: `restart(script, began, *args)`, where `script[k](v)` is what
    frame k shows at session time `v`. Returns the store once the capture was cut."""
    db = tmp_path / "live.sqlite"
    monkeypatch.setattr(run, "dashboard_registry_dir", lambda: tmp_path / "no-registry")
    monkeypatch.setattr(run, "build_reader", lambda name: ScriptedReader())
    monkeypatch.setattr(run, "load_postgame", lambda reader: None)
    monkeypatch.setattr(run, "LiveBuffer", WholeBacklog)
    monkeypatch.setattr(pipeline_module, "_archived_start", lambda match_id: None)  # no archive
    opened = []

    def go(script, began, *args, source="device:7", cut=True):
        def read_hud(image, v, layout, reader, **_):
            return script[int(image[0, 0, 0]) + 256 * int(image[0, 0, 1])](v)

        def open_source(spec, **kw):
            opened.append(spec)
            return go.capture(len(script), began)

        monkeypatch.setattr(pipeline_module, "read_hud", read_hud)
        monkeypatch.setattr(run, "open_source", open_source)
        argv = ["--source", source, "--db", str(db), "--no-minimap", "--no-extras", *args]
        if "--model" not in args:
            argv += ["--model", "none"]
        if cut:
            with pytest.raises(SourceError, match="feed cut"):
                run.main(argv)
        else:
            run.main(argv)
        return Store(db)

    go.db, go.opened, go.capture = db, opened, Capture
    return go


def clocks(ago=0.0):
    return time.time() - ago, time.monotonic() - ago


def shows(clock0, **kw):
    """Scripts for consecutive frames of a running game: frame k shows clock0 + k."""
    return lambda k: lambda v: obs(v, clock0 + k, **kw)


def script(n, make):
    return [make(k) for k in range(n)]


def last_state(store, key):
    row = store.conn.execute(
        "SELECT state FROM snapshots WHERE match_key=? ORDER BY video_time_ms DESC LIMIT 1", (key,)
    ).fetchone()
    return json.loads(row[0])


def kills(store, key):
    sides = last_state(store, key)["sides"]
    return {f: (s["kills"], s["kills_complete"]) for f, s in sides.items()}


def times(store, source_id=CAM):
    return [
        r[0] / 1000
        for r in store.conn.execute(
            "SELECT video_time_ms FROM observations WHERE source_id=? ORDER BY 1", (source_id,)
        )
    ]


def deaths(store, key):
    return store.conn.execute(
        "SELECT count(*) FROM events WHERE match_key=? AND type='death' AND status='confirmed'",
        (key,),
    ).fetchone()[0]


def first_game():
    """Game 1 from 0:00 to 5:00 at session time 100-400; one sapphire player dies at 2:30."""
    return game(100, 0, 150) + game(250, 150, 150, dead={("right", 2)})


# --- the session is continued ---------------------------------------------------------------


def test_short_gap_keeps_kills_events_and_a_complete_count(restart):
    record(restart.db, first_game(), ended=(base := clocks(ago=5.0)))
    key = f"{CAM}#{GAME_1}"
    store = Store(restart.db)
    assert kills(store, key)["amber"] == (1, True) and len(times(store)) == 300
    store.close()

    # 5 s later the game shows 5:05; a second sapphire player is dead from 5:20 on.
    began = (base[0] + 5.0, base[1] + 5.0)
    frames = script(15, shows(305, dead={("right", 2)})) + script(
        60, shows(320, dead={("right", 2), ("right", 4)})
    )
    store = restart(frames, began, "--resume")

    assert restart.opened == ["device:7"]
    assert [r[0] for r in store.conn.execute("SELECT source_id FROM sources")] == [CAM]
    t = times(store)
    assert len(t) == 375 and t == sorted(set(t))
    assert t[299] == 399.0 and t[300] == pytest.approx(404.0, abs=TICK)  # the true 5 s
    assert t[-1] == pytest.approx(404.0 + 74, abs=TICK)
    # Both deaths are counted, in one match, and the count is still complete: under 12 s.
    assert kills(store, key)["amber"] == (2, True) and deaths(store, key) == 2
    assert store.conn.execute("SELECT count(*) FROM matches").fetchone()[0] == 1
    state = last_state(store, key)
    assert state["game_time_s"] == 379 and state["phase"] == "in_game"
    assert not store.conn.execute(
        "SELECT 1 FROM events WHERE type='clock_discontinuity'"
    ).fetchall()


def test_long_gap_keeps_the_kills_but_marks_the_count_incomplete(restart, tmp_path):
    record(restart.db, first_game(), ended=(base := clocks(ago=20.0)))
    began = (base[0] + 20.0, base[1] + 20.0)
    bundle = write_bundle(tmp_path / "bundle")
    store = restart(
        script(60, shows(320, dead={("right", 2)})), began, "--resume", "--model", str(bundle)
    )
    key = f"{CAM}#{GAME_1}"
    t = times(store)
    assert t[300] - t[299] == pytest.approx(20.0, abs=TICK)  # what GAP_BREAKS_KILLS_S sees
    # The death before the restart is kept; one in the 20 s could have been missed (D38).
    assert kills(store, key) == {"amber": (1, False), "sapphire": (0, False)}
    assert deaths(store, key) == 1

    def tiers(where):
        q = f"SELECT DISTINCT tier FROM predictions WHERE video_time_ms {where}"
        return {r[0] for r in store.conn.execute(q)}

    # Tier 2 uses the kill count; after the gap the model may not (D49).
    assert tiers("BETWEEN 300000 AND 399000") == {2} and tiers("> 399000") == {1}


def test_a_second_restart_continues_the_same_session_again(restart):
    record(restart.db, first_game(), ended=(base := clocks(ago=40.0)))
    restart(script(20, shows(305, dead={("right", 2)})), (base[0] + 5.0, base[1] + 5.0), "--resume")
    # The second process was cut 19 s after its first frame; the third starts 6 s after that.
    began = (base[0] + 5.0 + 19 + 6.0, base[1] + 5.0 + 19 + 6.0)
    store = restart(script(20, shows(330, dead={("right", 2)})), began, "--resume")
    t = times(store)
    assert len(t) == 340 and t == sorted(set(t))
    assert t[320] - t[319] == pytest.approx(6.0, abs=TICK)
    assert kills(store, f"{CAM}#{GAME_1}")["amber"] == (1, True)
    assert store.conn.execute("SELECT count(*) FROM runs").fetchone()[0] == 3


# --- what must not be carried over ----------------------------------------------------------


def test_a_new_match_that_began_in_the_gap_inherits_nothing(restart):
    record(restart.db, first_game(), ended=(base := clocks(ago=600.0)))
    began = (base[0] + 600.0, base[1] + 600.0)
    # Ten minutes later another game is 40 s old; nobody has died in it.
    store = restart(script(90, shows(40, match_id=GAME_2, left="sapphire")), began, "--resume")
    old, new = f"{CAM}#{GAME_1}", f"{CAM}#{GAME_2}"
    assert kills(store, old)["amber"] == (1, True) and deaths(store, old) == 1  # as stored
    assert last_state(store, old)["game_time_s"] == 299
    state = last_state(store, new)
    assert state["match_id"] == GAME_2 and state["game_time_s"] == 129
    assert {s["kills"] for s in state["sides"].values()} == {0} and deaths(store, new) == 0
    assert state["mid_boss"]["claims"] == [] if "mid_boss" in state else True
    assert not store.conn.execute(
        "SELECT 1 FROM events WHERE match_key=? AND type NOT IN ('match_start')", (new,)
    ).fetchall()
    # No frame after the restart was written to the old game.
    assert (
        store.conn.execute(
            "SELECT max(video_time_ms) FROM snapshots WHERE match_key=?", (old,)
        ).fetchone()[0]
        == 399000
    )


def test_a_new_match_without_a_readable_id_inherits_nothing(restart):
    record(restart.db, first_game(), ended=(base := clocks(ago=600.0)))
    began = (base[0] + 600.0, base[1] + 600.0)
    # The ID is not shown: the clock, far behind the old game's, says it is another game.
    store = restart(script(240, shows(40, static=False)), began, "--resume")
    old = f"{CAM}#{GAME_1}"
    assert kills(store, old)["amber"] == (1, True) and last_state(store, old)["game_time_s"] == 299
    assert (
        store.conn.execute(
            "SELECT max(video_time_ms) FROM snapshots WHERE match_key=?", (old,)
        ).fetchone()[0]
        == 399000
    )
    assert deaths(store, old) == 1
    assert store.conn.execute("SELECT count(*) FROM events WHERE type='death'").fetchone()[0] == 1


def test_a_game_that_ended_in_the_gap_is_left_as_it_was(restart):
    record(restart.db, first_game(), ended=(base := clocks(ago=300.0)))
    began = (base[0] + 300.0, base[1] + 300.0)
    # After the restart there is no game on screen at all (a desk segment).
    store = restart(script(30, lambda k: lambda v: obs(v, None, in_game=False)), began, "--resume")
    old = f"{CAM}#{GAME_1}"
    assert kills(store, old)["amber"] == (1, True) and deaths(store, old) == 1
    assert last_state(store, old)["game_time_s"] == 299
    assert store.conn.execute("SELECT count(*) FROM matches").fetchone()[0] == 1
    assert len(times(store)) == 330


def test_restart_between_games_starts_the_next_game_clean(restart):
    # The first process saw game 1 and then 60 s of a desk segment before it was killed.
    seen = first_game() + [obs(400 + i, None, in_game=False) for i in range(60)]
    record(restart.db, seen, ended=(base := clocks(ago=30.0)))
    began = (base[0] + 30.0, base[1] + 30.0)
    desk = script(20, lambda k: lambda v: obs(v, None, in_game=False))
    play = script(60, shows(0, match_id=GAME_2, left="sapphire"))
    store = restart(desk + play, began, "--resume")
    old, new = f"{CAM}#{GAME_1}", f"{CAM}#{GAME_2}"
    assert kills(store, old)["amber"] == (1, True) and deaths(store, old) == 1
    state = last_state(store, new)
    # Seen from its first second, with nothing of game 1: the count starts complete at zero.
    assert {(s["kills"], s["kills_complete"]) for s in state["sides"].values()} == {(0, True)}
    assert state["game_time_s"] == 59 and deaths(store, new) == 0


def test_restart_during_a_pause_keeps_the_clock_and_the_kills(restart):
    # Paused at 5:00 for the last 20 s the first process saw.
    seen = first_game() + [obs(400 + i, 300, dead={("right", 2)}) for i in range(20)]
    record(restart.db, seen, ended=(base := clocks(ago=40.0)))
    key = f"{CAM}#{GAME_1}"
    store = Store(restart.db)
    assert last_state(store, key)["phase"] == "paused"
    store.close()
    began = (base[0] + 40.0, base[1] + 40.0)
    # Still paused for 10 s after the restart, then the game goes on.
    still = script(10, lambda k: lambda v: obs(v, 300, dead={("right", 2)}))
    store = restart(still + script(30, shows(301, dead={("right", 2)})), began, "--resume")
    states = [
        json.loads(r[0])
        for r in store.conn.execute(
            "SELECT state FROM snapshots WHERE match_key=? AND video_time_ms > 419000 "
            "ORDER BY video_time_ms",
            (key,),
        )
    ]
    assert len(states) == 40
    assert {s["phase"] for s in states[:10]} == {"paused"} and states[-1]["phase"] == "in_game"
    assert [s["game_time_s"] for s in states[:10]] == [300] * 10
    assert states[-1]["game_time_s"] == 330
    # 40 s unseen: the death is kept, the count is not called complete (a pause on screen
    # does not prove the game stood still for the whole gap).
    assert kills(store, key)["amber"] == (1, False) and deaths(store, key) == 1
    assert not store.conn.execute(
        "SELECT 1 FROM events WHERE type='clock_discontinuity'"
    ).fetchall()
    assert store.conn.execute("SELECT count(*) FROM matches").fetchone()[0] == 1


# --- refusals, and the default ---------------------------------------------------------------


def test_without_resume_a_restart_is_a_new_session_as_before(restart):
    record(restart.db, first_game(), ended=clocks(ago=5.0))
    store = restart(script(30, shows(305)), clocks())
    ids = [r[0] for r in store.conn.execute("SELECT source_id FROM sources ORDER BY added_at")]
    assert len(ids) == 2 and ids[0] == CAM and ids[1].startswith("device:7@") and ids[1] != CAM
    assert len(times(store, CAM)) == 300 and deaths(store, f"{CAM}#{GAME_1}") == 1
    own = times(store, ids[1])  # its own timeline, from the capture's start; no backlog kept
    assert own and max(own) < 30 and (min(own) - 0.25) % 1 == 0


def refused(db, *args, source="device:7"):
    with pytest.raises(SystemExit) as stop:
        run.main(["--source", source, "--db", str(db), "--model", "none", *args])
    return str(stop.value)


@pytest.fixture
def no_capture(tmp_path, monkeypatch):
    def open_source(spec, **kw):
        raise AssertionError("a refused resume must not open the source")

    monkeypatch.setattr(run, "open_source", open_source)
    monkeypatch.setattr(run, "dashboard_registry_dir", lambda: tmp_path / "no-registry")
    return tmp_path / "live.sqlite"


def test_resume_is_refused_when_there_is_nothing_to_resume(no_capture):
    assert "nothing to resume: no stored session of device:7" in refused(no_capture, "--resume")
    record(no_capture, first_game(), ended=clocks(ago=5.0))
    assert "nothing to resume: cam has no stored frames" in refused(
        no_capture, "--resume", "--source-id", "cam"
    )


def test_resume_is_refused_for_another_source(no_capture, tmp_path):
    record(no_capture, first_game(), ended=clocks(ago=5.0))
    # Another device has no session of its own, and may not take this one by name.
    assert "no stored session of device:8" in refused(no_capture, "--resume", source="device:8")
    message = refused(no_capture, "--resume", "--source-id", CAM, source="device:8")
    assert "was recorded from device:7, not from device:8" in message
    message = refused(
        no_capture, "--resume", "--source-id", CAM, source="https://example.invalid/live.m3u8"
    )
    assert "was recorded from device:7" in message
    video = tmp_path / "game.mp4"
    video.write_bytes(b"not a real video")
    assert "a video file resumes by itself" in refused(no_capture, "--resume", source=str(video))
    store = Store(no_capture)
    assert (
        len(times(store)) == 300
        and len(store.conn.execute("SELECT 1 FROM sources").fetchall()) == 1
    )


def test_resume_is_refused_with_fresh(no_capture, capsys):
    record(no_capture, first_game(), ended=clocks(ago=5.0))
    assert refused(no_capture, "--resume", "--fresh") == "2"
    assert "--resume continues a stored session and --fresh discards it" in capsys.readouterr().err
    assert len(times(Store(no_capture))) == 300


def test_resume_is_refused_when_the_session_is_too_old(no_capture):
    record(no_capture, first_game(), ended=clocks(ago=run.RESUME_MAX_GAP_S + 60))
    assert "31 minutes old, over the 30-minute limit" in refused(no_capture, "--resume")
    assert len(times(Store(no_capture))) == 300


def test_resume_takes_the_session_with_the_newest_frame_and_never_an_older_one(no_capture):
    other = "device:7@20261220T200000-bbbbbbbb"
    record(no_capture, first_game(), ended=clocks(ago=5.0), source_id=other)
    record(no_capture, first_game(), ended=clocks(ago=600.0))  # stored later, captured earlier
    store = Store(no_capture)
    assert store.sessions_of("device:7") == [other, CAM]
    assert run.resume_target(store, "device:7", "device", None)[0] == other
    # Once the newest is too old, the answer is a refusal, not the one before it.
    later = (time.time() + run.RESUME_MAX_GAP_S + 60, time.monotonic() + run.RESUME_MAX_GAP_S + 60)
    with pytest.raises(SystemExit, match="over the 30-minute limit"):
        run.resume_target(store, "device:7", "device", None, now=later)


def test_a_stream_session_resumes_by_address_or_by_name(no_capture):
    url = "https://example.invalid/live.m3u8"
    sid = run.source_id_for(url + "?token=1", session="s1")[0]
    record(no_capture, first_game(), ended=clocks(ago=5.0), source_id=sid, kind="live",
           origin=run.origin_for(url))  # fmt: skip
    store = Store(no_capture)
    assert run.resume_target(store, url + "?token=2", "live", None)[0] == sid  # same address
    moved = "https://other.example.invalid/live.m3u8"
    with pytest.raises(SystemExit, match="nothing to resume"):
        run.resume_target(store, moved, "live", None)
    assert run.resume_target(store, moved, "live", sid)[0] == sid  # named: allowed, and said
    with pytest.raises(SystemExit, match="was recorded from url:"):
        run.resume_target(store, "device:7", "device", sid)


# --- the clocks -------------------------------------------------------------------------------


def test_gap_is_the_larger_of_the_two_clocks():
    last = {"video_time_s": 400.0, "wall_s": 1000.0, "mono_s": 50.0}
    assert run.elapsed_since(last, 1020.0, 70.0) == 20.0
    # Wall clock set back an hour between the processes: the monotonic clock still says 20 s.
    assert run.elapsed_since(last, 1020.0 - 3600, 70.0) == 20.0
    # Set back by less than the gap: the wall clock alone would say 5 s.
    assert run.elapsed_since(last, 1005.0, 70.0) == 20.0
    # After a reboot the monotonic clock starts over: the wall clock is used.
    assert run.elapsed_since(last, 1020.0, 3.0) == 20.0
    # Both unusable, or a session stored without a monotonic reading: no answer, no guess.
    assert run.elapsed_since(last, 990.0, 3.0) is None
    assert run.elapsed_since({**last, "mono_s": None}, 990.0, 70.0) is None
    assert run.elapsed_since({**last, "mono_s": None}, 1020.0, 0.0) == 20.0


def test_resume_is_refused_when_the_clock_went_back_and_nothing_measures_the_gap(no_capture):
    wall, mono = clocks()
    record(no_capture, first_game(), ended=(wall + 3600, mono + 3600))  # "an hour from now"
    assert "clock was set back and the gap cannot be measured" in refused(no_capture, "--resume")


def test_a_wall_clock_set_back_does_not_shorten_the_gap(restart):
    wall, mono = clocks(ago=20.0)
    # The first process stored wall times an hour ahead of the clock the second one reads.
    record(restart.db, first_game(), ended=(wall + 3600, mono))
    store = restart(
        script(30, shows(320, dead={("right", 2)})), (wall + 20.0, mono + 20.0), "--resume"
    )
    t = times(store)
    assert t[300] - t[299] == pytest.approx(20.0, abs=TICK)
    assert kills(store, f"{CAM}#{GAME_1}")["amber"] == (1, False)


def test_new_frames_never_overwrite_stored_ones():
    # The last frame was 5 s old at 100.0 on this process's clock.
    def offset(first, fps=1.0, **kw):
        return run.resumed_offset({"video_time_s": 400.0}, 5.0, 100.0, first, fps, **kw)

    assert offset((3.0, (0.0, 122.0))) == pytest.approx(424.0)  # 27 s unread
    # Clocks that say almost no time passed: a device's next frame is one period later.
    assert offset((0.25, (0.0, 95.001))) == pytest.approx(400.75)
    assert offset((0.25, (0.0, 95.001)), fps=2.0) == pytest.approx(400.25)
    # A stream that starts 12 s back keeps its true place.
    assert offset((0.0, (0.0, 83.0)), may_overlap=True) == pytest.approx(388.0)


def test_a_session_stored_before_capture_clocks_uses_when_its_frame_was_processed(tmp_path):
    store = Store(tmp_path / "old.sqlite")
    store.add_source(CAM, "device", None)
    p = Pipeline(CAM, store, DLNS_2026, ScriptedReader(), fps=1.0)  # as the earlier code did
    before = time.time()
    for o in game(100, 0, 5):
        p._advance(o, persist_obs=True, publish=False)
    store.commit()
    last = store.last_frame(CAM)
    assert last["video_time_s"] == 104.0 and last["mono_s"] is None
    assert before - 0.01 <= last["wall_s"] <= time.time() + 0.01
    assert store.origin(CAM) == "device:7" and store.sessions_of("device:7") == [CAM]


def test_the_graph_of_the_running_match_is_whole_after_a_restart(tmp_path):
    from test_pipeline import Model

    from dlns_live.serve import StateBus

    def process(bus, observations, resume=False):
        store = Store(tmp_path / "graph.sqlite")
        p = Pipeline(CAM, store, DLNS_2026, ScriptedReader(), fps=1.0, model=Model(), bus=bus)
        if resume:
            p.resume(continuing=True)
        for o in observations:
            p._advance(o, persist_obs=True, publish=True)
            p._n += 1
        store.close()

    before, after = game(100, 0, 200), game(305, 205, 60)
    whole = StateBus()
    process(whole, before + after)
    (tmp_path / "graph.sqlite").unlink()
    first, second = StateBus(), StateBus()
    process(first, before)
    process(second, after, resume=True)
    assert len(first.history()) > 150 and second.history() == whole.history()
    assert second.stats()["published"] == 60  # the stored frames were sent to nobody again
    assert second.view().match_id == GAME_1


def test_gap_clocks_come_from_the_frame_read_soonest_after_its_own_time():
    # A decoder gives its first frame 3 s late, then catches up: frame 4 is read on time.
    late = [3.0, 2.2, 1.4, 0.6, 0.0, 0.0]
    frames = [Frame(k, float(k), tiny(k, k).image, (1000.0 + k + d, 50.0 + k + d))
              for k, d in enumerate(late)]  # fmt: skip
    buffer = LiveBuffer(Scripted(frames))
    buffer._thread.join(5)
    assert buffer.wait_first(1.0) == (0.0, (1000.0, 50.0))  # when frame 0 was shown, not read


# --- every frame is on disk -------------------------------------------------------------------


def test_a_killed_process_loses_no_processed_frame(restart, tmp_path):
    """The second process is not closed (its connection is dropped without a commit, as in
    `record`): a third reader of the file finds every frame it processed."""
    db = tmp_path / "durable.sqlite"
    store = Store(db)
    store.add_source(CAM, "device", None)
    p = Pipeline(CAM, store, DLNS_2026, ScriptedReader(), fps=1.0, commit_every=run.COMMIT_EVERY)
    seen = []
    for o in game(100, 0, 47):
        p._advance(o, persist_obs=True, publish=False)
        p._n += 1
        other = Store(db)  # what is on disk now, as another process sees it
        seen.append(other.conn.execute("SELECT count(*) FROM observations").fetchone()[0])
        other.conn.close()
    assert seen == list(range(1, 48))
    assert run.COMMIT_EVERY == 1


# --- frames captured during the start-up -------------------------------------------------------


class Scripted:
    def __init__(self, frames, error=None):
        self.frames, self.error, self.cancelled = frames, error, False

    def __iter__(self):
        yield from self.frames
        if self.error:
            raise self.error

    def cancel(self):
        self.cancelled = True


def tiny(k, t):
    return Frame(k, float(t), np.zeros((1, 1, 3), dtype=np.uint8))


def test_buffer_gives_waiting_frames_in_order_then_the_rest():
    buffer = LiveBuffer(Scripted([tiny(k, k) for k in range(6)]))
    buffer._thread.join(5)
    first = buffer.wait_first(1.0)
    assert first[0] == 0.0 and len(first[1]) == 2  # stamped with both clocks on arrival
    buffer.offset = 100.5
    waiting = buffer.backlog()
    assert [next(waiting).video_time_s for _ in range(4)] == [100.5, 101.5, 102.5, 103.5]
    assert [f.video_time_s for f in buffer] == [104.5, 105.5]  # ended: the iteration ends
    assert list(buffer.backlog()) == [] and buffer.dropped == 0


def test_buffer_is_bounded_and_counts_what_it_drops():
    buffer = LiveBuffer(Scripted([tiny(k, k) for k in range(50)]), max_frames=8)
    buffer._thread.join(5)
    assert buffer.wait_first(1.0)[0] == 0.0  # the first frame's time is kept for the gap
    assert [f.video_time_s for f in buffer.backlog()] == [float(k) for k in range(42, 50)]
    assert buffer.dropped == 42


def test_buffer_passes_on_a_failed_source_after_its_frames():
    buffer = LiveBuffer(Scripted([tiny(0, 0), tiny(1, 1)], SourceError("lost")))
    buffer._thread.join(5)
    got = []
    with pytest.raises(SourceError, match="lost"):
        for f in buffer:
            got.append(f.video_time_s)
    assert got == [0.0, 1.0]
    dead = LiveBuffer(Scripted([], SourceError("no device")))
    with pytest.raises(SourceError, match="no device"):
        dead.wait_first(5.0)
    silent = LiveBuffer(Scripted([]))
    assert silent.wait_first(5.0) is None
    source = Scripted([tiny(0, 0)])
    LiveBuffer(source).cancel()
    assert source.cancelled


def test_pipeline_processes_the_backlog_first_and_in_order(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    p = Pipeline("src", store, DLNS_2026, ScriptedReader(), fps=1.0)
    seen = []
    p.process_frame = lambda frame: seen.append(frame.video_time_s)
    n = p.run(Scripted([tiny(9, 9)]), realtime=True, backlog=iter([tiny(k, k) for k in range(5)]))
    assert n == 6 and seen == [0.0, 1.0, 2.0, 3.0, 4.0, 9.0]


# --- a segmented stream starts some segments back (Claude r1 #1) --------------------------------

URL = "http://127.0.0.1:9/live.m3u8"
STREAM = run.origin_for(URL) + "@20261221T200000-aaaaaaaa"


@pytest.mark.parametrize("back", [0, 3, 4, 9, 14])
@pytest.mark.parametrize("read_at", [2.0, 28.0])  # clocks that say 2 s passed, or 28 s
def test_a_stream_that_shows_stored_seconds_again_goes_on_with_the_game(restart, back, read_at):
    record(restart.db, first_game(), ended=(base := clocks(ago=40.0)), source_id=STREAM,
           kind="live", origin=run.origin_for(URL))  # fmt: skip
    began = (base[0] + read_at, base[1] + read_at)
    script_ = script(85, shows(300 - back, dead={("right", 2)}))
    store = restart(script_, began, "--resume", source=URL)
    key = f"{STREAM}#{GAME_1}"
    t = times(store, STREAM)
    # Nothing is stored twice. Three readings must agree: with fewer seconds shown again,
    # that costs the first new ones.
    lost = max(2 - back, 0)
    assert len(t) == 300 + 85 - back - lost and t == sorted(set(t))
    assert t[300] - t[299] == pytest.approx(1.0 + lost)
    assert not store.conn.execute(
        "SELECT 1 FROM observations WHERE clock_status='replay'"
    ).fetchall()
    assert last_state(store, key)["game_time_s"] == 299 - back + 85
    assert kills(store, key)["amber"] == (1, True) and deaths(store, key) == 1


def test_a_kept_open_stream_that_ends_is_not_a_finished_recording(restart):
    class Ended(Capture):
        def __iter__(self):
            with contextlib.suppress(SourceError):
                yield from super().__iter__()

    for keep in (True, False):
        restart.db.unlink(missing_ok=True)
        restart.capture = Ended
        more = ("--keep-open",) if keep else ()
        store = restart(script(60, shows(0)), clocks(), "--source-id", STREAM, *more,
                        source=URL, cut=False)  # fmt: skip
        assert bool(store.finished(STREAM)) is not keep
        store.close()


def rejoined(clocks_read, *, game_t=1799, est=402.0):
    """What `Rejoin` makes of consecutive frames after 400.0 (the last stored one, which
    showed `game_t`), the first of them estimated at `est`: [(clock, session time)] kept."""
    r = Rejoin(game_t, 400.0, 400.0, 1.0)
    placed = [
        (c, r.place(est + k, c != "break", None if c in (None, "break") else c))
        for k, c in enumerate(clocks_read)
    ]
    return [(c, v) for c, v in placed if v is not None]


def test_rejoin_leaves_out_what_is_stored_and_goes_on_by_game_time():
    assert rejoined(range(1788, 1810))[:2] == [(1800, 401.0), (1801, 402.0)]
    # Nothing shown again: three readings that run together are needed.
    assert rejoined(range(1803, 1810))[0] == (1805, 406.0)
    # The estimate may be wrong by a stream's delay either way.
    assert rejoined(range(1788, 1810), est=425.0)[0] == (1800, 401.0)


@pytest.mark.parametrize(
    "wrong",
    [{3: 181}, {3: 1850, 4: 1851}, {0: 1850, 1: 1851}, {3: None, 4: None}]
    + [{k: 667 + k for k in range(2, 7)}],  # a highlight inside the repeated seconds
)
def test_rejoin_does_not_believe_misread_clocks_or_a_highlight(wrong):
    read = [wrong.get(k, c) for k, c in enumerate(range(1786, 1830))]
    kept = rejoined(read)
    assert kept[0][0] >= 1800 and kept[0][0] - 1800 <= 3
    assert all(v == 400.0 + c - 1799 for c, v in kept)


def test_rejoin_leaves_the_rest_to_the_estimate():
    # Another game's clock, long after; a pause of ten minutes; a break; no clock at all.
    assert rejoined(range(20, 30), est=1000.0)[0] == (22, 1002.0)
    assert rejoined(range(1803, 1810), est=1000.0)[0] == (1805, 1002.0)
    kept = rejoined(["break"] * 3 + list(range(1800, 1806)), est=395.0)
    assert [v for c, v in kept if c == "break"] == [401.0, 402.0, 403.0]
    assert kept[3] == (1802, 404.0)
    assert len(rejoined([None] * 40)) == 10
    # Paused at the last stored second, and on a stored frame never.
    assert rejoined([1799] * 10)[0] == (1799, 401.0)
    r = Rejoin(None, 400.0, 400.0, 1.0)
    assert r.place(380.0, True, 5) == 401.0


def test_rejoin_counts_seconds_not_frames():
    r = Rejoin(1799, 400.0, 400.0, 0.1)  # 10 fps, 14 s shown again
    kept = [(k, v) for k in range(200) if (v := r.place(402.0 + k / 10, True, 1786 + k // 10))]
    # From the last tenth of the stored second on: ten equal readings look like a pause.
    assert kept[0] == (139, pytest.approx(400.1)) and len(kept) == 61


def test_an_ended_stream_session_goes_on_without_writing_over_itself(restart):
    first = first_game()
    record(restart.db, first, ended=(base := clocks(ago=20.0)), source_id=STREAM,
           kind="live", origin=run.origin_for(URL))  # fmt: skip
    store = Store(restart.db)
    store.mark_finished(STREAM, first[-1].video_time_s)
    before = {
        r[0]: r[1] for r in store.conn.execute("SELECT video_time_ms, payload FROM observations")
    }
    store.close()
    began = (base[0] + 3.0, base[1] + 3.0)
    store = restart(script(80, shows(290, dead={("right", 2)})), began, "--resume", source=URL)
    after = {
        r[0]: r[1] for r in store.conn.execute("SELECT video_time_ms, payload FROM observations")
    }
    assert {k: after[k] for k in before} == before and len(after) == 300 + 70
    assert last_state(store, f"{STREAM}#{GAME_1}")["game_time_s"] == 369
    assert not store.finished(STREAM)


def test_an_ended_stream_session_stays_ended_when_only_stored_seconds_come(restart):
    first = first_game()
    record(restart.db, first, ended=(base := clocks(ago=20.0)), source_id=STREAM,
           kind="live", origin=run.origin_for(URL))  # fmt: skip
    store = Store(restart.db)
    store.mark_finished(STREAM, first[-1].video_time_s)
    store.close()
    store = restart(script(8, shows(290)), base, "--resume", source=URL)
    assert store.finished(STREAM) and len(times(store, STREAM)) == 300


def test_the_service_hears_from_an_analyzer_that_waits_for_new_seconds(tmp_path, monkeypatch):
    from dlns_live.serve import StateBus

    monkeypatch.setattr(pipeline_module, "_archived_start", lambda match_id: None)
    store = Store(tmp_path / "s.sqlite")
    p = Pipeline(CAM, store, DLNS_2026, ScriptedReader(), fps=1.0, bus=StateBus())
    for o in game(100, 0, 60):
        p._advance(o, persist_obs=True, publish=True)
        p._n += 1
    p.rejoin(159.0)
    monkeypatch.setattr(pipeline_module, "read_hud", lambda image, v, *a, **k: obs(v, 40))
    p.process_frame(Frame(0, 161.0, np.zeros((4, 4, 3), dtype=np.uint8)))
    assert p.bus.stats()["published"] == 61 and p._n == 60
    state = p.bus.latest()
    assert state["health"]["status"] == "idle" and state["win_probability"] is None


def test_a_slow_consumer_leaves_the_backlog_for_the_newest_frame():
    class Endless:
        def __iter__(self):
            for k in range(10_000):
                time.sleep(0.001)
                yield Frame(k, float(k), tiny(k, k).image, (float(k), float(k)))

    buffer = LiveBuffer(Endless(), max_frames=20)
    time.sleep(0.1)
    n = 0
    for _ in buffer.backlog():
        time.sleep(0.004)
        n += 1
    assert 20 <= n <= 40
    buffer.cancel()

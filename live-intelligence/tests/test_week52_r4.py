"""Codex week-52 r4 (docs/reviews/live-intelligence-week52-r4.md): the live-running findings
(D, E, F, H, I, J) as regressions. Synthetic streams (label_source = synthetic)."""

import dataclasses

import pytest
from helpers import game, obs
from test_extras import feed_kill, feed_stream, run
from test_no_early_death import _stored, payload
from test_week52_r1 import deaths
from test_week52_r3 import (
    counted,
    deferred_stream,
    eof_stream,
    hold_stream,
    pipeline_with,
    postgame,
    stored_deaths,
)

# --- D. a short HUD loss does not join alive readings ----------------------------------------


def test_d_alive_readings_either_side_of_a_hud_loss_do_not_release():
    stream = hold_stream({31, 32, 36}, set())
    for k, o in enumerate(stream):
        if o.clock.value in (33, 34, 35):
            stream[k] = obs(o.video_time_s, None, in_game=False)
    engine, _ = run(stream)
    assert counted(engine) == []


# --- E. one date for settlement and emission; nothing counted past the result ----------------


def test_e_a_death_dated_by_an_earlier_line_is_in_the_result():
    stream = deferred_stream()
    for o in stream[295:298]:
        o.killfeed = [feed_kill("amber")]
    engine, _ = run([*stream, postgame(1320, 299), postgame(1321, 299)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.evidence["engine_kills"]["sapphire"] == 1
    assert [d.game_time_s for d in deaths(engine)] == [295]


def test_e_a_death_after_the_final_clock_does_not_change_the_result():
    engine, _ = run([*deferred_stream(), postgame(1320, 299), postgame(1321, 299)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    totals = dict(end.evidence["engine_kills"])
    engine.finish()
    (d,) = deaths(engine)
    assert d.game_time_s == 300 and d.evidence["after_result"]
    assert not d.evidence["counted_as_kill"] and d.status == "uncertain"
    assert engine.match.kills == totals


# --- F. a recording is finished only at its real end -----------------------------------------


def events_of(p):
    return sorted(
        p.store.conn.execute(
            "SELECT type, subject, game_time_s, status FROM events WHERE type='death'"
        ).fetchall()
    )


def test_f_a_segmented_run_matches_an_uninterrupted_one():
    whole, frames = pipeline_with(eof_stream())
    whole.run(frames)

    part, _ = pipeline_with([])
    stream = eof_stream()
    part.run(iter(stream[:305]), ends_recording=False)  # `--duration`: a bounded segment
    assert not part.store.finished("src")
    part.resume(continuing=True)
    part.run(iter(stream[305:]))
    assert part.store.finished("src")
    assert events_of(part) == events_of(whole)


def test_f_continuing_a_finished_source_unmarks_it():
    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    assert p.store.finished("src")
    p.resume(continuing=True)
    assert p.engine.match.kills["sapphire"] == 0  # the waiting death is still waiting
    # The mark goes only once more of the recording arrives (Codex late r1 #3).
    assert p.store.finished("src")
    last = eof_stream()[-1]
    more = dataclasses.replace(last, video_time_s=last.video_time_s + 1.0)
    p.run(iter([more]), ends_recording=False)
    assert not p.store.finished("src")


def test_f_continuing_with_nothing_new_keeps_the_settled_deaths():
    # Codex late r1 #3: a bounded rerun over an interval already stored brings no frame.
    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    settled = stored_deaths(p)
    assert settled == 1
    p.resume(continuing=True)
    assert p.run(iter([]), ends_recording=False) == 0
    assert p.store.finished("src")
    assert stored_deaths(p) == settled


def test_f_clear_finished():
    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    p.store.clear_finished("src")
    assert not p.store.finished("src")
    p.resume()
    assert stored_deaths(p) == 0  # an interrupted recording stays unsettled


# --- H. published state shows nothing after the clock ----------------------------------------


def test_h_state_hides_a_death_dated_after_the_clock():
    stream = game(1000, 3, 33)  # no feed read
    stream += [obs(1033, 36, dead={("left", 2)}), obs(1034, 36, dead={("left", 2)})]
    stream += [obs(1035, 35, dead={("left", 2)})]
    engine, ticks = run(stream)
    assert [d.game_time_s for d in deaths(engine)] == [36]
    last = ticks[-1]
    assert last.clock.game_time_s == 35
    assert last.state["sides"]["sapphire"]["kills"] == 0
    assert all(e["game_time_s"] <= 35 for e in last.state["recent_events"])


# --- I. waiting deaths are decided while sides are in doubt ----------------------------------


def test_i_waiting_deaths_reach_their_deadline_with_sides_in_doubt():
    stream = feed_stream(420)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    for o in stream[302:]:
        o.bar_faction = {"left": None, "right": None}
    engine, _ = run(stream)
    assert engine._awaiting_witness == []
    assert len(deaths(engine)) == 1


def test_i_waiting_deaths_settle_after_a_long_clock_loss():
    stream = feed_stream(302)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    for v in range(1302, 1320):
        o = obs(v, None, dead={("left", 3)})
        o.killfeed = []
        stream.append(o)
    engine, _ = run(stream)
    assert engine._awaiting_witness == [] and len(deaths(engine)) == 1


def test_i_no_features_at_the_end_when_sides_were_in_doubt():
    stream = eof_stream()
    for o in stream[-3:]:
        o.bar_faction = {"left": None, "right": None}
    engine, ticks = run(stream)
    final = engine.finish_tick()
    assert ticks[-1].features is None and final.features is None


# --- J. malformed payloads in the D38 check --------------------------------------------------


@pytest.mark.parametrize("bad", [None, [], "x"])
def test_j_a_non_object_payload_is_unusable(bad):
    from dlns_live.eval.no_early_death import check_store

    store = _stored(game(1000, 25, 40))
    (r,) = check_store(store, load=lambda _mid: bad)
    assert r["status"] == "unusable"


def test_j_an_unusable_recheck_removes_the_earlier_result():
    from dlns_live.eval.no_early_death import check_store

    store = _stored(game(1000, 25, 40))
    (r,) = check_store(store, load=lambda _mid: payload([300]))
    assert r["status"] == "held"
    (r,) = check_store(store, load=lambda _mid: {})
    assert r["status"] == "unusable"
    n = store.conn.execute("SELECT COUNT(*) FROM evaluation_results").fetchone()[0]
    assert n == 0


def test_f_a_continuation_that_fails_before_a_frame_keeps_the_settled_recording():
    # Codex late r2 #3: the source raises before yielding, or the first new frame fails.
    def broken_source():
        raise OSError("capture lost")
        yield  # pragma: no cover

    for failing in ("source", "frame"):
        p, frames = pipeline_with(eof_stream())
        p.run(frames)
        assert stored_deaths(p) == 1
        p.resume(continuing=True)
        if failing == "source":
            source = broken_source()
        else:
            last = eof_stream()[-1]
            source = iter([dataclasses.replace(last, video_time_s=last.video_time_s + 1.0)])

            def boom(_frame):
                raise RuntimeError("reader crashed")

            p.process_frame = boom
        with pytest.raises((OSError, RuntimeError)):
            p.run(source, ends_recording=False)
        assert p.store.finished("src"), failing
        assert stored_deaths(p) == 1, failing
        assert p.engine.match.kills["sapphire"] == 1, failing


def test_f_a_source_failing_to_start_keeps_the_settled_recording():
    # Codex late r3 #2 A: building the iterator raises; the caller commits afterwards.
    class Unopenable:
        def __iter__(self):
            raise OSError("no capture device")

    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    p.resume(continuing=True)
    with pytest.raises(OSError):
        p.run(Unopenable(), ends_recording=False)
    p.store.commit()  # as the CLI does
    assert p.store.finished("src") and stored_deaths(p) == 1


def test_f_a_first_frame_on_the_periodic_commit_boundary_is_committed_before_it_is_published():
    # Codex late r3 #2 B: 320 stored observations put the first new frame on the default
    # commit boundary. Since Codex late r5 #3 the frame is published only after its commit,
    # so a publication failure leaves the continuation stored, not half-done.
    from test_week52_r3 import revive_stream

    stream = revive_stream([(2, 310)], lines=[(311, 6)], n=320)
    p, frames = pipeline_with(stream)
    p.run(frames)
    assert stored_deaths(p) == 1
    p.resume(continuing=True)
    commits = []
    real_commit = p.store.commit

    def commit():
        commits.append(p.bus.published if hasattr(p.bus, "published") else None)
        real_commit()

    class FailingBus:
        published = False

        def publish(self, _snapshot):
            FailingBus.published = True
            raise RuntimeError("subscriber gone")

    p.bus = FailingBus()
    p.store.commit = commit
    more = dataclasses.replace(stream[-1], video_time_s=stream[-1].video_time_s + 1.0)
    with pytest.raises(RuntimeError):
        p.run(iter([more]), ends_recording=False)
    assert commits and commits[0] is False  # committed before anything was published
    assert not p.store.finished("src")
    n = p.store.conn.execute("SELECT count(*) FROM observations").fetchone()[0]
    assert n == len(stream) + 1


def test_f_an_empty_continuation_publishes_the_restored_final_state():
    # Codex late r3 #3.
    from dlns_live.serve.bus import StateBus

    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    p.bus = StateBus()
    p.resume(continuing=True)
    p.run(iter([]), ends_recording=False)
    latest = p.bus.latest()
    assert latest is not None and latest["phase"] == "finished"
    assert latest["sides"]["sapphire"]["kills"] == 1


def test_f_a_failed_continuation_commit_publishes_nothing_of_the_frame():
    # Codex late r4 #1, and r5 #3: the first new frame's commit fails; it was never
    # published (a bus attached after the settled run has seen nothing).
    import sqlite3

    from test_week52_r3 import revive_stream

    from dlns_live.serve.bus import StateBus

    stream = revive_stream([(2, 310)], lines=[(311, 6)], n=320)
    p, frames = pipeline_with(stream)
    p.run(frames)
    p.bus = StateBus()
    p.resume(continuing=True)
    real = p.store.conn

    class FailingCommit:
        """The store's connection, except that its first commit fails."""

        failed = False

        def __getattr__(self, name):
            return getattr(real, name)

        def commit(self):
            if not FailingCommit.failed:
                FailingCommit.failed = True
                raise sqlite3.OperationalError("disk I/O error")
            real.commit()

    p.store.conn = FailingCommit()
    more = dataclasses.replace(stream[-1], video_time_s=stream[-1].video_time_s + 1.0)
    with pytest.raises(sqlite3.OperationalError):
        p.run(iter([more]), ends_recording=False)
    p.store.conn = real
    assert p.store.finished("src") and stored_deaths(p) == 1
    assert p.bus.latest() is None
    assert p.last_snapshot["phase"] == "finished"

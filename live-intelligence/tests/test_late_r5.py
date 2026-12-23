"""Codex late r5 (docs/reviews/live-intelligence-late-r5.md) as regressions. Synthetic streams
and fakes (label_source = synthetic)."""

import dataclasses
import sqlite3
from types import SimpleNamespace

import pytest
from helpers import REGISTRY, game, obs
from test_extras import run
from test_week52_r1 import deaths
from test_week52_r3 import pipeline_with, postgame, stored_deaths

from dlns_live.engine.engine import Engine
from dlns_live.engine.structures import StructureFeed

# --- 1. the same match getting its confirmed ID keeps its structure tracker -----------------


class FakeTracker:
    made = 0

    def __init__(self, fps):
        FakeTracker.made += 1
        self.lost_before_join = {"amber:guardian:left"}

    def update(self, _structures, _v):
        return []

    def counts_known(self):
        return True


def feed_tick(match, t):
    clock = SimpleNamespace(game_time_s=t)
    return SimpleNamespace(
        match=match, clock=clock, phase="in_game", features=None, state={}, new_events=[]
    )


class FakeEngine:
    def _state(self, *_a):
        return {"sides": {}}


def a_match(key):
    return SimpleNamespace(
        match_key=key,
        objectives_observed=False,
        structures_lost={"amber": {}, "sapphire": {}},
    )


def test_1_a_provisional_key_rename_keeps_the_tracker_and_its_losses():
    FakeTracker.made = 0
    feed = StructureFeed(FakeTracker, fps=1)
    m = a_match("src#provisional-1")
    o = obs(1000, 600)
    o.structures = []
    feed.apply(FakeEngine(), o, feed_tick(m, 600))
    assert m.structures_lost["amber"]["guardian"] == 1
    m.match_key = "src#85214988"  # the engine confirmed the ID
    feed.apply(FakeEngine(), o, feed_tick(m, 601))
    assert FakeTracker.made == 1
    assert m.structures_lost["amber"]["guardian"] == 1  # not counted again
    assert feed.match_key == "src#85214988"


def test_1_another_match_gets_a_new_tracker():
    FakeTracker.made = 0
    feed = StructureFeed(FakeTracker, fps=1)
    o = obs(1000, 600)
    o.structures = []
    feed.apply(FakeEngine(), o, feed_tick(a_match("src#1"), 600))
    other = a_match("src#2")
    feed.apply(FakeEngine(), o, feed_tick(other, 900))
    assert FakeTracker.made == 2 and other.structures_lost["amber"]["guardian"] == 1


# --- 2. an accepted result ends live play for that match ------------------------------------


def returning(clocks):
    return [obs(1040 + i, c, dead={("left", 2)}) for i, c in enumerate(clocks)]


@pytest.mark.parametrize("clocks", [(1799, 1799), (1800, 1800), (1801, 1802), (1790, 1791)])
def test_2_a_returning_hud_after_the_result_adds_no_kill(clocks):
    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    engine, ticks = run([*stream, *returning(clocks), *returning(clocks)])
    assert engine.match.winner == "amber"
    assert engine.match.kills["sapphire"] == 0
    assert not deaths(engine)
    assert ticks[-1].phase in ("post_game", "replay")  # an earlier clock reads as a replay
    assert ticks[-1].state["sides"]["sapphire"]["kills"] == 0
    assert ticks[-1].features is None


def test_2_a_voided_result_lets_play_go_on():
    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    first, _ = run(stream)
    end_id = next(e.event_id for e in first.match.events if e.type == "match_end")
    voided = [{"kind": "void_event", "payload": {"event_id": end_id}}]
    engine, ticks = run([*stream, *returning(range(1801, 1806))], corrections=voided)
    assert engine.match.winner is None
    assert ticks[-1].phase == "in_game"


def test_2_the_next_match_still_starts():
    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    nxt = game(1100, 5, 5, match_id=112714806)
    engine, ticks = run([*stream, *nxt])
    assert engine.match.match_id == 112714806 and ticks[-1].phase == "in_game"


# --- 5. a decided revive past the final clock is withdrawn -----------------------------------


def test_5_a_revive_after_the_final_clock_is_not_published():
    from test_week52_r3 import revive_stream

    stream = revive_stream([(2, 300)], n=302)
    for o in stream:
        o.killfeed = None
    engine = Engine("test", REGISTRY)
    ticks = [engine.process(o) for o in [*stream, postgame(1302, 299), postgame(1303, 299)]]
    end = engine.finish_tick()
    for d in deaths(engine):
        if d.game_time_s is not None and d.game_time_s > 299:
            assert d.evidence.get("after_result"), d
    for t in [ticks[-1], end]:
        if t is None:
            continue
        shown = [e for e in t.state.get("recent_events", []) if e.get("type") == "death"]
        assert all((e.get("game_time_s") or 0) <= 299 for e in shown)


# --- 6. structure counts are as of the tick's clock ------------------------------------------


def test_6_a_loss_confirmed_later_is_not_counted_after_a_step_back():
    engine = Engine("test", REGISTRY)
    for o in game(1000, 190, 10):
        engine.process(o)
    m = engine.match
    m.objectives_observed = True
    engine.process(obs(1010, 200))
    engine.apply_structure_events([("amber:guardian:left", 1010.0)], 200)
    assert m.structures_lost["amber"]["guardian"] == 1
    assert engine._structures_lost_at("amber", 199).get("guardian", 0) == 0
    assert engine._structures_lost_at("amber", 200)["guardian"] == 1
    tick = engine.process(obs(1011, 199))
    if tick.features is not None:
        assert tick.features["amber_guardians_lost"] == 0.0
    assert tick.state["sides"]["amber"]["structures_lost"].get("guardian", 0) == 0
    tick = engine.process(obs(1012, 200))
    assert tick.state["sides"]["amber"]["structures_lost"]["guardian"] == 1


# --- 3 and 4. a rejected continuation never reaches the bus ----------------------------------


def continuation(commit_failures):
    from test_week52_r3 import revive_stream

    from dlns_live.serve.bus import StateBus

    stream = revive_stream([(2, 310)], lines=[(311, 6)], n=320)
    p, frames = pipeline_with(stream)
    p.run(frames)
    p.bus = StateBus()
    p.bus.publish(p.last_snapshot)  # subscribers hold the settled state
    before = (p.bus.latest(), list(p.bus.history()))
    p.resume(continuing=True)
    real = p.store.conn
    left = [commit_failures]

    class FailingCommit:
        def __getattr__(self, name):
            return getattr(real, name)

        def commit(self):
            if left[0] > 0:
                left[0] -= 1
                raise sqlite3.OperationalError("disk I/O error")
            real.commit()

    p.store.conn = FailingCommit()
    more = dataclasses.replace(stream[-1], video_time_s=stream[-1].video_time_s + 1.0)
    with pytest.raises(sqlite3.OperationalError, match="disk I/O") as err:
        p.run(iter([more]), ends_recording=False)
    assert err.value.__context__ is None or "disk" in str(err.value.__context__)
    p.store.conn = real
    return p, stream, before


@pytest.mark.parametrize("failures", [1, 2, 99])
def test_3_4_a_rejected_continuation_leaves_the_bus_and_history_alone(failures):
    p, stream, (latest, history) = continuation(failures)
    if failures < 99:
        p.store.commit()
        assert p.store.finished("src") and stored_deaths(p) == 1
        n = p.store.conn.execute("SELECT count(*) FROM observations").fetchone()[0]
        assert n == len(stream)
    assert p.bus.latest() == latest
    assert list(p.bus.history()) == history
    assert p.last_snapshot["phase"] == "finished"


def test_3_the_debug_frame_of_a_rejected_frame_is_not_shown():
    import numpy as np

    p, frames = pipeline_with(list(game(1000, 3, 10)))
    p.run(frames)
    p.resume(continuing=True)
    p._debug_jpeg = b"settled"
    p._continuing_finished = True
    snap = p._advance(obs(1010, 13), persist_obs=True, publish=True)
    p._held_debug = (np.zeros((4, 4, 3), np.uint8), snap)
    p._restore_finished(quiet=True)
    assert p.debug_frame() == b"settled" and p._held_debug is None


# --- Codex late r6 -----------------------------------------------------------------------------


def provisional_result():
    return [
        *game(1000, 1779, 20, static=False),
        obs(1020, None, in_game=False),
        postgame(1021, 1800),
        postgame(1022, 1800),
    ]


def test_r6_1_a_provisional_result_is_not_renamed_onto_another_game():
    engine, ticks = run([*provisional_result(), *game(1100, 1801, 15, match_id=112714806)])
    assert engine.match.match_id == 112714806 and engine.match.winner is None
    assert ticks[-1].phase == "in_game" and ticks[-1].features is not None
    assert ticks[-1].clock.game_time_s is not None


def test_r6_1_the_same_games_id_still_names_it():
    engine, ticks = run([*provisional_result(), *game(1100, 1800, 3)])
    assert engine.match.match_id == 112691800 and engine.match.winner == "amber"
    assert ticks[-1].phase == "post_game"


def test_r6_2_a_returning_hud_does_not_make_the_next_game_a_rerun():
    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    stream += game(1023, 1799, 2) + game(1030, 0, 170, match_id=None)
    engine, ticks = run(stream)
    t = next(t for t in ticks if t.video_time_s == 1180)
    assert t.phase == "in_game" and engine.match.match_id is None
    assert engine.match.winner is None


def test_r6_3_a_void_survives_the_id_being_set_by_a_correction():
    returning_hud = [obs(1040 + i, 1799 + i, dead={("left", 2)}) for i in range(10)]
    stream = [*provisional_result(), *returning_hud]
    first, _ = run(stream)
    end_id = next(e.event_id for e in first.match.events if e.type == "match_end")
    void = {"kind": "void_event", "payload": {"event_id": end_id}}
    named = {
        "kind": "set_match_id",
        "payload": {"match_id": 112691800, "from_s": 1000, "to_s": 1019},
    }
    for corrections in ([void], [void, named]):
        engine, ticks = run(stream, corrections=corrections)
        end = next(e for e in engine.match.events if e.type == "match_end")
        assert end.event_id == end_id and end.status == "voided", corrections
        assert engine.match.winner is None and ticks[-1].phase == "in_game"


def test_r6_4_a_step_back_never_states_counts_out_of_lane_order():
    engine = Engine("test", REGISTRY)
    for o in game(1000, 480, 20):
        engine.process(o)
    engine.match.objectives_observed = True
    engine.apply_structure_events([("amber:walker:left", 1019.0)], 499)
    engine.apply_structure_events([("amber:guardian:left", 1020.0)], 500)
    assert engine._structures_known_at(500)
    assert not engine._structures_known_at(499)  # a walker without its guardian
    tick = engine.process(obs(1021, 499))
    assert tick.state["sides"]["amber"]["structures_lost"] is None
    if tick.features is not None:
        assert tick.features["amber_walkers_lost"] is None


def test_r6_5_a_returning_hud_after_the_result_is_idle():
    from test_week52_r3 import pipeline_with

    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    stream += [obs(1023 + i, 1800) for i in range(7)]
    p, frames = pipeline_with(stream)
    snaps = [p.process_frame(o) for o in frames]
    for s in snaps[-7:]:
        assert s["phase"] == "post_game" and s["health"]["status"] == "idle", s["health"]


def test_r6_6_a_failed_cleanup_commit_keeps_published_frames_for_the_caller():
    from test_week52_r3 import pipeline_with

    p, _ = pipeline_with([])
    real = p.store.conn
    failing = [False]

    class CleanupCommitFails:
        """Periodic commits pass; the run's cleanup commit after the error fails once."""

        def __getattr__(self, name):
            return getattr(real, name)

        def commit(self):
            if failing[0]:
                failing[0] = False
                raise sqlite3.OperationalError("disk I/O error")
            real.commit()

    def source():
        yield from game(1000, 0, 10)
        failing[0] = True
        raise ValueError("capture lost")

    p.store.conn = CleanupCommitFails()
    with pytest.raises(ValueError, match="capture lost"):
        p.run(source(), ends_recording=False)
    p.store.conn = real
    p.store.commit()  # as the CLI does
    n = p.store.conn.execute("SELECT count(*) FROM observations").fetchone()[0]
    assert n == 10


# --- Codex late r7 -----------------------------------------------------------------------------


def finished_game():
    stream = [*game(1000, 1779, 20), postgame(1020, 1800), postgame(1021, 1800)]
    return stream + [obs(1023 + i, 1800) for i in range(7)]  # its HUD back, to 1029


def test_r7_1_a_rerun_named_only_on_its_first_frame_is_a_replay():
    rerun = [obs(1030, 0)] + game(1031, 1, 169, match_id=None)
    engine, ticks = run([*finished_game(), *rerun])
    t = next(t for t in ticks if t.video_time_s == 1180)
    assert t.phase == "replay" and engine.match.match_id == 112691800
    assert all(t.features is None for t in ticks if t.video_time_s >= 1030)


def test_r7_1_an_id_on_the_old_track_does_not_make_a_new_game_a_rerun():
    engine, ticks = run([*finished_game(), *game(1030, 0, 170, match_id=None)])
    t = next(t for t in ticks if t.video_time_s == 1180)
    assert t.phase == "in_game" and engine.match.match_id is None


def test_r7_2_a_finished_games_scoreboard_shown_again_keeps_its_result():
    stream = [*finished_game(), *game(1030, 0, 170, match_id=None)]
    stream += [postgame(1201 + i, 1800) for i in range(3)]
    engine, _ = run(stream)
    assert engine.match.match_id is None and engine.match.winner is None
    assert not [e for e in engine.match.events if e.type == "match_end"]


def test_r7_2_an_unnamed_games_result_id_is_finished():
    stream = [*provisional_result(), *game(1100, 1801, 15, match_id=112714806)]
    stream += game(1115, 1816, 20, match_id=112691800)  # the first game's ID again
    stream += game(1135, 1836, 5, match_id=112714806)  # and back
    engine, ticks = run(stream)
    assert 112691800 in engine.finished_ids
    assert {t.match.match_key for t in ticks[-25:]} == {engine.match.match_key}
    assert engine.match.match_id == 112714806
    assert ticks[-1].phase == "in_game" and ticks[-1].features is not None


def test_r7_3_a_void_stored_under_the_old_result_id_still_applies():
    returning_hud = [obs(1040 + i, 1799 + i, dead={("left", 2)}) for i in range(10)]
    stream = [*provisional_result(), *returning_hud]
    engine = Engine("test", REGISTRY)
    engine.process(stream[0])
    legacy = engine._event_id("match_end", "match", 1022.0)  # the result's ID before D45f
    void = [{"kind": "void_event", "payload": {"event_id": legacy}}]
    engine, ticks = run(stream, corrections=void)
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.status == "voided" and engine.match.winner is None
    assert ticks[-1].phase == "in_game"


# --- Codex late r8 -------------------------------------------------------------------------


def test_r8_1_a_rerun_keeps_its_id_evidence_across_a_hud_gap():
    # The ID is read only on the restarted track's first frame; the HUD is then gone for 30 s
    # (frames 1050-1079), and the same track resumes.
    rerun = [obs(1030, 0)] + game(1031, 1, 19, match_id=None) + game(1080, 50, 120, match_id=None)
    engine, ticks = run([*finished_game(), *rerun])
    t = next(t for t in ticks if t.video_time_s == 1180)
    assert t.phase == "replay" and engine.match.match_id == 112691800
    assert all(t.features is None for t in ticks if t.video_time_s >= 1030)


def test_r8_1_an_old_track_read_inside_a_new_game_is_no_rerun():
    # One frame of the old game's track (clock 1800, its ID) inside an unnamed new game.
    new = game(1030, 0, 170, match_id=None)
    new[10] = obs(1040, 1800)
    engine, ticks = run([*finished_game(), *new])
    t = next(t for t in ticks if t.video_time_s == 1180)
    assert t.phase == "in_game" and engine.match.match_id is None


def test_r8_2_an_unnamed_rerun_finishes_the_scoreboards_id():
    rerun = [obs(1030, 0)] + game(1031, 1, 169, match_id=None)
    stream = [*provisional_result(), *rerun, *game(1200, 170, 12)]  # its ID shown again
    engine, ticks = run(stream)
    assert 112691800 in engine.finished_ids and None not in engine.finished_ids
    assert all(t.features is None for t in ticks if t.video_time_s >= 1030)


@pytest.mark.parametrize("which", ["legacy", "canonical"])
def test_r8_3_a_repeated_scoreboard_never_replaces_a_voided_result(which):
    stream = [*provisional_result(), *game(1030, 0, 170, match_id=None)]
    stream += [postgame(1202 + i, 1800) for i in range(2)]
    probe = Engine("test", REGISTRY)
    for o in provisional_result():
        probe.process(o)
    event_id = {
        "legacy": probe._event_id("match_end", "match", 1022.0),
        "canonical": next(e.event_id for e in probe.match.events if e.type == "match_end"),
    }[which]
    void = [{"kind": "void_event", "payload": {"event_id": event_id}}]
    engine, ticks = run(stream, corrections=void)
    ends = [e for t in ticks for e in t.new_events if e.type == "match_end"]
    assert len(ends) == 1 and ends[0].status == "voided"
    assert ends[0].match_key != engine.match.match_key  # still the first game's
    assert engine.match.winner is None

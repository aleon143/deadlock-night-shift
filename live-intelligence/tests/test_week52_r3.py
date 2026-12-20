"""Codex week-52 r3 (docs/reviews/live-intelligence-week52-r3.md): its engine reproductions
as regressions. Synthetic streams (label_source = synthetic)."""

import dataclasses

from helpers import REGISTRY, game, obs
from test_extras import feed_kill, feed_stream, run
from test_week52_r1 import deaths, revive_stream

from dlns_live.engine.engine import Engine


def counted(engine):
    return [d.subject for d in deaths(engine) if d.evidence["counted_as_kill"]]


def no_death_after_its_clock(ticks):
    for k in ticks:
        for e in k.new_events:
            if e.type == "death" and k.clock.game_time_s is not None:
                assert e.game_time_s <= k.clock.game_time_s, (e.game_time_s, k.clock)


# --- 1. one compact line: the same count whatever the frame timing ---------------------------


def unit_stream(n=330):
    return revive_stream([(2, 300)], ordinary=[(4, 307)], lines=[(302, 7)], compact_lines=True, n=n)


def test_1_every_frame():
    engine, _ = run(unit_stream())
    assert counted(engine) == ["slot:left:4"]


def test_1_frame_310_missing():
    stream = unit_stream()
    del stream[310]
    engine, _ = run(stream)
    assert counted(engine) == ["slot:left:4"]


def test_1_recording_ends_at_308():
    engine, _ = run(unit_stream(n=309))
    engine.finish()
    assert counted(engine) == ["slot:left:4"]


def test_1_the_unit_chosen_is_the_unit_used():
    # Two ordinary deaths share one long compact line: the closer one (304) takes its start;
    # the other gets the second unit once the line has been on screen long enough for it,
    # and keeps its own time.
    from test_week52_r1 import compact

    stream = feed_stream(340)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    for o in stream[304:]:
        o.player_dead_p["left"][4] = 0.99
    for o in stream[305:325]:
        o.killfeed = [compact(feed_kill("amber"))]
    engine, _ = run(stream)
    w = {d.subject: d.evidence["feed_witness_game_time_s"] for d in deaths(engine)}
    assert w == {"slot:left:4": 305, "slot:left:3": 300}
    assert engine.match.kills["sapphire"] == 2


# --- 2. no decision one frame before a competing line confirms -------------------------------


def two_lines(stream, a, b, frames=3):
    for at, y, width in ((a, 224, 30), (b, 264, 31)):
        for o in stream[at : at + frames]:
            o.killfeed = o.killfeed + [feed_kill("amber", y=y, width=width)]
    return stream


def test_2_an_ordinary_death_waits_for_its_own_line():
    stream = two_lines(revive_stream([(2, 300)], ordinary=[(4, 305)]), 302, 306)
    engine, _ = run(stream)
    w = {d.subject: d.evidence["feed_witness_game_time_s"] for d in deaths(engine)}
    assert w == {"slot:left:2": 302, "slot:left:4": 306}
    assert engine.match.kills["sapphire"] == 2


def test_2_a_death_at_its_deadline_waits_for_a_line_being_confirmed():
    stream = feed_stream(420)
    for o in stream[380:]:
        o.player_dead_p["left"][3] = 0.99
    for o in stream[390:]:
        o.player_dead_p["left"][4] = 0.99
    engine, _ = run(two_lines(stream, 390, 391, frames=5))
    w = {d.subject: d.evidence["feed_witness_game_time_s"] for d in deaths(engine)}
    assert w == {"slot:left:3": 390, "slot:left:4": 391}


def test_2_a_revive_waits_until_its_line_cannot_serve_a_later_death():
    stream = revive_stream([(2, 300)], ordinary=[(4, 311)], lines=[(302, 5)])
    engine, _ = run(stream)
    assert counted(engine) == ["slot:left:4"]


def test_2_waits_are_bounded():
    # A line read once as a kill and never confirmed does not hold a death past its grace.
    stream = feed_stream(340)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    stream[305].killfeed = [feed_kill("amber")]
    stream[306].killfeed = [feed_kill("amber") | {"kind": "objective", "detail": "x"}] * 1
    engine, ticks = run(stream)
    (d,) = deaths(engine)
    decided = next(k.clock.game_time_s for k in ticks if d in k.new_events)
    assert decided <= 300 + 11 + 2


# --- 3. the misread hold is not released across missing readings -----------------------------


def hold_stream(alive, unread, n=90):
    stream = game(1000, 5, n, dead={("right", 0)})
    for o in stream:
        t = o.clock.value
        if t in alive:
            o.player_dead_p["right"][0] = 0.01
        elif t in unread:
            o.player_dead_p["right"][0] = None
    return stream


def test_3_readings_either_side_of_a_long_gap_do_not_release():
    engine, _ = run(hold_stream({31, 32, 46}, set(range(33, 46))))
    assert counted(engine) == []


def test_3_readings_either_side_of_a_short_gap_do_not_release():
    engine, _ = run(hold_stream({31, 32, 36}, {33, 34, 35}))
    assert counted(engine) == []


def test_3_three_alive_readings_in_a_row_still_release():
    engine, _ = run(hold_stream({31, 32, 33}, set()))
    assert [d.game_time_s for d in deaths(engine)] == [34]


# --- 4. a line D38 rules out confirms nothing ------------------------------------------------


def early_lines_stream(lines):
    stream = feed_stream(70)
    for o in stream[31:]:
        o.player_dead_p["left"][2] = 0.99
    for o in stream[35:]:
        o.player_dead_p["left"][3] = 0.99
    for k, at in enumerate(lines):
        for o in stream[at : at + 4]:
            o.killfeed = o.killfeed + [feed_kill("amber", y=224 + 40 * k, width=30 + k)]
    return stream


def test_4_a_line_before_the_floor_adds_no_kill():
    with_early, _ = run(early_lines_stream([29, 31]))
    without, _ = run(early_lines_stream([31]))
    assert with_early.match.kills == without.match.kills
    assert all(d.evidence["feed_witness_game_time_s"] != 29 for d in deaths(with_early))


# --- 5, 6. deferred deaths: the result, the end of the recording, a step back ----------------


def deferred_stream():
    """Codex r3 #5: two confirming frames both read 300, a 13 s gap (a break), then the
    clock accepted at 299. The death at 300 is decided at the break and deferred."""
    stream = feed_stream(300)
    for v in (1300, 1301):
        o = obs(v, 300, dead={("left", 2)})
        o.killfeed = []
        stream.append(o)
    after = obs(1315, 299, dead={("left", 2)})
    after.killfeed = []
    stream.append(after)
    return stream


def postgame(v, game_time_s):
    o = obs(v, None, in_game=False)
    o.postgame = {
        "winner_screen": "left",
        "faction": {"left": "amber", "right": "sapphire"},
        "match_id": 112691800,
        "game_time_s": game_time_s,
    }
    return o


def test_5_the_scenario_defers_the_death():
    engine, ticks = run(deferred_stream())
    assert len(engine._deferred) == 1 and deaths(engine) == []
    no_death_after_its_clock(ticks)


def test_5_a_deferred_death_is_settled_before_the_result():
    engine, ticks = run([*deferred_stream(), postgame(1320, 301), postgame(1321, 301)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.evidence["engine_kills"]["sapphire"] == 1
    assert [d.game_time_s for d in deaths(engine)] == [300]
    assert engine._deferred == []
    assert [e.type for e in ticks[-1].new_events] == ["death", "match_end"]


def test_5_waiting_deaths_are_settled_before_the_result():
    stream = feed_stream(320)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    engine, ticks = run([*stream[:303], postgame(1310, 303), postgame(1311, 303)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.evidence["engine_kills"]["sapphire"] == engine.match.kills["sapphire"] == 1


def test_6_the_end_of_the_recording_publishes_off_the_clock():
    engine, ticks = run(deferred_stream())
    final = engine.finish_tick()
    assert final.phase == "finished" and final.clock.game_time_s is None
    assert [e.game_time_s for e in final.new_events if e.type == "death"] == [300]
    no_death_after_its_clock([*ticks, final])


def test_6_without_a_feed_no_death_is_published_ahead_of_the_clock():
    stream = game(1000, 3, 33)  # 3..35, no feed read
    stream += [obs(1033, 36, dead={("left", 2)}), obs(1034, 35, dead={("left", 2)})]
    stream += game(1035, 36, 10, dead={("left", 2)})
    engine, ticks = run(stream)
    no_death_after_its_clock(ticks)
    assert [d.game_time_s for d in deaths(engine)] == [36]


# --- 7, 11. the integrations: evaluation replay and pipeline ---------------------------------


def eof_stream():
    return revive_stream([(2, 300)], lines=[(301, 6)], n=310)


def test_7_cv_eval_replay_ends_with_a_settled_tick(tmp_path):
    from dlns_live.eval import cv_eval
    from dlns_live.tools import scanio

    scan = tmp_path / "scan"
    scan.mkdir()
    scanio.write_rows(scan / "obs.jsonl", [dataclasses.asdict(o) for o in eof_stream()])
    engine, ticks = cv_eval.run_engine(scan, REGISTRY)
    assert engine.match.kills["sapphire"] == 1
    final = ticks[-1]
    assert final.phase == "finished" and final.clock.game_time_s is None
    assert final.state["sides"]["sapphire"]["kills"] == 1
    assert ticks[-2].state["sides"]["sapphire"]["kills"] == 0  # earlier ticks untouched
    assert final.features is not None
    assert final.features["sapphire_kills"] in (1.0, None)


def pipeline_with(stream):
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    p = Pipeline("src", Store(":memory:"), DLNS_2026, None)
    p.engine = Engine("src", REGISTRY)
    frames = iter(stream)
    p.process_frame = lambda o: p._advance(o, persist_obs=True, publish=True)
    return p, frames


def stored_deaths(p):
    return p.store.conn.execute("SELECT count(*) FROM events WHERE type='death'").fetchone()[0]


def test_7_pipeline_run_settles_and_refreshes_the_published_state():
    class Bus:
        def __init__(self):
            self.snapshots = []

        def publish(self, s):
            self.snapshots.append(s)

    p, frames = pipeline_with(eof_stream())
    p.bus = Bus()
    p.run(frames)
    assert stored_deaths(p) == 1
    assert p.last_snapshot["phase"] == "finished"
    assert p.last_snapshot["sides"]["sapphire"]["kills"] == 1
    assert p.last_snapshot["win_probability"] is None
    assert p.bus.snapshots[-1] is p.last_snapshot
    assert any(e["type"] == "kill" for e in p.last_snapshot["recent_events"])


def test_7_a_stopped_run_is_not_finished():
    p, frames = pipeline_with(eof_stream())
    p.run(frames, max_frames=50)
    assert not p.store.finished("src")


def test_7_resume_keeps_the_finalization_of_an_ended_recording():
    p, frames = pipeline_with(eof_stream())
    p.run(frames)
    assert p.store.finished("src") and stored_deaths(p) == 1
    p.engine = Engine("src", REGISTRY)
    p.resume()
    assert stored_deaths(p) == 1
    assert p.engine.match.kills["sapphire"] == 1


def test_7_the_real_bus_accepts_the_finished_state():
    # Codex week-52 r4 A: the service validator rejected the new phase.
    from dlns_live.serve.bus import StateBus

    p, frames = pipeline_with(eof_stream())
    p.bus = StateBus()
    p.run(frames)
    latest = p.bus.latest()
    assert latest["phase"] == "finished"
    assert latest["sides"]["sapphire"]["kills"] == 1
    assert latest["win_probability"] is None

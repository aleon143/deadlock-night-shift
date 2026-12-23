"""Codex late r1 (docs/reviews/live-intelligence-late-r1.md): engine findings as regressions.
Synthetic streams (label_source = synthetic)."""

from helpers import REGISTRY, game, obs
from test_extras import run
from test_week52_r1 import deaths
from test_week52_r3 import postgame

from dlns_live.engine.engine import Engine

# --- 2. a kill counted before the clock stepped back leaves the result ------------------------


def h_stream():
    stream = game(1000, 3, 33)  # no feed read
    stream += [obs(1033, 36, dead={("left", 2)}), obs(1034, 36, dead={("left", 2)})]
    stream += [obs(1035, 35, dead={("left", 2)})]
    return stream


def test_2_kill_dated_after_the_final_clock_is_not_in_the_result():
    engine, ticks = run([*h_stream(), postgame(1036, 35), postgame(1037, 35)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.evidence["engine_kills"]["sapphire"] == 0
    (d,) = deaths(engine)
    assert d.game_time_s == 36
    assert d.status == "uncertain" and not d.evidence["counted_as_kill"]
    assert d.evidence["after_result"]
    assert engine.match.kills["sapphire"] == 0
    # The amended death is handed out again so the store replaces its row.
    assert any(e.event_id == d.event_id for t in ticks for e in t.new_events if t is not ticks[0])
    assert ticks[-1].state["sides"]["sapphire"]["kills"] == 0


def test_2_kill_within_the_final_clock_stays():
    engine, _ = run([*h_stream(), postgame(1036, 40), postgame(1037, 40)])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.evidence["engine_kills"]["sapphire"] == 1


# --- Codex late r2 ---------------------------------------------------------------------------


def test_r2_2_a_voided_result_leaves_counted_kills_alone():
    stream = [*h_stream()[:-1], postgame(1036, 35), postgame(1037, 35)]
    first, _ = run(stream)
    end_id = next(e.event_id for e in first.match.events if e.type == "match_end")
    engine, _ = run(stream, corrections=[{"kind": "void_event", "payload": {"event_id": end_id}}])
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.status == "voided" and engine.match.winner is None
    (d,) = deaths(engine)
    assert d.game_time_s == 36 and d.status == "confirmed"
    assert d.evidence["counted_as_kill"] and not d.evidence.get("after_result")
    assert engine.match.kills["sapphire"] == 1


def test_r2_4_an_excluded_revive_hypothesis_is_not_published():
    from test_week52_r3 import revive_stream

    stream = revive_stream([(2, 300)], lines=[(301, 6)])
    last_v = stream[-1].video_time_s
    engine, ticks = run([*stream, postgame(last_v + 1, 299), postgame(last_v + 2, 299)])
    (d,) = [e for e in engine.match.events if e.type == "death" and e.game_time_s == 300]
    assert d.evidence["after_result"] and not d.evidence["counted_as_kill"]
    assert all(r["event_id"] != d.event_id for r in ticks[-1].state["recent_events"])


def test_r1_2_the_amendment_rides_the_result_tick():
    engine, ticks = run([*h_stream(), postgame(1036, 35), postgame(1037, 35)])
    (d,) = deaths(engine)
    end_tick = next(t for t in ticks if any(e.type == "match_end" for e in t.new_events))
    amended = [e for e in end_tick.new_events if e.event_id == d.event_id]
    assert amended and amended[0].evidence["after_result"]


# --- Codex late r3 ---------------------------------------------------------------------------


def test_r3_1_a_voided_result_does_not_suppress_a_waiting_witnessed_kill():
    from test_week52_r3 import eof_stream

    stream = eof_stream()
    last_v = stream[-1].video_time_s
    stream += [postgame(last_v + 1, 299), postgame(last_v + 2, 299)]
    first, _ = run(stream)
    end_id = next(e.event_id for e in first.match.events if e.type == "match_end")
    engine = Engine("test", REGISTRY, [{"kind": "void_event", "payload": {"event_id": end_id}}])
    for o in stream:
        engine.process(o)
    engine.finish()
    assert engine.match.winner is None
    (d,) = deaths(engine)
    assert d.game_time_s == 300 and not d.evidence["after_result"]
    assert d.evidence["counted_as_kill"] and engine.match.kills["sapphire"] == 1

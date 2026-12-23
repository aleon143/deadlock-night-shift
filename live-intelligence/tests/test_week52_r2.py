"""Codex week-52 r2 (docs/reviews/live-intelligence-week52-r2.md): its reproductions as
regressions. Synthetic streams (label_source = synthetic)."""

import pytest
from helpers import game
from test_extras import feed_kill, feed_stream, run
from test_no_early_death import _stored, payload
from test_week52_r1 import deaths, revive_stream, slot_portraits

from dlns_live.eval.no_early_death import check, check_store

# --- A. a revive does not take a line an ordinary death is still waiting for -----------------


def test_a_a_waiting_ordinary_death_keeps_its_line_from_a_revive():
    stream = revive_stream([(2, 300)], ordinary=[(4, 309)], lines=[(302, 5)])
    for o in stream[290:]:
        if o.clock.value >= 320:
            o.player_dead_p["left"][4] = 0.01  # respawned
    engine, _ = run(stream)
    counted = [d.subject for d in deaths(engine) if d.evidence["counted_as_kill"]]
    assert counted == ["slot:left:4"]


# --- B. two known deaths and two lines: both are witnessed -----------------------------------


def test_b_two_deaths_two_lines_both_witnessed():
    stream = feed_stream(330)
    for o in stream[300:]:
        o.player_dead_p["left"][3] = 0.99
    for o in stream[301:]:
        o.player_dead_p["left"][4] = 0.99
    for at, y, width in ((288, 224, 30), (301, 264, 31)):
        for o in stream[at : at + 5]:
            o.killfeed = o.killfeed + [feed_kill("amber", y=y, width=width)]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 2
    witnesses = sorted(d.evidence["feed_witness_game_time_s"] for d in deaths(engine))
    assert witnesses == [288, 301]


# --- C. nothing dated at or before 30 s ------------------------------------------------------


def test_c_an_early_death_is_rejected_whatever_another_portrait_did():
    stream = game(1000, 3, 40)
    for o in stream:
        t = o.clock.value
        if 18 <= t <= 32:
            o.player_dead_p["left"][0] = None  # unread past the floor: coverage lost
        if t >= 30:
            o.player_dead_p["left"][4] = 0.99
    engine, _ = run(stream)
    assert all(d.game_time_s > 30 for d in deaths(engine))
    assert engine.match.kills == {"amber": 0, "sapphire": 0}


def test_c_a_kill_line_before_the_floor_does_not_date_a_later_death():
    stream = feed_stream(60)
    for o in stream[35:]:
        o.player_dead_p["left"][2] = 0.99
    for o in stream[29:35]:
        o.killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    (d,) = deaths(engine)
    assert d.game_time_s == 35


def test_c_dead_at_first_sight_is_judged_on_its_first_reading():
    stream = game(1000, 3, 27)
    for o in stream:
        o.player_dead_p["left"][2] = None  # first read at 30, confirmed at 31
    stream += game(1027, 30, 20, dead={("left", 2)})
    engine, _ = run(stream)
    assert engine.match.kills_complete is True and deaths(engine) == []


# --- D. one stray alive reading does not end a misread hold ----------------------------------


def test_d_a_single_alive_reading_does_not_release_the_hold():
    stream = game(1000, 5, 90, dead={("right", 0)})
    for o in stream:
        t = o.clock.value
        if t == 33:
            o.player_dead_p["right"][0] = 0.01
        o.portraits = slot_portraits(right={0: 15 - (t - 70)} if 70 <= t < 85 else {})
    engine, _ = run(stream)
    assert [d.game_time_s for d in deaths(engine)] == [71]


# --- E. the end of the recording and settlement dates ----------------------------------------


def test_e_a_death_waiting_at_the_end_of_the_recording_is_decided():
    # The integrations (cv_eval.run_engine, Pipeline.run) are tested in test_week52_r3.py.
    stream = revive_stream([(2, 300)], lines=[(301, 6)], n=310)
    engine, ticks = run(stream)
    assert engine.match.kills["sapphire"] == 0  # still waiting
    events = engine.finish()
    assert [e.evidence["counted_as_kill"] for e in events] == [True]
    assert engine.match.kills["sapphire"] == 1


def test_e_settlement_at_a_break_publishes_no_future_death():
    # The clock goes 301 -> 299, past the tracker's tolerance, so this does not defer; the
    # deferred case is test_week52_r3.py::test_5_the_scenario_defers_the_death.
    stream = revive_stream([(2, 300)], lines=[(300, 2)], n=302)
    stream += game(1315, 299, 10)  # a 13 s gap (break), then a clock one second back
    engine, ticks = run(stream)
    for k in ticks:
        for e in k.new_events:
            if e.type == "death" and k.clock.game_time_s is not None:
                assert e.game_time_s <= k.clock.game_time_s


# --- G. the roster check ---------------------------------------------------------------------


def test_g_a_repeated_player_hides_a_missing_one():
    p = payload([18])
    p["players"][0] = dict(p["players"][2])  # same team, same slot twice
    with pytest.raises(ValueError):
        check(True, p)
    store = _stored(game(1000, 25, 40))
    (r,) = check_store(store, load=lambda _mid: p)
    assert r["status"] == "unusable"


def test_g_a_bad_death_record_is_unusable():
    p = payload([300])
    p["players"][1]["death_details"] = [{"time": 5}]
    with pytest.raises(ValueError):
        check(True, p)

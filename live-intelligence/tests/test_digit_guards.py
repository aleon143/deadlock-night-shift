"""Guards against a digit read wrong at full confidence (720p measurement, docs/reports/res720.md):
a clock one digit off the live clock is no forward jump for as long as that digit stays on screen;
an unregistered match ID that is a misread of a registered game read on screen counts for it.
`r9_N`: finding N of Codex late round 9. `label_source = synthetic`."""

from __future__ import annotations

import pytest
from helpers import REGISTRY, FakeRegistry, game, obs

from dlns_live.engine.clock import ClockTracker, digit_slip
from dlns_live.engine.engine import Engine

MISREAD = 112691900  # 112691800 with an 8 read as a 9: not in the registry


def feed(tracker, readings):
    return [tracker.update(v, c) for v, c in readings]


def started(tracker, clock=340, video=1000.0):
    feed(tracker, [(video + i, clock + i) for i in range(3)])
    return tracker


def test_digit_slip_names_the_one_digit_that_differs():
    assert digit_slip(411, 351) == 3  # 6:51 against 5:51: minutes
    assert digit_slip(371, 351) is None  # 6:11 against 5:51: two digits
    assert digit_slip(335, 315) == 1  # 5:35 against 5:15: seconds tens
    assert digit_slip(357, 351) == 0  # seconds ones
    assert digit_slip(600, 540) is None  # 10:00 against 9:00: lengths differ
    assert digit_slip(-5, 10) is None


def jumps(out):
    return [i for i, d in enumerate(out) if d.discontinuity == "forward_jump"]


def test_a_run_of_minute_misreads_is_no_jump():
    # 720p week 57: "5:51" read as "6:51" on five frames in a row.
    t = started(ClockTracker(), clock=348, video=1000.0)  # 5:48 .. 5:50
    out = feed(t, [(1003.0 + i, 411 + i) for i in range(6)])  # 6:51 .. 6:56
    assert all(d.status == "pending" and d.game_time_s is None for d in out)
    back = t.update(1009.0, 357)  # the minute digit read right again
    assert back.status == "live" and back.game_time_s == 357 and back.discontinuity is None


def test_a_real_jump_one_digit_off_is_accepted_once_the_digit_would_have_changed():
    t = started(ClockTracker(), clock=348, video=1000.0)
    out = feed(t, [(1003.0 + i, 411 + i) for i in range(90)])
    assert jumps(out) == [75] and out[75].game_time_s == 411 + 75
    assert all(d.status == "pending" for d in out[:75])  # never a clock that is wrong


def test_a_seconds_tens_misread_is_held_for_at_most_fifteen_seconds():
    t = started(ClockTracker(), clock=312, video=1000.0)  # 5:12 .. 5:14
    out = feed(t, [(1003.0 + i, 335 + i) for i in range(20)])  # 5:35 ..: a cut of 20 s
    assert jumps(out) == [15]


def test_r9_3_a_pause_during_a_misread_is_no_jump():
    t = started(ClockTracker(), clock=348, video=1000.0)
    out = feed(t, [(1003.0 + i, 411) for i in range(8)])  # paused at 5:51, read as 6:51
    out += feed(t, [(1011.0 + i, 351 + i) for i in range(3)])
    assert not jumps(out) and [d.game_time_s for d in out[-3:]] == [351, 352, 353]


def test_r9_3_unreadable_frames_inside_a_misread_do_not_end_the_hold():
    t = started(ClockTracker(), clock=348, video=1000.0)
    out = feed(t, [(1003.0 + i, 411 + i) for i in range(5)])
    out += feed(t, [(1008.0, None), (1009.0, None), (1010.0, None), (1011.0, 415)])
    assert not jumps(out)


def test_r9_6_stray_readings_do_not_extend_the_hold():
    t = ClockTracker()
    feed(t, [(float(i), i) for i in range(40)])
    strays = {100, 160, 220}
    out = feed(t, [(float(v), 903 if v in strays else v + 60) for v in range(40, 240)])
    assert len(jumps(out)) == 1 and 75 <= jumps(out)[0] <= 80


def test_r9_2_no_death_is_dated_inside_a_hold():
    e = _engine()
    for o in game(0, 0, 40):
        e.process(o)
    ticks = [
        e.process(obs(v, v + 60, dead={("left", 1)} if v < 65 else ())) for v in range(40, 130)
    ]
    assert any(t.clock.discontinuity == "forward_jump" for t in ticks)
    deaths = [x for t in ticks for x in t.new_events if x.type == "death"]
    assert not [d for d in deaths if d.status == "confirmed"]
    assert e.match is not None and not e.match.kills_complete


def test_a_jump_more_than_one_digit_off_still_needs_only_five_frames():
    t = started(ClockTracker(), clock=348, video=1000.0)
    out = feed(t, [(1003.0 + i, 1203 + i) for i in range(6)])  # 20:03: three digits off
    assert [d.status for d in out[:4]] == ["pending"] * 4
    assert out[4].discontinuity == "forward_jump"


def test_a_backward_digit_misread_is_not_taken_as_live():
    # Backward readings are replays or misreads the replay rules already handle; the guard
    # covers forward ones only.
    t = started(ClockTracker(), clock=411, video=1000.0)  # 6:51 ..
    d = t.update(1003.0, 354)  # 5:54
    assert d.status == "pending" and d.game_time_s is None


def _engine():
    return Engine("test", REGISTRY)


def play(e, ids, v=1000, clock=100, **kw):
    """One frame a second with the given match IDs; the ID published on each."""
    return [
        e.process(obs(v + i, clock + i, match_id=m, **kw)).state["match_id"]
        for i, m in enumerate(ids)
    ]


R = 112691800


def test_an_unregistered_misread_yields_to_the_registered_game_on_screen():
    e = _engine()
    shown = play(e, [MISREAD, MISREAD, R, MISREAD, MISREAD, MISREAD, R] + [MISREAD] * 20)
    assert set(shown) == {None, R}  # the wrong ID was never published
    assert shown[-1] == R and e.match.registry_known is True


def test_one_read_of_a_registered_id_does_not_name_a_game():
    e = _engine()
    shown = play(e, [MISREAD] * 8 + [R] + [MISREAD] * 2)
    assert set(shown) == {None}


def test_a_registered_neighbour_never_read_only_delays_an_unregistered_id():
    e = _engine()
    shown = play(e, [MISREAD] * 14)
    assert shown[10] is None and shown[-1] == MISREAD
    assert e.match.registry_known is False


def test_r9_9_one_registered_read_in_the_window_is_no_veto():
    e = _engine()
    assert play(e, ([R] + [MISREAD] * 11) * 3)[-1] == MISREAD


def test_r9_9_misreads_count_when_the_registered_id_leads_too():
    e = _engine()
    assert play(e, [R, MISREAD, 112691901, R, 112691902] * 10)[-1] == R


def test_r9_1_a_followed_game_is_never_renamed():
    e = _engine()
    play(e, [MISREAD] * 14)
    first = e.match
    play(e, [R] * 20, v=1014, clock=114)
    assert first.match_id == MISREAD


def test_r9_4_a_misread_of_two_registered_games_counts_for_neither():
    a, b, x = 85617616, 85617626, 85617636
    for order in ((a, b), (b, a)):
        reg = FakeRegistry(games={k: REGISTRY.games[R] for k in order})
        e = Engine("test", reg)
        shown = play(e, [a, b, a, b, x, x, x] + [b] * 16)
        assert a not in shown and shown[-1] == b


def test_r9_7_a_manual_correction_starts_its_own_game():
    fix = {"kind": "set_match_id", "payload": {"match_id": 112691901, "from_s": 14, "to_s": 40}}
    e = Engine("test", REGISTRY, [fix])
    play(e, [MISREAD] * 14, v=0, clock=40)
    first = e.match
    play(e, [112691901] * 10, v=14, clock=0)
    assert first.match_id == MISREAD
    assert e.match is not first and e.match.first_video_time_s == 14


def test_r9_8_teams_on_screen_that_contradict_the_registry_stop_the_inference():
    e = _engine()
    swapped = ("MELEE CREEPS", "NEW LEGACY")  # the registry has them the other way round
    shown = play(e, [MISREAD] * 10 + [R] * 2 + [MISREAD] * 60, names=swapped)
    assert R not in shown and shown[-1] == MISREAD


def test_a_game_followed_under_its_misread_is_not_started_twice():
    e = _engine()
    shown = play(e, [MISREAD] * 10 + [R] * 2 + [MISREAD] * 20, names=("OTHER A", "OTHER B"))
    assert len(set(shown) - {None}) == 1


def test_r9_10_the_misread_that_named_a_game_keeps_it_settled_and_ends_a_hold():
    e = _engine()
    play(e, [MISREAD, R, MISREAD, R] + [MISREAD] * 20)
    assert e.match.match_id == R and e.identity_settled
    play(e, [123456789], v=1024, clock=124)
    assert e.held == "pending"
    play(e, [MISREAD] * 3, v=1025, clock=125)
    assert e.held is None and e.match.match_id == R


def test_an_unregistered_id_far_from_every_registered_game_is_still_followed():
    e = _engine()
    for o in game(1000, 100, 8, match_id=123456789):
        e.process(o)
    assert e.match.match_id == 123456789 and e.match.registry_known is False


def test_without_a_registry_nothing_changes():
    e = Engine("test")
    for o in game(1000, 100, 8, match_id=MISREAD):
        e.process(o)
    for o in game(1008, 108, 6, match_id=112691800):
        e.process(o)
    # No registry: no way to tell which ID is real; the right one is taken for a misread of
    # the one followed, as before.
    assert e.match.match_id == MISREAD


@pytest.mark.parametrize(("before", "named"), [(8, MISREAD), (5, R)])
def test_r9_5_a_rerun_is_recognised_whichever_id_named_the_game(before, named):
    # Misreads on the game and on the start of its rerun, then the right ID. Eight before the
    # rerun fill the vote window, so the misread names the game; five do not.
    e = _engine()
    play(e, [MISREAD] * before, v=0, clock=1000)
    play(e, [MISREAD] * 5 + [R] * 100, v=before, clock=0)
    ticks = [
        e.process(obs(before + c, c, static=False, dead={("left", 1)} if c >= 155 else ()))
        for c in range(105, 175)
    ]
    assert e.match.match_id == named and ticks[-1].phase == "replay"
    assert not [x for t in ticks for x in t.new_events if x.type == "death"]

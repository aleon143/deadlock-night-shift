"""Guards against a digit read wrong at full confidence (720p measurement, docs/reports/res720.md):
a clock one digit off the live clock is a misread, not a forward jump, for as long as that digit
stays on screen; an unregistered match ID within a misread of a registered game read on screen
yields to it. `label_source = synthetic`."""

from __future__ import annotations

from helpers import REGISTRY, game, obs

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


def test_a_run_of_minute_misreads_stays_on_the_live_clock():
    # 720p week 57: "5:51" read as "6:51" on five frames in a row.
    t = started(ClockTracker(), clock=348, video=1000.0)  # 5:48 .. 5:50
    out = feed(t, [(1003.0 + i, 411 + i) for i in range(6)])  # 6:51 .. 6:56
    # The first four are misreads like any other; the fifth used to be a forward jump.
    assert [d.status for d in out] == ["pending"] * 4 + ["live"] * 2
    assert [d.game_time_s for d in out[4:]] == [355, 356]
    assert not any(d.discontinuity for d in out)
    back = t.update(1009.0, 357)  # the minute digit read right again
    assert back.status == "live" and back.game_time_s == 357 and back.discontinuity is None


def test_a_real_jump_one_digit_off_is_accepted_once_the_digit_would_have_changed():
    t = started(ClockTracker(), clock=348, video=1000.0)
    out = feed(t, [(1003.0 + i, 411 + i) for i in range(90)])
    jumps = [i for i, d in enumerate(out) if d.discontinuity == "forward_jump"]
    assert len(jumps) == 1
    i = jumps[0]
    assert 75 <= i <= 76 and out[i].game_time_s == 411 + i
    assert all(d.game_time_s == 351 + k for k, d in enumerate(out[:i]) if k >= 4)
    assert out[-1].game_time_s == 411 + 89


def test_a_seconds_tens_misread_is_held_for_at_most_fifteen_seconds():
    t = started(ClockTracker(), clock=312, video=1000.0)  # 5:12 .. 5:14
    # 5:15 .. read as 5:35 ..: the tens digit of the seconds; a real cut of 20 s past 15 s.
    out = feed(t, [(1003.0 + i, 335 + i) for i in range(20)])
    jumps = [i for i, d in enumerate(out) if d.discontinuity == "forward_jump"]
    assert jumps and 15 <= jumps[0] <= 16
    # Before it, the frames counted as the live clock.
    held = list(enumerate(out[: jumps[0]]))[4:]
    assert held and all(d.status == "live" and d.game_time_s == 315 + k for k, d in held)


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


def test_an_unregistered_misread_yields_to_the_registered_game_on_screen():
    e = _engine()
    ids = [MISREAD, MISREAD, 112691800, MISREAD, MISREAD, MISREAD, 112691800, MISREAD]
    ticks = [e.process(obs(1000 + i, 100 + i, match_id=m)) for i, m in enumerate(ids)]
    ticks += [e.process(o) for o in game(1008, 108, 5, match_id=MISREAD)]
    named = {t.match.match_id for t in ticks if t.match is not None}
    assert named <= {None, 112691800}
    assert e.match.match_id == 112691800 and e.match.registry_known is True


def test_a_followed_misread_is_renamed_in_place_when_the_registered_game_is_read():
    e = _engine()
    for o in game(1000, 100, 8, match_id=MISREAD):  # the right ID never read yet
        e.process(o)
    first = e.match
    assert first.match_id == MISREAD and first.registry_known is False
    for o in game(1008, 108, 6, match_id=112691800):
        e.process(o)
    assert e.match is first  # the same game, its state kept
    assert e.match.match_id == 112691800 and e.match.registry_known is True
    assert e.match.match_key.endswith("#112691800")
    assert all(ev.match_key == e.match.match_key for ev in e.match.events)


def test_one_read_of_a_registered_id_does_not_rename_a_game():
    e = _engine()
    ids = [MISREAD] * 8 + [112691800] + [MISREAD] * 4
    for i, m in enumerate(ids):
        e.process(obs(1000 + i, 100 + i, match_id=m))
    assert e.match is not None and e.match.match_id == MISREAD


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

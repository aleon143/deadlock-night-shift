from dlns_live.engine.clock import ClockTracker


def feed(tracker, readings):
    return [tracker.update(v, c) for v, c in readings]


def started(tracker, clock=100, video=1000.0):
    feed(tracker, [(video + i, clock + i) for i in range(3)])
    return tracker


def test_needs_agreement_before_first_clock():
    t = ClockTracker()
    out = feed(t, [(0.0, 10), (1.0, 11), (2.0, 12), (3.0, 13)])
    assert [d.status for d in out] == ["pending", "pending", "live", "live"]
    assert out[-1].game_time_s == 13


def test_single_misread_is_dropped_and_does_not_move_the_clock():
    t = started(ClockTracker())
    bad = t.update(1003.0, 903)  # 1:43 read as 15:03
    good = t.update(1004.0, 104)
    assert bad.status == "pending" and bad.game_time_s is None
    assert good.status == "live" and good.game_time_s == 104


def test_pause_is_accepted_and_reported():
    t = started(ClockTracker())
    out = feed(t, [(1003.0 + i, 102) for i in range(6)])
    assert out[0].status == "live"
    assert out[-1].status == "paused" and out[-1].game_time_s == 102
    after = t.update(1009.0, 103)
    assert after.status == "live"


def test_replay_runs_on_its_own_track_and_live_clock_survives():
    t = started(ClockTracker(), clock=600)
    # Live clock was 602 at video 1002. A replay of 30 s earlier plays for 20 s.
    replay = feed(t, [(1003.0 + i, 572 + i) for i in range(20)])
    assert all(d.game_time_s is None for d in replay)
    assert [d.status for d in replay[:3]] == ["pending", "pending", "replay"]
    assert replay[-1].status == "replay"
    back = t.update(1023.0, 623)  # live again: 602 + 21 s
    assert back.status == "live" and back.game_time_s == 623


def test_replay_overtaking_the_live_clock_is_still_a_replay():
    # A replay of the last 10 s reaches clock values the paused-range check would accept.
    t = started(ClockTracker(), clock=600)
    replay = feed(t, [(1003.0 + i, 592 + i) for i in range(15)])  # reaches 606 > 602
    assert all(d.status in ("pending", "replay") for d in replay)
    assert all(d.game_time_s is None for d in replay)
    back = t.update(1018.0, 618)
    assert back.status == "live"


def test_long_backward_track_becomes_a_reset():
    t = started(ClockTracker(), clock=1500)
    out = feed(t, [(1003.0 + i, 5 + i) for i in range(160)])
    resets = [d for d in out if d.discontinuity == "reset"]
    assert len(resets) == 1
    assert out[-1].status == "live" and out[-1].game_time_s == 164


def test_forward_jump_needs_five_frames_and_is_flagged():
    t = started(ClockTracker())
    out = feed(t, [(1003.0 + i, 400 + i) for i in range(6)])
    assert [d.status for d in out[:4]] == ["pending"] * 4
    assert out[4].discontinuity == "forward_jump" and out[4].game_time_s == 404
    assert out[5].status == "live"


def test_gap_in_video_keeps_clock_if_it_kept_running_or_paused():
    t = started(ClockTracker())
    assert t.update(1300.0, 400).status == "live"  # ran through an ad break
    assert t.update(1400.0, 420).status == "live"  # partly paused meanwhile


def test_missing_reading_reports_no_reading():
    t = started(ClockTracker())
    assert t.update(1003.0, None).status == "no_reading"


def test_one_cut_inside_a_highlight_reel_does_not_end_the_replay():
    t = started(ClockTracker(), clock=1690)
    reel = feed(t, [(1100.0 + i, 900 + i) for i in range(10)])  # highlights after the game
    assert reel[-1].status == "replay"
    cut = t.update(1110.0, 1760)  # a clip that happens to fit "paused, then running"
    assert cut.status == "replay" and cut.game_time_s is None
    more = feed(t, [(1111.0 + i, 400 + i) for i in range(5)])
    assert all(d.game_time_s is None for d in more)

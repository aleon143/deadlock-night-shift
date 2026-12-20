"""Codex week-40 r1 findings 1, 2, 11 and 14 (kill-feed state in the engine), label_source =
synthetic: these test logic, not real-footage accuracy."""

import numpy as np
import pytest
from helpers import game
from test_extras import credits, feed_kill, run, trusted_feed_then

from dlns_live.engine.extras import ExtraTracker
from dlns_live.vision.killfeed import FeedEntry, FeedTracker


def test_w40_1_an_expired_events_witness_use_never_passes_to_a_new_event():
    # Events are created, consumed and dropped from the closed list again and again. Use
    # was keyed by id(), which Python reuses once an event is freed: a fresh line inherited
    # the old one's exhausted capacity (Codex week40 r1 #1).
    x = ExtraTracker()
    for k in range(60):
        t0 = 200 * k
        for t in range(t0, t0 + 4):
            x._feed_kill_lines([feed_kill("amber")], t)
        x._feed_kill_lines([], t0 + 10)
        assert x.take_feed_witness("amber", t0, -2, 10) == t0, k
        assert x.take_feed_witness("amber", t0, -2, 10) is None  # one 4 s line, one death
        x._feed_kill_lines([], t0 + 130)  # the event leaves the closed list
        assert not x.feed_tracker.closed and not x.feed_tracker.open


def compact_kill():
    line = feed_kill("amber")
    line["fingerprint"] = [*line["fingerprint"], "compact"]
    return line


def compact_feed_stream(seconds=1400, with_credits=False):
    """The feed is read on every frame from the start, in the compact style (week 40): a kill
    line now and then, empty otherwise. It cannot classify Mid Boss lines."""
    stream = game(1000, 0, seconds)
    for i, o in enumerate(stream):
        o.killfeed = [compact_kill()] if i % 100 < 5 else []
        if with_credits:
            o.portraits = credits(False)
    return stream


def test_w40_2_a_compact_feed_is_not_mid_boss_coverage():
    _, ticks = run(compact_feed_stream())
    assert ticks[-1].features["amber_mid_boss"] is None
    assert ticks[-1].features["sapphire_mid_boss"] is None


def test_w40_2_credit_boxes_still_cover_mid_boss_beside_a_compact_feed():
    _, ticks = run(compact_feed_stream(with_credits=True))
    assert ticks[-1].features["amber_mid_boss"] == 0.0


def test_w40_2_a_finals_style_feed_is_still_mid_boss_coverage():
    stream = game(1000, 0, 400)
    for i, o in enumerate(stream):
        o.killfeed = [feed_kill("amber")] if i % 100 < 5 else []
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] == 0.0


def objective_like(line):
    return {**line, "kind": "objective", "detail": "guardian", "confidence": 0.8}


def test_w40_11_one_kill_frame_and_one_objective_frame_confirm_no_death():
    # The weighted winner is "kill" (0.9 > 0.8) but only one frame read a kill.
    stream = trusted_feed_then({("left", 4)})
    stream[384].killfeed = [feed_kill("amber")]
    stream[385].killfeed = [objective_like(feed_kill("amber"))]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 2


def test_w40_11_two_kill_frames_among_other_readings_still_confirm():
    stream = trusted_feed_then({("left", 4)})
    stream[384].killfeed = [feed_kill("amber")]
    stream[385].killfeed = [objective_like(feed_kill("amber"))]
    stream[386].killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 3


def entry(kind="kill", detail="kill", conf=0.9):
    return FeedEntry(
        kind=kind,
        killer_faction="sapphire",
        killer_hero_id=None,
        victim_faction="amber",
        victim_hero_id=None,
        confidence=conf,
        box=(0, 224, 222, 266),
        detail=detail,
        fingerprint=(kind, detail, "sapphire", "amber", None, None, 30, 20),
    )


def test_w40_11_tracker_counts_frames_per_kind():
    tr = FeedTracker()
    tr.update(0.0, [entry()])
    tr.update(0.5, [entry("objective", "guardian", 0.8)])
    (ev,) = tr.finish()
    assert ev.kind == "kill" and ev.frames == 2
    assert ev.kind_frames == {"kill": 1, "objective": 1}


def test_w40_11_reader_evaluation_needs_two_kill_frames(monkeypatch):
    from dlns_live.tools import eval_killfeed as ek

    def events(mixed):
        tr = FeedTracker()
        tr.update(100.0, [entry()])
        tr.update(100.5, [entry("objective", "guardian", 0.8) if mixed else entry()])
        return tr.finish()

    truth = {
        "mid_boss": [],
        "objectives": [],
        "deaths": [
            {
                "t": 99.0,
                "victim_faction": "amber",
                "victim_hero": 9,
                "killer_faction": "sapphire",
                "killer_hero": 7,
            }
        ],
    }
    monkeypatch.setattr(ek, "api_truth", lambda mid: truth)
    monkeypatch.setitem(ek.GAMES, -1, (None, None, "test"))
    monkeypatch.setitem(ek.ENGINE_EVAL, -1, None)
    times = np.arange(95.0, 110.0, 0.5)
    for mixed, detected in ((False, 1), (True, 0)):
        monkeypatch.setattr(ek, "read_events", lambda *a, m=mixed, **k: (events(m), times))
        assert ek.score(-1, matcher=None)["kills"]["detected"] == detected


@pytest.mark.parametrize(
    "fingerprint",
    [None, [], ["kill", "kill", "sapphire", "amber", 7, 9], [0, 0, 0, 0, 0, 0, "30", 20]],
)
def test_w40_14_a_feed_entry_without_a_usable_fingerprint_is_skipped(fingerprint):
    line = feed_kill("amber")
    if fingerprint is None:
        del line["fingerprint"]
    else:
        line["fingerprint"] = fingerprint
    claim = {**line, "kind": "mid_boss", "detail": "rejuv_claimed", "killer_faction": "amber"}
    stream = game(1000, 0, 60)
    for o in stream:
        o.killfeed = [line, claim]
    engine, _ = run(stream)  # did not raise
    assert not engine.extras.feed_tracker.open and not engine.extras.feed_tracker.closed
    # The claim lines do not need the tracker: they still decide a claim.
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]


def test_w40_14_numpy_integer_geometry_is_still_tracked():
    from dlns_live.engine.extras import _trackable

    e = entry()
    np_e = FeedEntry(
        **{
            **e.__dict__,
            "box": tuple(np.int64(v) for v in e.box),
            "fingerprint": (*e.fingerprint[:6], np.int64(30), np.int64(20)),
        }
    )
    assert _trackable(e) and _trackable(np_e)

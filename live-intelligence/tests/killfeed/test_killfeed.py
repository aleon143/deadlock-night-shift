"""Kill feed reader on small real crops of the NA finals broadcast (development games).

Fixtures are feed crops (x 0-400, from y 196) of 112691800 and 112714806 frames; what each
line shows was checked by eye and agrees with the API payload of the match.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.vision.killfeed import (
    FeedEntry,
    FeedTracker,
    HeroMatcher,
    _classify_tail,
    read_banner,
    read_killfeed,
)

FIX = Path(__file__).parent / "fixtures"


def frame(name: str, y0: int = 196) -> np.ndarray:
    crop = cv2.imread(str(FIX / name))
    assert crop is not None, name
    full = np.zeros((1080, 1920, 3), np.uint8)
    full[y0 : y0 + crop.shape[0], : crop.shape[1]] = crop
    return full


def summary(entries: list[FeedEntry]) -> list[tuple]:
    return [(e.kind, e.detail, e.killer_faction, e.victim_faction) for e in entries]


def test_mid_boss_kill_line_and_kills():
    # Clock 16:22 of 112691800: JonJon (sapphire) kills Eido, then the Mid Boss (API:
    # team_killed = sapphire at 974 s), Saiah kills Venial.
    got = read_killfeed(frame("feed_112691800_t982.png"))
    assert summary(got) == [
        ("kill", "kill", "sapphire", "amber"),
        ("mid_boss", "killed", "sapphire", None),
        ("kill", "kill", "sapphire", "amber"),
    ]
    assert [e.box[1] for e in got] == sorted(e.box[1] for e in got)  # top to bottom


def test_hero_icons_read():
    got = read_killfeed(frame("feed_112691800_t982.png"))
    # API: JonJon plays hero 84, Eido hero 50; Saiah 67, Venial 18.
    assert (got[0].killer_hero_id, got[0].victim_hero_id) == (84, 50)
    assert (got[2].killer_hero_id, got[2].victim_hero_id) == (67, 18)
    no_hero = read_killfeed(frame("feed_112691800_t982.png"), matcher=None)
    assert all(e.killer_hero_id is None and e.victim_hero_id is None for e in no_hero)
    assert summary(no_hero) == summary(got)


def test_mid_boss_with_glowing_urn_carrier_and_claim():
    # 112714806 at 26:08: Zeno (amber) carries the urn, so his panel glows cyan; the Mid
    # Boss line must still be found, and the claim (gold ankh) gives the claiming side.
    got = summary(read_killfeed(frame("feed_112714806_t1568.png")))
    assert ("mid_boss", "killed", "amber", None) in got
    assert ("mid_boss", "rejuv_claimed", "amber", None) in got
    assert ("kill", "kill", "amber", "sapphire") in got


def test_objective_line():
    # 112691800 at 5:51: JonJon (sapphire) kills the amber lane guardian (API objective 4,
    # team 0, destroyed at 351 s).
    got = read_killfeed(frame("feed_112691800_t351.png"))
    assert summary(got) == [("objective", "guardian", "sapphire", "amber")]
    assert got[0].victim_hero_id is None


def test_revive_and_soul_bag_lines():
    got = summary(read_killfeed(frame("feed_112691800_t1006.png")))
    assert ("other", "revived", "amber", None) in got
    assert ("other", "soul_bag_stolen", "amber", None) in got


def test_empty_frame_has_no_lines():
    assert read_killfeed(np.zeros((1080, 1920, 3), np.uint8)) == []


def test_layout_extra_region_is_used():
    class Layout:
        extra = {"killfeed": (0, 900, 480, 1000)}  # somewhere the feed is not

    assert read_killfeed(frame("feed_112691800_t982.png"), Layout()) == []


def test_banner_is_none_on_this_broadcast():
    assert read_banner(frame("feed_112691800_t982.png")) is None


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"gold": 200, "gold_x": 20, "white_w": 0, "white_x": -1, "white": 0}, "rejuv_claimed"),
        ({"gold": 200, "gold_x": 90, "white_w": 60, "white_x": 30, "white": 300}, "revived"),
        ({"lgreen": 150}, "soul_bag_stolen"),
        ({"white_w": 54, "teal": 30}, "killed"),
        ({"cyan": 120}, "urn"),
        ({"cyan": 120, "white_w": 68}, "urn_returned"),
        ({"white_w": 88}, "rift_secured"),
        ({}, "unknown"),
    ],
)
def test_tail_rules(features, expected):
    base = dict.fromkeys(
        ("gold", "cyan", "teal", "white", "white_w", "red", "lgreen", "green"), 0.0
    )
    base.update(gold_x=-1.0, white_x=-1.0)
    base.update(features)
    assert _classify_tail(base)[1] == expected


def _entry(y: int, w0: int = 25, kind="kill", killer=84, victim=50) -> FeedEntry:
    return FeedEntry(
        kind=kind,
        killer_faction="sapphire",
        killer_hero_id=killer,
        victim_faction="amber",
        victim_hero_id=victim,
        confidence=0.9,
        box=(0, y, 266, y + 42),
        detail=kind,
        killer_hero_conf=0.8,
        victim_hero_conf=0.8,
        fingerprint=(kind, kind, "sapphire", "amber", killer, victim, w0, 14),
    )


def test_tracker_one_event_per_line_as_it_slides_up():
    tr = FeedTracker()
    assert len(tr.update(10.0, [_entry(280)])) == 1
    assert tr.update(10.5, [_entry(280)]) == []
    assert tr.update(11.0, [_entry(221)]) == []  # older line left: this one slid up
    new = tr.update(11.5, [_entry(221), _entry(280, w0=30)])  # a second, different line
    assert len(new) == 1
    events = tr.finish()
    assert len(events) == 2
    assert events[0].frames == 4 and events[0].first_seen == 10.0
    assert events[0].killer_hero_id == 84 and events[0].victim_hero_id == 50


def test_tracker_votes_kind_and_closes_after_gap():
    tr = FeedTracker(ttl_s=3.0)
    tr.update(0.0, [_entry(221)])
    tr.update(0.5, [_entry(221, kind="objective")])  # one misread frame votes, never splits
    tr.update(1.0, [_entry(221)])
    tr.update(10.0, [_entry(221)])  # same look, long after: a new line
    events = tr.finish()
    assert [ev.kind for ev in events] == ["kill", "kill"]
    assert events[0].frames == 3


def test_line_never_moves_down():
    tr = FeedTracker()
    tr.update(0.0, [_entry(221)])
    assert len(tr.update(0.5, [_entry(221), _entry(280)])) == 1


def test_matcher_roundtrip_and_candidates(tmp_path):
    m = HeroMatcher.load_default()
    assert m is not None and m.coef.shape[0] == len(m.classes)
    path = tmp_path / "m.npz"
    m.save(path)
    m2 = HeroMatcher.load(path)
    vec = np.zeros(m.coef.shape[1], np.float32)
    assert m2.predict(vec) == m.predict(vec)
    hero, _ = m.predict(vec, 1, candidates=[int(m.classes[-1])])
    assert hero in (None, int(m.classes[-1]))

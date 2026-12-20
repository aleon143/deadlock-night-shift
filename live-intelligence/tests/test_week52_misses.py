"""Fixes for the week-52 misses checked by eye (docs/reports/week52-misses-by-eye.md):
a portrait stuck dead, long player names in the compact feed, feed time over portrait time,
and a kill line on a Rejuvenator revive. Synthetic streams and panels (label_source =
synthetic), except the template file itself, which was cut from week-52 footage."""

import cv2
import numpy as np
from helpers import game
from test_extras import feed_kill, feed_stream, portraits, run

from dlns_live.engine.engine import STUCK_MIN_READS
from dlns_live.vision import killfeed_compact as kc

# --- A. a portrait the classifier holds dead all game ---------------------------------------


def stuck_stream(countdowns=((150, 15), (250, 12))):
    """Left (amber) slot 2 is rated dead on every frame from 0:03; its countdown ticks only
    in `countdowns` (start game time, first value)."""
    stream = game(1000, 3, 300, dead={("left", 2)})
    for o in stream:
        o.portraits = {"left": portraits(), "right": portraits()}
    for start, first in countdowns:
        for k in range(first):
            o = stream[start - 3 + k]
            left = portraits()
            left[2]["respawn_s"] = first - k
            o.portraits = {"left": left, "right": portraits()}
    return stream


def test_a_portrait_stuck_dead_counts_its_deaths_from_the_countdown():
    engine, _ = run(stuck_stream())
    assert engine.match.kills["sapphire"] == 2
    deaths = [e for e in engine.match.events if e.type == "death"]
    # A countdown is evidence from its second ticking reading (D36).
    assert [d.game_time_s for d in deaths] == [151, 251]
    assert all(d.evidence["portrait_classifier_off"] for d in deaths)


def test_without_countdowns_a_stuck_portrait_counts_nothing():
    engine, _ = run(stuck_stream(countdowns=()))
    assert engine.match.kills["sapphire"] == 0


def test_a_portrait_dead_less_than_half_the_time_keeps_its_classifier():
    # Dead 40 % of its readings, no countdown ever read: the classifier still decides.
    stream = game(1000, 3, 60)
    for k in range(4):
        stream += game(1063 + 100 * k, 63 + 100 * k, 40, dead={("left", 2)})
        stream += game(1103 + 100 * k, 103 + 100 * k, 60)
    assert len(stream) >= STUCK_MIN_READS
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 4
    deaths = [e for e in engine.match.events if e.type == "death"]
    assert not any(d.evidence["portrait_classifier_off"] for d in deaths)


# --- B. long player names in the compact feed ------------------------------------------------


def panel(colour=(200, 90, 60), width=170):
    """A one-line second panel (BGR) in a side colour with an icon-sized dark square."""
    p = np.zeros((kc.LINE_H, width, 3), np.uint8)
    p[:] = colour
    p[4:28, 4:30] = (40, 40, 40)
    return p


def test_a_panel_starting_with_friendly_is_an_objective():
    p = panel()
    word = kc._friendly()
    ys, xs = np.nonzero(word)
    p[8 + ys, 41 + xs] = (255, 255, 255)  # where the word sits on week-52 panels
    assert kc.reads_friendly(p)


def test_a_long_player_name_is_not_friendly():
    p = panel()
    cv2.putText(p, "FEAKY MLC GOOBER", (36, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255,) * 3, 1)
    assert not kc.reads_friendly(p)


def test_a_panel_without_text_is_not_friendly():
    assert not kc.reads_friendly(panel())


# --- C. the kill line's time over a later portrait -------------------------------------------


def witnessed_death(line_at, portrait_kw=None, n_after=20):
    """Left (amber) slot 2 dies at game time 300; a kill line from stream index `line_at`."""
    stream = feed_stream(300) + game(1300, 300, n_after, dead={("left", 2)})
    for o in stream[290:]:
        o.killfeed = []
        if portrait_kw:
            o.portraits = {"left": portraits(**portrait_kw), "right": portraits(rejuv=False)}
    for o in stream[line_at : line_at + 6]:
        o.killfeed = [feed_kill("amber")]
    return stream


def test_a_kill_line_earlier_than_the_portrait_dates_the_death():
    # Week 52, 100512229: API 1310, kill line 1312, portrait 1315 (3 s later).
    engine, _ = run(witnessed_death(line_at=297))
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.game_time_s == 297 and d.evidence["portrait_game_time_s"] == 300


def test_a_kill_line_later_than_the_portrait_keeps_the_portrait_time():
    engine, _ = run(witnessed_death(line_at=302))
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.game_time_s == 300


# --- Revive with a kill line -----------------------------------------------------------------

REVIVE = {"respawn": 2, "rejuv": True}


def test_a_revive_with_its_own_kill_line_is_a_death():
    # Week 52, 100521177 at 947 s: 2 s countdown, credit held, kill line shown.
    engine, _ = run(witnessed_death(line_at=301, portrait_kw=REVIVE))
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.evidence["rejuvenator_revive"] and d.evidence["counted_as_kill"]
    assert engine.match.kills["sapphire"] == 1


def test_a_revive_does_not_take_a_later_deaths_kill_line():
    # Week 40, 85214988 at 1259 s took the line of the death at 1265 s.
    engine, _ = run(witnessed_death(line_at=307, portrait_kw=REVIVE))
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.evidence["rejuvenator_revive"] and not d.evidence["counted_as_kill"]
    assert engine.match.kills["sapphire"] == 0

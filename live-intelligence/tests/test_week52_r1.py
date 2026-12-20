"""Codex week-52 r1 (docs/reviews/live-intelligence-week52-r1.md): each finding's scenario as
a regression. Synthetic streams (label_source = synthetic)."""

import cv2
import numpy as np
from helpers import game
from test_extras import feed_kill, feed_stream, portraits, run

from dlns_live.vision import killfeed_compact as kc


def slot_portraits(left=None, right=None, rejuv_left=None):
    """Portrait readings with per-slot countdowns: `left`/`right` map slot -> value."""
    lp, rp = portraits(rejuv=rejuv_left), portraits(rejuv=False if rejuv_left else None)
    for i, value in (left or {}).items():
        lp[i]["respawn_s"] = value
    for i, value in (right or {}).items():
        rp[i]["respawn_s"] = value
    return {"left": lp, "right": rp}


def compact(line):
    fp = list(line["fingerprint"]) + ["compact"]
    return line | {"fingerprint": fp}


def deaths(engine):
    return [e for e in engine.match.events if e.type == "death"]


def revive_stream(revives, ordinary=(), lines=(), compact_lines=False, n=330):
    """Feed read on every frame; amber (left) holds a Rejuvenator credit from 290.
    `revives`: (slot, game time) dead 3 frames with a 2 s countdown. `ordinary`: (slot,
    game time) dead to the end, no countdown. `lines`: (first game time, frames) of amber
    kill lines."""
    stream = feed_stream(n)
    for o in stream[290:]:
        t = o.clock.value
        countdowns = {}
        for slot, at in revives:
            if at <= t < at + 3:
                o.player_dead_p["left"][slot] = 0.99
                countdowns[slot] = max(1, 2 - (t - at))
        for slot, at in ordinary:
            if t >= at:
                o.player_dead_p["left"][slot] = 0.99
        o.portraits = slot_portraits(left=countdowns, rejuv_left=True)
    for at, frames in lines:
        for o in stream[at : at + frames]:
            line = feed_kill("amber")
            o.killfeed = [compact(line) if compact_lines else line]
    return stream


# --- #1: one compact line cannot confirm two revives -----------------------------------------


def test_r1_one_compact_line_confirms_one_revive_only():
    engine, _ = run(revive_stream([(2, 300), (5, 303)], lines=[(301, 13)], compact_lines=True))
    assert engine.match.kills["sapphire"] == 1
    counted = [d for d in deaths(engine) if d.evidence["counted_as_kill"]]
    assert [d.subject for d in counted] == ["slot:left:2"]


# --- #2: a revive does not take an ordinary death's only line --------------------------------


def test_r2_an_ordinary_death_keeps_its_line_over_a_revive():
    engine, _ = run(revive_stream([(2, 300)], ordinary=[(4, 302)], lines=[(302, 6)]))
    counted = [d for d in deaths(engine) if d.evidence["counted_as_kill"]]
    assert [d.subject for d in counted] == ["slot:left:4"]
    assert engine.match.kills["sapphire"] == 1


# --- #3: no early kill across a gap before the floor -----------------------------------------


def early_gap_stream(dead_after_gap):
    stream = game(1000, 3, 40)
    for o in stream:
        t = o.clock.value
        if t == 9 or t in dead_after_gap:
            o.player_dead_p["left"][2] = 0.99
        elif 10 <= t <= 22:
            o.player_dead_p["left"][2] = None
    return stream


def test_r3_readings_either_side_of_a_gap_do_not_make_an_early_death():
    engine, _ = run(early_gap_stream({23}))
    assert deaths(engine) == [] and engine.match.kills_complete is True


def test_r3_a_death_before_the_floor_is_a_misreading():
    engine, _ = run(early_gap_stream({23, 24, 25}))
    assert deaths(engine) == [] and engine.match.kills == {"amber": 0, "sapphire": 0}
    assert engine.match.kills_complete is True


# --- #4: a pause does not set a healthy classifier aside -------------------------------------


def test_r4_a_paused_death_is_counted_once():
    # Codex's case: dead at 43, then a pause with 70 readings of the same 7 s countdown.
    stream = game(1000, 3, 40)
    paused = game(1040, 43, 70, dead={("left", 2)})
    for o in paused:
        o.clock = type(o.clock)(43, "0:43", 1.0)  # the clock stands still
        o.portraits = slot_portraits(left={2: 7})
    resumed = game(1110, 44, 6, dead={("left", 2)}) + game(1116, 50, 10)
    for o in resumed[:6]:
        o.portraits = slot_portraits(left={2: 7 - (o.clock.value - 43)})
    engine, _ = run(stream + paused + resumed)
    assert engine.match.kills["sapphire"] == 1
    assert not engine._classifier_off["left"][2]


# --- #5: a stuck portrait's countdown read again after a break is the same death -------------


def test_r5_the_same_countdown_after_a_break_is_not_a_second_death():
    stream = game(1000, 3, 160, dead={("left", 2)})  # rated dead from 0:03: stuck
    stream += game(1176, 176, 20, dead={("left", 2)})  # 13 s with no frame: a break
    for o in stream:
        t = o.clock.value
        o.portraits = slot_portraits(
            left={2: 45 - (t - 150)} if 150 <= t <= 155 or t >= 176 else {}
        )
    engine, _ = run(stream)
    assert [d.game_time_s for d in deaths(engine)] == [151]


# --- #6: a counted revive is published as the kill -------------------------------------------


def test_r6_a_counted_revive_is_published_as_a_kill():
    engine, ticks = run(revive_stream([(2, 300)], lines=[(301, 6)]))
    (d,) = deaths(engine)
    assert d.evidence["counted_as_kill"] and d.evidence["rejuvenator_revive"]
    published = [e for e in ticks[-1].state["recent_events"] if e["event_id"] == d.event_id]
    assert [(e["type"], e["side"], e["victim_side"]) for e in published] == [
        ("kill", "sapphire", "amber")
    ]


# --- #7: a dead-at-first-sight misreading leaves the portrait alive --------------------------


def test_r7_a_misread_portrait_is_alive_and_its_countdown_still_counts():
    stream = game(1000, 5, 80, dead={("right", 0)})  # rated dead from its first frame
    for o in stream:
        t = o.clock.value
        o.portraits = slot_portraits(right={0: 15 - (t - 40)} if 40 <= t < 55 else {})
    engine, ticks = run(stream)
    at_15 = next(k for k in ticks if k.clock.game_time_s == 15)
    assert at_15.features["sapphire_alive"] == 6.0  # was 5: the misreading stayed dead
    assert [d.game_time_s for d in deaths(engine)] == [41]  # before 60 readings


# --- #8: revives without a kill line do not make the feed look broken ------------------------


def test_r8_unwitnessed_revives_leave_the_feed_trusted():
    stream = revive_stream([(2, 340), (5, 360)], ordinary=[(3, 300)], lines=[(301, 6)], n=440)
    for o in stream[310:]:
        o.player_dead_p["left"][3] = 0.01  # the first death respawns
    for o in stream[400:]:
        o.player_dead_p["left"][4] = 0.99  # a death no kill line shows
    engine, _ = run(stream)
    last = deaths(engine)[-1]
    assert last.subject == "slot:left:4" and not last.evidence["counted_as_kill"]
    assert engine.match.kills["sapphire"] == 1


# --- #9: wide panels need readable name text -------------------------------------------------


def panel(width, colour=(200, 90, 60)):
    p = np.zeros((kc.LINE_H, width, 3), np.uint8)
    p[:] = colour
    p[4:28, 4:30] = (40, 40, 40)
    return p


def with_name(p):
    cv2.putText(p, "FEAKY MLC GOOBER", (36, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255,) * 3, 1)
    return p


def with_friendly(p):
    ys, xs = np.nonzero(kc._friendly())
    p[8 + ys, 41 + xs] = (255, 255, 255)
    return p


def test_r9_a_long_name_is_a_kill_panel():
    assert kc.is_kill_panel(with_name(panel(170)))  # the old 140 px limit refused it


def test_r9_a_wide_panel_without_text_is_not_a_kill():
    assert kc.panel_text(panel(170)) == "unreadable"
    assert not kc.is_kill_panel(panel(170))


def test_r9_a_wide_friendly_panel_is_not_a_kill():
    assert not kc.is_kill_panel(with_friendly(panel(170)))
    assert not kc.is_kill_panel(with_friendly(panel(130)))  # half hidden: 137 px on week 52


def test_r9_a_short_panel_keeps_the_week40_rule():
    assert kc.is_kill_panel(panel(120))  # short names are kills unless FRIENDLY
    assert not kc.is_kill_panel(with_name(panel(260)))  # merged with scenery


# --- follow-up: a death waits briefly for its own line ---------------------------------------


def test_a_death_takes_its_own_line_over_an_earlier_one_confirmed_first():
    # 100521177 at 958 s took the line of 947 s a second before its own was confirmed.
    stream = feed_stream(330)
    for o in stream[300:]:
        o.player_dead_p["left"][4] = 0.99
    for at in (291, 301):
        for o in stream[at : at + 6]:
            o.killfeed = [feed_kill("amber", y=224 + 40 * (at == 301), width=30 + (at == 301))]
    engine, _ = run(stream)
    (d,) = deaths(engine)
    assert d.evidence["feed_witness_game_time_s"] == 301 and d.game_time_s == 300

"""A feed that skips some seconds of the game (D54): seen in week 55 (`XvxxODx2enQ`, 37:16 to
37:19 between two frames). `label_source = synthetic`."""

import pytest
from helpers import REGISTRY, obs
from test_extras import feed_kill

from dlns_live.engine.engine import Engine


def play(frames):
    e = Engine("test", REGISTRY)
    return e, [e.process(obs(v, c, static=v < 20, **kw)) for v, c, kw in frames]


def skipping(seconds, *, at=100, n=160, frame=lambda v: {}):
    return [(v, v if v < at else v + seconds, frame(v)) for v in range(n)]


def deaths(ticks):
    return [x for t in ticks for x in t.new_events if x.type == "death" and x.status == "confirmed"]


def types(ticks):
    return [x.type for t in ticks for x in t.new_events]


def test_a_short_skip_keeps_the_kill_count():
    e, ticks = play(skipping(3))
    assert e.match.kills_complete
    assert types(ticks).count("clock_discontinuity") == 1  # still on record
    assert ticks[-1].clock.game_time_s == 162


def test_a_clock_read_low_once_keeps_the_kill_count():
    """The OBS-path case (week 57 at 16:18, read as 16:16): the next right reading is ahead."""
    e, ticks = play([(v, 98 if v == 100 else v, {}) for v in range(160)])
    assert "clock_discontinuity" in types(ticks)  # the case is the one meant
    assert e.match.kills_complete and ticks[-1].clock.game_time_s == 159


def test_a_long_skip_still_breaks_it():
    for seconds, complete in ((6, True), (8, False), (60, False)):  # 5 s until it is believed
        e, _ = play(skipping(seconds))
        assert e.match.kills_complete is complete, seconds


def test_a_portrait_unread_before_the_skip_counts_both():
    """8 s unread before, 3 s skipped, 5 s until the jump is believed: 16 s for that player."""

    def run(unread):
        frames = []
        for v, c, kw in skipping(3):
            o = obs(v, c, static=v < 20, **kw)
            if 100 - unread <= v < 100:
                o.player_dead_p["left"][2] = None
            frames.append(o)
        e = Engine("test", REGISTRY)
        for o in frames:
            e.process(o)
        return e.match.kills_complete

    assert run(0) and not run(8)


def test_deaths_around_a_short_skip_are_counted_once():
    dead = {("left", 1)}
    e, ticks = play(skipping(3, frame=lambda v: {"dead": dead} if 95 <= v < 115 else {}))
    assert len(deaths(ticks)) == 1
    e, ticks = play(skipping(3, frame=lambda v: {"dead": dead} if 101 <= v < 120 else {}))
    assert len(deaths(ticks)) == 1 and e.match.kills_complete


def with_feed(skips, death, line_s=7):
    """The feed is read on every frame and has shown a line for two earlier deaths. `skips`:
    {video second: seconds left out}; `death`: (first, last) game second of the third one."""
    dead = [(2, 300, 320), (3, 340, 360), (4, *death)]
    lines = [(301, 307), (341, 347), (death[0], death[0] + line_s)]
    e = Engine("test", REGISTRY)
    for v in range(520):
        g = v + sum(s for at, s in skips.items() if v >= at)
        o = obs(v, g, static=v < 20, dead={("left", s) for s, a, b in dead if a <= g < b})
        o.killfeed = [feed_kill("amber") for a, b in lines if a <= g < b]
        e.process(o)
    return e.match.kills["sapphire"], e.match.kills_complete


@pytest.mark.parametrize("skip", [2, 3, 5, 6])
def test_a_death_whose_line_fell_in_the_skip_is_not_passed_over_in_silence(skip):
    """Claude r4 #1: one kill short with the count still marked complete."""
    assert with_feed({}, (401, 426)) == (3, True)
    seen = {start: with_feed({400: skip}, (start, start + 25)) for start in range(385, 425)}
    assert not {s: r for s, r in seen.items() if r[1] and r[0] != 3}
    assert seen[385] == seen[424] == (3, True)  # away from the skip nothing changes


def test_two_skips_close_together_count_as_one_long_gap():
    assert with_feed({400: 3, 405: 3}, (400, 413))[1] is False
    assert with_feed({400: 3, 440: 3}, (460, 485)) == (3, True)

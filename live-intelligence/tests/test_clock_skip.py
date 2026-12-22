"""A feed that skips some seconds of the game (D54): seen in week 55 (`XvxxODx2enQ`, 37:16 to
37:19 between two frames). `label_source = synthetic`."""

from helpers import REGISTRY, obs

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

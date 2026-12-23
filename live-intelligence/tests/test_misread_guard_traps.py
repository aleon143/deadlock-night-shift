"""Sequences that broke two attempts at guarding the engine against misread digits (D48, D48a;
Codex late rounds 9 and 10). The guards were removed (D48b) and the engine without them passes
all of these: any new guard must too. `label_source = synthetic`."""

from __future__ import annotations

from helpers import REGISTRY, FakeRegistry, obs

from dlns_live.engine.engine import Engine

R = 112691800  # registered
B = 112714806  # registered, another game
U = 112691900  # not registered: R with an 8 read as a 9
V = 112691801  # not registered: R with its last digit wrong
DEAD = {("left", 1)}


def play(frames, registry=REGISTRY):
    """`frames`: (video second, clock, match ID or None when unreadable, more `obs` fields)."""
    e = Engine("test", registry)
    ticks = [e.process(obs(v, c, match_id=m, static=m is not None, **kw)) for v, c, m, kw in frames]
    return e, ticks


def live(ticks):
    return sum(t.clock.game_time_s is not None for t in ticks)


def confirmed_deaths(ticks):
    return [x for t in ticks for x in t.new_events if x.type == "death" and x.status == "confirmed"]


def test_the_next_game_is_its_own_after_a_short_unregistered_one():
    first = [(i, 1000 + i, U, {}) for i in range(8)]
    e, ticks = play(first + [(60 + i, i, B, {}) for i in range(180)])
    assert e.match.match_id == B and e.match.first_video_time_s >= 60
    assert B not in e.finished_ids and live(ticks[8:]) > 170


def test_an_unregistered_next_game_read_only_briefly_is_followed():
    first = [(i, 1500 + i, B, {}) for i in range(20)]
    then = [(60 + i, i, U if i < 8 else None, {}) for i in range(600)]
    e, ticks = play(first + then)
    assert e.match.match_id == U and live(ticks[20:]) > 590


def test_a_highlight_inside_a_broadcast_cut_does_not_end_the_game():
    def clock(v):
        return v if v < 40 else v - 30 if 50 <= v < 56 else v + 60

    e, ticks = play([(v, clock(v), R, {}) for v in range(300)])
    assert not e.finished_ids and ticks[-1].clock.game_time_s == 359


def test_a_highlight_after_a_broadcast_cut_adds_no_death():
    def frame(v):
        shown = v if v < 40 else v - 5 if 47 <= v < 56 else v + 60
        return v, shown, R, {"dead": DEAD} if 48 <= v < 56 else {}

    _, ticks = play([frame(v) for v in range(160)])
    assert not confirmed_deaths(ticks)


def test_a_rerun_after_mixed_misreads_adds_no_death():
    first = [(i, 1000 + i, m, {}) for i, m in enumerate([U] * 5 + [V] * 5 + [R] * 7)]
    rerun = [
        (17 + c, c, U if c < 100 else None, {"dead": DEAD} if c >= 155 else {}) for c in range(175)
    ]
    _, ticks = play(first + rerun)
    assert not confirmed_deaths(ticks)


def test_the_registered_id_read_most_wins_over_its_registered_neighbour():
    a, b, between = 85617616, 85617626, 85617636  # a and b are both real registry rows
    registry = FakeRegistry(games={k: REGISTRY.games[R] for k in (a, b)})
    ids = [a, a, between] + [b] * 60
    e, _ = play([(i, 100 + i, m, {}) for i, m in enumerate(ids)], registry)
    assert e.match.match_id == b


def test_two_registered_reads_do_not_override_an_unregistered_game():
    names = {"names": ("MELEE CREEPS", "NEW LEGACY")}  # the reverse of R's registry row
    e, _ = play([(i, 100 + i, m, names) for i, m in enumerate([U, R, R] + [U] * 60)])
    assert e.match.match_id == U

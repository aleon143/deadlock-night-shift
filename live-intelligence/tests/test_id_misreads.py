"""D39: weak, truncated or ambiguous match-ID reads hold no frames. Synthetic streams built
on the two week-52 reads that froze live updates (label_source = synthetic)."""

from helpers import game, obs

from dlns_live.engine.engine import Engine
from dlns_live.vision.hud import FieldObs

GAME_1, GAME_2 = 100502891, 100512229


def started():
    engine = Engine("t", None, None)
    for o in game(1000, 5, 20, match_id=GAME_2):
        engine.process(o)
    engine.finished_ids.add(GAME_1)
    return engine


def run_after(engine, read: FieldObs, seconds=20):
    first = obs(1020, 25, match_id=GAME_2)
    first.match_id = read
    ticks = [engine.process(first)]
    ticks += [engine.process(o) for o in game(1021, 26, seconds, static=False)]
    return ticks


def test_a_read_that_fits_the_current_and_a_finished_game_holds_nothing():
    engine = started()
    ticks = run_after(engine, FieldObs(10052029, "MATCH: 10052029", 1.0))
    assert all(t.clock.status == "live" for t in ticks)
    assert engine.match.kills_complete is True


def test_a_weak_read_holds_nothing():
    engine = started()
    ticks = run_after(engine, FieldObs(92117, "MATCHL 0092117", 0.5))
    assert all(t.clock.status == "live" for t in ticks)
    assert engine.match.kills_complete is True


def test_a_truncated_read_holds_nothing_even_when_confident():
    engine = started()
    ticks = run_after(engine, FieldObs(92117, "MATCH: 92117", 1.0))
    assert all(t.clock.status == "live" for t in ticks)


def test_the_exact_id_of_a_finished_game_still_means_a_rerun():
    engine = started()
    ticks = run_after(engine, FieldObs(GAME_1, f"MATCH: {GAME_1}", 1.0))
    assert ticks[0].clock.status == "replay"


def test_a_confident_full_read_of_another_game_still_holds():
    engine = started()
    ticks = run_after(engine, FieldObs(87654321, "MATCH: 87654321", 1.0), seconds=3)
    assert ticks[0].clock.status == "pending"


def test_a_weak_full_length_read_of_another_game_holds_nothing():
    # Isolates the confidence rule (Codex week-52 r1 #12): long enough, fits nothing.
    engine = started()
    ticks = run_after(engine, FieldObs(87654321, "MATCH: 87654321", 0.5))
    assert all(t.clock.status == "live" for t in ticks)

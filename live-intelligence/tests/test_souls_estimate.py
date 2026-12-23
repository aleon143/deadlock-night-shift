"""Team souls from the rounded total and the player boxes, and the souls gain over the span the
training snapshots use (docs/reports/souls.md, D44). Synthetic streams (label_source =
synthetic)."""

import importlib.util
from pathlib import Path

from helpers import game
from test_extras import run

from dlns_live.engine.engine import SOULS_RATE_LONG_AFTER_S, SOULS_RATE_SPANS

_spec = importlib.util.spec_from_file_location(
    "souls_accuracy", Path(__file__).parents[1] / "scripts" / "souls_accuracy.py"
)
sa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sa)


def amber_souls(souls: int, seconds: int = 12) -> float | None:
    _, ticks = run(game(1000, 100, seconds, souls=(souls, souls)))
    return ticks[-1].features["amber_souls"]


def test_boxes_under_10k_narrow_the_rounded_total():
    # 50k shown; boxes of 8333 ("8.3k") sum to 49998-50598: overlap 50000-50598
    assert amber_souls(50000) == 50299.0


def test_boxes_over_10k_add_nothing():
    # boxes of 11666 are shown as "11k": six of them span 6000, wider than the total's 1000
    assert amber_souls(70000) == 70500.0


def test_boxes_that_miss_the_total_are_not_used():
    stream = game(1000, 100, 12, souls=(10000, 10000))
    for o in stream:
        for box in o.player_souls["left"]:
            box.value = 1900  # sum 11400-12000, above the "10k" total's range
    _, ticks = run(stream)
    assert ticks[-1].features["amber_souls"] == 10500.0


def gain_at(t_end: int, jump_at: int) -> float | None:
    """Souls 50k, then 59k from `jump_at` on, read up to game time `t_end`."""
    start = t_end - 330
    stream = game(1000, start, jump_at - start, souls=(50000, 50000))
    stream += game(1000 + jump_at - start, jump_at, t_end - jump_at + 1, souls=(59000, 50000))
    _, ticks = run(stream)
    assert ticks[-1].clock.game_time_s == t_end
    return ticks[-1].features["amber_souls_180s"]


def test_souls_gain_spans_300_s_after_15_min_like_the_training_snapshots():
    assert SOULS_RATE_SPANS == (180, 300) and SOULS_RATE_LONG_AFTER_S == 900
    # At 1200 s the training feature is the gain since the 900 s snapshot, scaled to 180 s:
    # estimates 50299 -> 59299, so 9000 * 180 / 300.
    assert gain_at(1200, 1000) == 5400.0


def test_souls_gain_spans_180_s_up_to_15_min():
    # At 900 s the window is 720-900: a jump at 700 is outside it.
    assert gain_at(900, 700) == 0.0
    assert gain_at(900, 800) == 9000.0


def test_souls_accuracy_errors_and_frames():
    rows = [
        {
            "engine": {"amber_souls": 10500.0, "sapphire_souls": None},
            "api": {"amber_souls": 10200.0, "sapphire_souls": 9000.0},
        },
        {
            "engine": {"amber_souls": 20000.0, "sapphire_souls": 19000.0},
            "api": {"amber_souls": 20400.0, "sapphire_souls": 18800.0},
        },
    ]
    e = sa.errors(rows, "engine", "souls")
    assert e["team"] == [300.0, -400.0, 200.0]
    assert e["diff"] == [-600.0]
    assert sa.frame_at({10: "a", 12: "b"}, 13) == "b" and sa.frame_at({10: "a"}, 13) is None
    s = sa.summarize([100, -300, 200])
    assert s["median_abs"] == 200.0 and s["max_abs"] == 300.0 and s["bias"] == 0.0
    assert sa.summarize([]) == {
        "n": 0,
        "median_abs": None,
        "p90_abs": None,
        "max_abs": None,
        "bias": None,
    }


# --- Codex late r1 #4-#6 ---------------------------------------------------------------------


def test_a_box_accepted_on_an_earlier_frame_of_the_same_second_is_not_used():
    # #4: two frames read game second 112; the second loses a box. Its estimate must fall back
    # to shown + 500, not reuse the box from the first frame.
    stream = game(1000, 100, 12, souls=(50000, 50000))
    stream += game(1012, 111, 1, souls=(50000, 50000))
    stream[-1].player_souls["left"][3].value = None
    engine, ticks = run(stream)
    assert ticks[-2].features["amber_souls"] == 50299.0
    assert ticks[-1].clock.game_time_s == 111
    assert engine._souls_est["amber"] == 50500.0


def test_first_span_gain_counts_from_zero_like_the_first_training_snapshot():
    # #5: state_at gives souls_180s == souls at the 180 s snapshot (baseline 0 at 0:00).
    _, ticks = run(game(1000, 170, 11, souls=(10000, 10000)))
    assert ticks[-1].clock.game_time_s == 180
    f = ticks[-1].features
    assert f["amber_souls_180s"] == f["amber_souls"]


def test_gain_ignores_values_dated_after_a_clock_step_back():
    # #6: steady 50k to 900, 53k at 901, then the clock steps back to 900 with 51k.
    stream = game(1000, 560, 341, souls=(50000, 50000))
    stream += game(1341, 901, 1, souls=(53000, 50000))
    stream += game(1342, 900, 1, souls=(51000, 50000))
    _, ticks = run(stream)
    last = ticks[-1]
    assert last.clock.game_time_s == 900
    # 180 s span (not the 300 s span from 901, which gave 1,800) ending at the corrected 900
    # value: estimates 51300 (boxes of 8500) - 50299.
    assert last.features["amber_souls_180s"] == 1001.0

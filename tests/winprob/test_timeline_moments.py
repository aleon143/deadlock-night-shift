"""Timeline rules (what the model may see at a snapshot) and key moments, on hand-built games."""

from __future__ import annotations

import pytest
from db.conftest import M1, M2, M3, populate_toy

from dlns.db import create_database
from dlns.export.winprob import percentage_points
from dlns.winprob.model import FrozenModel
from dlns.winprob.moments import (
    MAX_MOMENTS,
    MIN_SWING,
    Point,
    key_moments,
    largest_swing,
    series,
)
from dlns.winprob.timeline import (
    Death,
    MidBossClaim,
    Structure,
    Timeline,
    Unavailable,
    load_timelines,
)


def _timeline(**changes: object) -> Timeline:
    """Samples at 180, 360 and the end (600 s); amber 1,000 souls ahead at 360 s."""
    values: dict[str, object] = {
        "match_id": 1,
        "duration_s": 600,
        "sample_times": (180, 360, 600),
        "souls": {"amber": (9_000, 19_000, 40_000), "sapphire": (9_000, 18_000, 30_000)},
    }
    values.update(changes)
    return Timeline(**values)  # type: ignore[arg-type]


def test_the_last_sample_and_samples_at_the_end_are_never_seen() -> None:
    assert _timeline().snapshot_indices() == [0, 1]
    late = _timeline(sample_times=(180, 600, 640), duration_s=600)
    assert late.snapshot_indices() == [0]  # 600 is not before the end


def test_souls_in_the_last_180_s_scale_the_gain_since_the_previous_sample() -> None:
    timeline = _timeline(sample_times=(180, 300, 600))
    first, second = timeline.state_at(0), timeline.state_at(1)
    assert first["amber_souls_180s"] == 9_000  # from 0 at 0:00 over 180 s
    assert second["amber_souls_180s"] == pytest.approx((19_000 - 9_000) * 180 / 120)
    assert second["sapphire_souls_180s"] == pytest.approx(9_000 * 180 / 120)


def test_kills_alive_and_the_180_s_window() -> None:
    deaths = (
        Death("sapphire", 7, 100, 20),  # an amber kill, outside 360's window
        Death("sapphire", 8, 181, 15),  # inside (180, 360]
        Death("sapphire", 8, 350, 30),  # same player again, dead at 360
        Death("sapphire", 9, 355, 5),  # dead until 360 exactly: alive at 360
        Death("amber", 1, 360, 10),  # a sapphire kill at 360 itself: counted, dead
        Death("amber", 2, 361, 10),  # after 360: not seen
    )
    state = _timeline(deaths=deaths).state_at(1)
    assert (state["amber_kills"], state["amber_kills_180s"]) == (4, 3)
    assert (state["sapphire_kills"], state["sapphire_kills_180s"]) == (1, 1)
    assert (state["sapphire_alive"], state["amber_alive"]) == (5, 5)


def test_structures_are_grouped_and_patron_phases_are_not_counted() -> None:
    structures = (
        Structure("sapphire", "amber", "guardian", "left", 200),
        Structure("sapphire", "amber", "shrine", None, 300),
        Structure("sapphire", "amber", "base_guardian", "center", 310),
        Structure("sapphire", "amber", "patron_phase", None, 320),
        Structure("amber", "sapphire", "walker", "right", 340),
        Structure("amber", "sapphire", "walker", "left", 361),  # after 360: not seen
    )
    state = _timeline(structures=structures).state_at(1)
    assert state["sapphire_guardians_lost"] == 1
    assert state["sapphire_base_lost"] == 2  # shrine + base guardian
    assert state["amber_walkers_lost"] == 1
    assert state["amber_base_lost"] == state["sapphire_walkers_lost"] == 0


def test_a_mid_boss_claim_counts_10_s_after_the_kill() -> None:
    timeline = _timeline(mid_boss=(MidBossClaim("amber", 350), MidBossClaim("sapphire", 351)))
    state = timeline.state_at(1)
    assert (state["amber_mid_boss"], state["sapphire_mid_boss"]) == (1, 0)


def _points(*values: tuple[int, float]) -> tuple[Point, ...]:
    return tuple(Point(t, p, 0) for t, p in values)


def test_key_moments_are_the_largest_swings_of_at_least_10_points() -> None:
    points = _points((0, 0.5), (180, 0.55), (360, 0.30), (540, 0.40), (720, 0.85), (900, 0.70))
    moments = key_moments(points, _timeline())
    assert [(m.rank, m.start.t_s, m.side) for m in moments] == [
        (1, 540, "amber"),  # +45
        (2, 180, "sapphire"),  # -25
        (3, 720, "sapphire"),  # -15
    ]
    assert len(moments) == MAX_MOMENTS  # the +10 at 360 -> 540 is a fourth, left out
    assert moments[0].swing == pytest.approx(0.45)


def test_smaller_swings_are_not_moments_and_ties_keep_the_earlier() -> None:
    small = _points((0, 0.5), (180, 0.5 + MIN_SWING - 1e-9))
    assert key_moments(small, _timeline()) == []
    tied = _points((0, 0.5), (180, 0.7), (360, 0.5))
    assert [m.start.t_s for m in key_moments(tied, _timeline())] == [0, 180]
    assert largest_swing(tied) == pytest.approx(0.2)
    assert largest_swing(_points((0, 0.5))) is None


def test_swings_are_compared_without_float_noise() -> None:
    # Codex F4: 0.6 - 0.5 is 0.09999999999999998, still an exact 10-point swing;
    # equal swings keep the earlier first.
    assert [m.start.t_s for m in key_moments(_points((0, 0.5), (180, 0.6)), _timeline())] == [0]
    rising = _points((0, 0.5), (180, 0.7), (360, 0.9))
    assert [m.start.t_s for m in key_moments(rising, _timeline())] == [0, 180]


def test_the_record_and_the_top_moment_round_the_same_swing() -> None:
    # Codex F18 r2: a raw swing of 16.4999999958 points is 16 in both exports, never 16 and 17.
    points = _points((0, 0.5), (180, 0.6649999995773461))
    (top,) = key_moments(points, _timeline())
    swing = largest_swing(points)
    assert swing is not None
    assert percentage_points(swing) == percentage_points(abs(top.swing)) == 16


def test_a_moment_lists_what_happened_in_its_stretch_only() -> None:
    timeline = _timeline(
        deaths=(
            Death("sapphire", 7, 180, 10, "amber"),  # at the start: the stretch before
            Death("sapphire", 8, 200, 10, "amber"),
            Death("sapphire", 9, 210, 10, None),  # a non-hero unit's kill: no one's (Codex F2)
            Death("amber", 1, 360, 10, "sapphire"),  # at the end: inside
        ),
        structures=(Structure("sapphire", "amber", "guardian", "left", 250),),
        mid_boss=(MidBossClaim("amber", 345), MidBossClaim("sapphire", 355)),  # 355 counts at 365
    )
    (moment,) = key_moments(_points((0, 0.5), (180, 0.52), (360, 0.80)), timeline)
    assert moment.kills == {"amber": 1, "sapphire": 1}
    assert [s.t_s for s in moment.structures] == [250]
    assert [c.t_s for c in moment.mid_boss] == [345]


def test_toy_database_timelines() -> None:
    con = create_database()
    populate_toy(con)
    timelines = load_timelines(con)
    con.close()
    m1 = timelines[M1]
    assert isinstance(m1, Timeline)
    assert m1.snapshot_indices() == [0, 1]  # 720 and 1800; 2591 is the end
    assert m1.lead_at(0) == sum([8919, 9599, 12437, 8870, 8886, 9171]) - sum(
        [8932, 8426, 8659, 9216, 12559, 8340]
    )
    # M2 has one sample, which is the last; M3 has none.
    assert isinstance(timelines[M2], Unavailable)
    assert isinstance(timelines[M3], Unavailable)
    points = series(FrozenModel.load(), m1)
    assert [p.t_s for p in points] == [0, 720, 1800]


def test_a_match_without_objective_rows_is_unavailable() -> None:
    # Codex F3: no objective data means structure losses are unknown, not zero.
    con = create_database()
    populate_toy(con)
    con.execute("DELETE FROM objective WHERE match_id = ?", [M1])
    timelines = load_timelines(con)
    con.close()
    assert timelines[M1] == Unavailable("no objective data")


def test_a_snapshot_missing_a_player_makes_the_match_unavailable() -> None:
    con = create_database()
    populate_toy(con)
    con.execute(
        "DELETE FROM snapshot WHERE match_id = ? AND t_s = 720 AND account_id = ?",
        [M1, 907919993],
    )
    timeline = load_timelines(con)[M1]
    con.close()
    assert timeline == Unavailable("a stats sample is missing players")

"""The status badge over a portrait (docs/reports/alive-accuracy.md): the reader flags it, and
the engine keeps a portrait it holds dead from flipping to alive under it. Synthetic streams
and images (label_source = synthetic)."""

import numpy as np
from helpers import game
from test_extras import portraits, run

from dlns_live.engine.engine import BADGE_HOLD_MAX_S
from dlns_live.vision.portrait_state import BADGE_MIN_SHARE, badge_share, has_badge

SLOT = ("left", 2)  # amber, left screen


def badge_stream(badge_from: int, badge_to: int, dead_to: int = 710, end: int = 760):
    """Amber slot 2 read dead from 700 to `dead_to` (exclusive), alive after; the badge
    covers it from `badge_from` to `badge_to` (exclusive)."""
    stream = game(1000, 600, 100) + game(1100, 700, dead_to - 700, dead={SLOT})
    stream += game(1100 + dead_to - 700, dead_to, end - dead_to)
    for o in stream:
        o.portraits = {"left": portraits(), "right": portraits()}
        if badge_from <= o.clock.value < badge_to:
            o.portraits["left"][SLOT[1]]["badge"] = True
    return stream


def amber_alive(ticks):
    return {t.clock.game_time_s: t.state["sides"]["amber"]["alive"] for t in ticks}


def test_badge_share_counts_the_yellow_bar_not_the_red_countdown():
    crop = np.zeros((86, 80, 3), np.uint8)
    crop[36:56, 8:72] = (0, 230, 250)  # BGR badge yellow
    crop[60:80, 30:50] = (30, 60, 240)  # red countdown digit
    assert abs(badge_share(crop) - 20 * 64 / (86 * 80)) < 1e-9
    assert has_badge(crop) and badge_share(crop) >= BADGE_MIN_SHARE
    crop[36:56, 8:72] = 0
    assert not has_badge(crop)


def test_without_a_badge_the_portrait_turns_alive_when_read_alive():
    _, ticks = run(badge_stream(0, 0))
    alive = amber_alive(ticks)
    assert alive[705] == 5 and alive[720] == 6


def test_a_badge_keeps_a_dead_portrait_dead_until_it_clears():
    _, ticks = run(badge_stream(705, 725))
    alive = amber_alive(ticks)
    assert all(alive[t] == 5 for t in range(705, 725))
    assert alive[735] == 6  # read alive once the badge is gone


def test_the_badge_hold_ends_after_its_limit():
    _, ticks = run(badge_stream(705, 760))
    alive = amber_alive(ticks)
    assert alive[710 + BADGE_HOLD_MAX_S - 2] == 5
    assert alive[710 + BADGE_HOLD_MAX_S + 5] == 6


def test_a_badge_on_a_living_portrait_changes_nothing():
    _, ticks = run(badge_stream(650, 700, dead_to=700))
    alive = amber_alive(ticks)
    assert all(alive[t] == 6 for t in range(650, 760))


def test_a_countdown_run_out_ends_the_badge_hold():
    stream = badge_stream(705, 760)
    for o in stream:
        if 700 <= o.clock.value < 703:  # countdown 12 read at 700-702: respawn at 712
            o.portraits["left"][SLOT[1]]["respawn_s"] = 12 - (o.clock.value - 700)
    _, ticks = run(stream)
    alive = amber_alive(ticks)
    assert alive[711] == 5 and alive[720] == 6


def test_badges_only_enrichment_sets_the_flag_and_keeps_the_rest(tmp_path):
    import cv2

    from dlns_live.tools import scanio
    from dlns_live.tools.enrich import add_badges
    from dlns_live.tools.labels import STRIP_ORIGIN
    from dlns_live.vision.layout import DLNS_2026

    scan = tmp_path / "scan"
    (scan / "top").mkdir(parents=True)
    row = {"video_time_s": 12.0, "in_game": True, "player_dead_p": {"left": [0.5] * 6}}
    scanio.write_rows(scan / scanio.OBS, [row])
    enriched = {**row, "portraits": {"left": portraits(), "right": portraits()}}
    scanio.write_rows(scan / scanio.ENRICHED, [enriched, {"video_time_s": 13.0}])
    scanio.mark_enriched(scan, scanio.stamp(scan))
    strip = np.zeros((160, 1280, 3), np.uint8)
    x0, y0, x1, _ = DLNS_2026.portrait_box("right", 4)
    ox, oy = STRIP_ORIGIN
    strip[y0 - oy + 30 : y0 - oy + 50, x0 - ox + 8 : x1 - ox - 8] = (0, 230, 250)
    cv2.imwrite(str(scan / "top" / "000012.00.jpg"), strip)

    assert add_badges(scan) == 1
    first, second = scanio.read_rows(scan / scanio.ENRICHED)
    flags = {s: [p["badge"] for p in v] for s, v in first["portraits"].items()}
    assert flags == {"left": [False] * 6, "right": [False] * 4 + [True, False]}
    assert first["player_dead_p"] == row["player_dead_p"] and "portraits" not in second
    assert scanio.enrichment_is_current(scan)


def test_the_badge_limit_survives_a_dead_reading_or_unbadged_frames():
    # Codex late r1 #7: a single dead reading at 738, or two unbadged frames at 738-739, must
    # not restart the 30 s limit of the same death episode.
    for variant in ("dead_reading", "unbadged"):
        stream = badge_stream(705, 760)
        for o in stream:
            if variant == "dead_reading" and o.clock.value == 738:
                o.player_dead_p["left"][SLOT[1]] = 0.99
            if variant == "unbadged" and o.clock.value in (738, 739):
                o.portraits["left"][SLOT[1]]["badge"] = False
        _, ticks = run(stream)
        alive = amber_alive(ticks)
        assert alive[710 + BADGE_HOLD_MAX_S + 5] == 6, variant
        assert alive[759] == 6, variant

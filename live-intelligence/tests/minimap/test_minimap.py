"""Minimap structure reader and tracker. Fixtures are real 400x430 crops (JPEG as scanned)
of VOD kSoLtekXbKk; the expected states come from the API payloads of matches 112691800
(game 1) and 112714806 (game 2), see docs/readers/minimap.md."""

import json
from pathlib import Path

import cv2
import pytest

from dlns_live.vision.minimap import MinimapReader, StructureObs, StructureTracker

FIXTURES = Path(__file__).parent / "fixtures"
TIERS = {"guardian": 3, "walker": 3, "base_guardian": 3, "shrine": 2, "patron": 1}


@pytest.fixture(scope="module")
def reader():
    return MinimapReader.load_default()


def read(reader, name):
    image = cv2.imread(str(FIXTURES / name))
    assert image is not None, name
    return {o.key: o for o in reader.read(image)}, image


def test_keys_cover_every_structure_once(reader):
    keys = reader.keys
    assert len(keys) == len(set(keys)) == 24
    for side in ("amber", "sapphire"):
        for tier, n in TIERS.items():
            assert sum(k.startswith(f"{side}:{tier}") for k in keys) == n
    assert "amber:guardian:left" in keys
    assert "sapphire:walker:center" in keys
    assert "amber:shrine:0" in keys
    assert "sapphire:patron" in keys


def test_all_standing_early_game(reader):
    # Game 1 at clock 0:22: nothing has been damaged yet.
    obs, image = read(reader, "g1_all_standing.jpg")
    assert reader.is_minimap_visible(image)
    assert all(o.present is True for o in obs.values())
    assert min(o.score for o in obs.values()) > 0.85


def test_destroyed_guardians(reader):
    # Game 1 at clock 17:52. API: all six guardians fell between 351 s and 768 s; every
    # walker, base guardian, shrine and patron still stands (first walker falls at 1167 s).
    obs, _ = read(reader, "g1_guardians_destroyed.jpg")
    guardians = [o for k, o in obs.items() if ":guardian:" in k]
    assert all(o.present is not True for o in guardians)
    assert sum(o.present is False for o in guardians) >= 5
    # The sixth spot is under a hero portrait: no claim either way.
    assert obs["sapphire:guardian:left"].present is None
    others = [o for k, o in obs.items() if ":guardian:" not in k]
    assert all(o.present is not False for o in others)
    assert sum(o.present is True for o in others) >= 17


def test_occluded_structure_is_unknown(reader):
    # Game 1 at clock 6:15: an enemy portrait covers amber's left guardian, which stands
    # until 388 s (API). Score is 0 but the spot is busy, so the reader must abstain.
    obs, _ = read(reader, "g1_guardian_occluded.jpg")
    o = obs["amber:guardian:left"]
    assert o.score < 0.1
    assert o.busy > 0.5
    assert o.present is None


def test_low_health_icon_is_not_absent(reader):
    # Three seconds later the same guardian is visible again, drained to about a third.
    obs, _ = read(reader, "g1_guardian_low_health.jpg")
    assert obs["amber:guardian:left"].present is not False


def test_lane_line_does_not_keep_a_destroyed_structure_alive(reader):
    # Game 2 at clock 23:59. The thick blue lane line runs through the spot of sapphire's
    # centre base guardian (destroyed at 1343 s, API).
    obs, _ = read(reader, "g2_lane_line_over_destroyed.jpg")
    assert obs["sapphire:base_guardian:center"].present is False
    assert obs["sapphire:walker:center"].present is False  # 1218 s
    assert obs["sapphire:walker:right"].present is False  # 772 s
    assert obs["amber:walker:right"].present is True  # never destroyed
    assert obs["sapphire:base_guardian:left"].present is True  # never destroyed


def test_minimap_not_visible_gives_no_claims(reader):
    # HUD is up just before the game starts, but the minimap has not been drawn yet.
    obs, image = read(reader, "g1_pregame_no_minimap.jpg")
    assert not reader.is_minimap_visible(image)
    assert all(o.present is None for o in obs.values())


def test_other_input_sizes_are_rescaled(reader):
    obs, image = read(reader, "g1_guardians_destroyed.jpg")
    big = cv2.resize(image, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    again = {o.key: o for o in reader.read(big)}
    decided = [k for k, o in obs.items() if o.present is not None]
    agree = sum(again[k].present == obs[k].present for k in decided)
    assert agree >= len(decided) - 1
    assert not any(again[k].present is (not obs[k].present) for k in decided)


def test_reader_is_deterministic(reader):
    a, _ = read(reader, "g1_guardian_occluded.jpg")
    b, _ = read(reader, "g1_guardian_occluded.jpg")
    assert a == b


# ---------------------------------------------------------------------------- tracker

KEY = "amber:walker:left"


def feed(tracker, states, start=0.0):
    events = []
    for i, present in enumerate(states):
        events += tracker.update(start + i, [StructureObs(KEY, present, 0.0)])
    return events


def test_tracker_declares_after_sustained_absence():
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    events = feed(t, [True] * 5 + [False] * 10)
    assert len(events) == 1
    assert events[0].key == KEY
    assert events[0].time_s == 5.0  # first frame of the absence
    assert events[0].declared_s == 14.0
    assert t.is_standing(KEY) is False


def test_tracker_ignores_unknown_frames():
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    states = [True] * 5 + [False] * 4 + [None] * 30 + [False] * 6
    events = feed(t, states)
    assert len(events) == 1
    assert events[0].time_s == 5.0
    assert events[0].declared_s == float(len(states) - 1)


def test_tracker_short_absence_is_not_a_destruction():
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    assert feed(t, [True] * 5 + [False] * 9 + [True] * 12 + [False] * 9 + [True] * 5) == []
    assert t.is_standing(KEY) is True


def test_tracker_never_brings_a_structure_back():
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    events = feed(t, [True] * 5 + [False] * 10 + [True] * 50 + [False] * 20)
    assert len(events) == 1
    assert t.is_standing(KEY) is False


def test_tracker_needs_to_see_the_structure_first():
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    assert feed(t, [False] * 20) == []
    assert t.is_standing(KEY) is None
    # Absences seen before arming do not count afterwards either.
    assert feed(t, [True] * 3 + [False] * 9, start=20.0) == []
    assert len(feed(t, [False], start=32.0)) == 1


def test_tracker_on_fixture_sequence(reader):
    # A destroyed structure seen on repeated real frames is declared; standing ones are not.
    image = cv2.imread(str(FIXTURES / "g1_all_standing.jpg"))
    late = cv2.imread(str(FIXTURES / "g1_guardians_destroyed.jpg"))
    t = StructureTracker()
    events = []
    for i in range(10):
        events += t.update(float(i), reader.read(image))
    assert t.counts_known()
    for i in range(10, 22):
        events += t.update(float(i), reader.read(late))
    keys = {e.key for e in events}
    assert len(keys) == 5
    assert all(":guardian:" in k for k in keys)
    assert all(e.time_s == 10.0 for e in events)
    counts = t.lost_counts()
    assert counts["amber_guardians_lost"] == 3
    assert counts["sapphire_guardians_lost"] == 2  # the third is under a portrait
    assert counts["amber_walkers_lost"] == counts["sapphire_base_lost"] == 0


# ------------------------------------------------- sampling rate (review r1 finding 3)


def occlusion_sequence(step):
    data = json.loads((FIXTURES / "qp0_guardian_occlusion_6fps.json").read_text())
    key, fps, start = data["key"], data["fps"], data["start_s"]
    frames = [(start + i / fps, p) for i, p in enumerate(data["present"])][::step]
    return key, frames


@pytest.mark.parametrize("step", [6, 3, 1])  # 1, 2 and 6 fps
def test_short_absence_is_not_a_destruction_at_any_rate(step):
    # Real readings: an effect makes a standing guardian read absent for 1.7 s. With frame
    # counts tuned at 1 fps, ten such frames at 6 fps were a false, irreversible destruction.
    key, frames = occlusion_sequence(step)
    assert sum(p is False for _, p in frames) >= 10 // step
    t = StructureTracker(keys=[key])
    dt = frames[1][0] - frames[0][0]
    for i in range(int(10 / dt)):  # ten seconds of standing before the sequence
        t.update(frames[0][0] - 10 + i * dt, [StructureObs(key, True, 1.0)])
    events = []
    for time_s, present in frames:
        events += t.update(time_s, [StructureObs(key, present, 0.0)])
    assert events == []
    assert t.is_standing(key) is True


@pytest.mark.parametrize("fps", [1, 2, 6, 30])
def test_declaration_time_does_not_depend_on_fps(fps):
    t = StructureTracker()
    events = []
    for i in range(40 * fps):
        time_s = i / fps
        events += t.update(time_s, [StructureObs(KEY, time_s < 10.0, 0.0)])
    assert len(events) == 1
    assert events[0].time_s == 10.0
    assert 19.0 <= events[0].declared_s <= 20.0


def test_dropped_frames_do_not_count_as_evidence():
    t = StructureTracker()
    feed(t, [True] * 10)
    # Two absent frames a minute apart are worth 1.5 s each, not 60 s.
    assert t.update(100.0, [StructureObs(KEY, False, 0.0)]) == []
    assert t.update(160.0, [StructureObs(KEY, False, 0.0)]) == []
    assert t.is_standing(KEY) is True


def test_fps_hint_does_not_change_the_thresholds():
    one, six = StructureTracker(fps=1.0), StructureTracker(fps=6.0)
    assert one.params() == six.params()


# ------------------------------------------------------- late join (review r1 finding 8)


def test_counts_are_unknown_until_states_are_known(reader):
    late = cv2.imread(str(FIXTURES / "g1_guardians_destroyed.jpg"))
    t = StructureTracker()
    assert not t.counts_known()
    assert set(t.lost_counts().values()) == {None}
    for i in range(10):
        assert t.update(float(i), reader.read(late)) == []
    counts = t.lost_counts()
    # Structures seen standing are armed; guardians are not yet explained, and neither is
    # amber's centre walker, which is partly covered on this frame.
    assert counts["sapphire_walkers_lost"] == 0
    assert counts["amber_walkers_lost"] is None
    assert counts["amber_base_lost"] == counts["sapphire_base_lost"] == 0
    assert counts["amber_guardians_lost"] is None
    assert counts["sapphire_guardians_lost"] is None
    assert not t.counts_known()


def test_late_join_marks_structures_lost_before_joining(reader):
    # Game 1 at 17:52: all six guardians fell between 351 s and 768 s (API).
    late = cv2.imread(str(FIXTURES / "g1_guardians_destroyed.jpg"))
    t = StructureTracker()
    events = []
    for i in range(35):
        events += t.update(float(i), reader.read(late))
    assert events == []  # nothing is emitted: the times are not known
    assert len(t.lost_before_join) == 5
    assert all(e.before_join and ":guardian:" in e.key for e in t.lost_before_join.values())
    counts = t.lost_counts()
    assert counts["amber_guardians_lost"] == 3
    assert counts["sapphire_guardians_lost"] is None  # one spot is under a portrait: unknown
    assert t.is_standing("sapphire:guardian:left") is None
    assert not t.counts_known()


def test_late_join_can_emit_and_is_withdrawn_if_the_icon_appears():
    t = StructureTracker(emit_late_join=True, keys=[KEY])
    events = feed(t, [False] * 31)
    assert [(e.key, e.before_join) for e in events] == [(KEY, True)]
    assert t.lost_counts()["amber_walkers_lost"] == 1
    feed(t, [True] * 9, start=31.0)
    assert t.lost_before_join == {}
    assert t.is_standing(KEY) is True
    assert t.lost_counts()["amber_walkers_lost"] == 0


def test_one_present_reading_resets_the_late_join_clock():
    t = StructureTracker(keys=[KEY])
    feed(t, [False] * 25 + [True] + [False] * 25)
    assert t.lost_before_join == {}
    assert t.is_standing(KEY) is None


def test_tracker_accepts_the_pipeline_call_form():
    # update(structures_as_dicts, video_time_s) -> events that unpack as (key, time_s)
    t = StructureTracker(arm_frames=3, window=12, absent_needed=10)
    out = []
    for i, present in enumerate([True] * 4 + [False] * 10):
        out += t.update([{"key": KEY, "present": present, "score": 0.0}], float(i))
    assert [(key, time_s) for key, time_s in out] == [(KEY, 4.0)]


# ------------------------------------------------ output paths (cv-engine r3 finding 5)


def test_eval_tool_refuses_output_outside_the_project(tmp_path):
    from dlns_live import config
    from dlns_live.tools import eval_minimap

    outside = config.PROJECT_ROOT.parent / "data" / "x.json"
    existed = outside.parent.exists()
    with pytest.raises(ValueError, match="refusing to write"):
        eval_minimap.main(
            ["eval", "--crops", str(tmp_path), "--clock", str(tmp_path / "none.jsonl")]
            + ["--match", "1", "--json", str(outside)]
        )
    assert not outside.exists()
    assert outside.parent.exists() == existed

    outside_dir = config.PROJECT_ROOT.parent / "data" / "minimap-extract-x"
    with pytest.raises(ValueError, match="refusing to write"):
        eval_minimap.main(["extract", str(tmp_path / "none.mp4"), "--out", str(outside_dir)])
    assert not outside_dir.exists()

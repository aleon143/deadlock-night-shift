"""The round minimap of the regular-season broadcasts (D45). Fixtures are real 400x430 crops
(JPEG as scanned) of VOD N1SiFHm7XiA, game 1 = match 100502891; expected states come from
that match's API destruction times (label_source = api, not hand-verified)."""

import json
from pathlib import Path

import cv2
import pytest

from dlns_live.vision.minimap import (
    MODEL_PATH,
    ROUND_MODEL_PATH,
    MinimapReader,
    MultiMinimapReader,
)

FIXTURES = Path(__file__).parent / "fixtures"

# API destruction times (game seconds) of match 100502891 for the structures lost by 1300 s.
LOST_BY_1300 = {
    "amber:guardian:left": 483,
    "amber:guardian:center": 664,
    "amber:guardian:right": 962,
    "amber:walker:right": 1046,
    "amber:walker:center": 1064,
    "sapphire:guardian:right": 606,
    "sapphire:guardian:center": 776,
    "sapphire:guardian:left": 922,
    "sapphire:walker:left": 970,
    "sapphire:walker:right": 1160,
    "sapphire:walker:center": 1202,
}


def image(name):
    img = cv2.imread(str(FIXTURES / name))
    assert img is not None, name
    return img


def layout(reader: MinimapReader) -> str:
    return reader.model["layout"]


def test_both_geometries_name_the_same_structures():
    finals = MinimapReader(json.loads(MODEL_PATH.read_text()))
    round_ = MinimapReader(json.loads(ROUND_MODEL_PATH.read_text()))
    assert sorted(finals.keys) == sorted(round_.keys)
    assert layout(finals) != layout(round_)


def test_geometries_with_different_keys_are_refused():
    finals = json.loads(MODEL_PATH.read_text())
    other = json.loads(ROUND_MODEL_PATH.read_text())
    other["structures"] = other["structures"][1:]
    with pytest.raises(ValueError, match="same structures"):
        MultiMinimapReader([MinimapReader(finals), MinimapReader(other)])


@pytest.mark.parametrize("name", ["round_all_standing.jpg", "round_clock1300.jpg"])
def test_round_frame_is_read_with_the_round_geometry(name):
    assert layout(MinimapReader.load_default().pick(image(name))) == "dlns_2026_round"


def test_finals_frame_is_read_with_the_finals_geometry():
    assert layout(MinimapReader.load_default().pick(image("g1_all_standing.jpg"))) == "dlns_2026"


def test_round_all_standing_has_no_absence():
    obs = MinimapReader.load_default().read(image("round_all_standing.jpg"))
    assert all(o.present is not False for o in obs)
    assert sum(o.present is True for o in obs) >= 22


def test_round_mid_game_agrees_with_the_api():
    obs = MinimapReader.load_default().read(image("round_clock1300.jpg"))
    for o in obs:
        if o.present is not None:
            assert o.present == (o.key not in LOST_BY_1300), o
    decided = [o for o in obs if o.present is not None]
    assert len(decided) >= 20
    assert sum(o.present is False for o in decided) >= 9


def test_choice_is_sticky_within_a_broadcast():
    reader = MinimapReader.load_default()
    round_frame, finals_frame = image("round_all_standing.jpg"), image("g1_all_standing.jpg")
    for _ in range(20):
        assert layout(reader.pick(round_frame)) == "dlns_2026_round"
    # One frame that fits the other map better does not switch the geometry...
    assert layout(reader.pick(finals_frame)) == "dlns_2026_round"
    # ...a sustained run does, and a reset forgets the evidence at once.
    for _ in range(40):
        reader.pick(finals_frame)
    assert layout(reader.pick(finals_frame)) == "dlns_2026"
    reader.reset()
    assert layout(reader.pick(round_frame)) == "dlns_2026_round"


def test_frames_without_a_minimap_leave_the_evidence_alone():
    reader = MinimapReader.load_default()
    reader.pick(image("round_all_standing.jpg"))
    before = list(reader._evidence or [])
    reader.pick(image("g1_pregame_no_minimap.jpg"))
    assert reader._evidence == before

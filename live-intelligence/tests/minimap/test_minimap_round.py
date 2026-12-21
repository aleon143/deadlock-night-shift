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


def live(reader, frame):
    """Read a frame and accept it as live, as the pipeline does for a trusted frame."""
    chosen = reader.pick(frame)
    reader.commit()
    return layout(chosen)


def test_choice_is_sticky_within_a_broadcast():
    reader = MinimapReader.load_default()
    round_frame, finals_frame = image("round_all_standing.jpg"), image("g1_all_standing.jpg")
    for _ in range(20):
        assert live(reader, round_frame) == "dlns_2026_round"
    # One live frame that fits the other map better does not switch the geometry...
    assert live(reader, finals_frame) == "dlns_2026_round"
    # ...a sustained run does, and a reset forgets the evidence at once.
    for _ in range(40):
        live(reader, finals_frame)
    assert live(reader, finals_frame) == "dlns_2026"
    reader.reset()
    assert live(reader, round_frame) == "dlns_2026_round"


def test_frames_not_committed_teach_nothing():
    # Codex late r1 #1: replay frames of another map are read but rejected by the engine;
    # however many there are, the live game's geometry stays.
    reader = MinimapReader.load_default()
    round_frame, finals_frame = image("round_all_standing.jpg"), image("g1_all_standing.jpg")
    for _ in range(5):
        live(reader, round_frame)
    for _ in range(100):
        reader.read(finals_frame)  # replay: read, never committed
    assert layout(reader.pick(round_frame)) == "dlns_2026_round"
    assert layout(reader.pick(finals_frame)) == "dlns_2026_round"


def test_frames_without_a_minimap_leave_the_evidence_alone():
    reader = MinimapReader.load_default()
    live(reader, image("round_all_standing.jpg"))
    before = list(reader._evidence or [])
    live(reader, image("g1_pregame_no_minimap.jpg"))
    assert reader._evidence == before


def test_replay_frames_of_another_map_do_not_reach_the_structure_state():
    # Through the engine's own gate: a frame without a trusted clock is not live, so the
    # feed neither tracks it nor lets the reader learn from it.
    from types import SimpleNamespace

    from dlns_live.engine.structures import StructureFeed

    reader = MinimapReader.load_default()
    for _ in range(5):
        live(reader, image("round_all_standing.jpg"))
    feed = StructureFeed(lambda **_: None, 1.0)
    replay_tick = SimpleNamespace(match=object(), clock=SimpleNamespace(game_time_s=None))
    for _ in range(100):
        structures = reader.read(image("g1_all_standing.jpg"))
        obs = SimpleNamespace(structures=structures, minimap_fills=reader.last_fills)
        feed.apply(None, obs, replay_tick, reader)
    assert layout(reader.pick(image("round_all_standing.jpg"))) == "dlns_2026_round"


def test_a_fresh_pipeline_resumed_from_the_store_restores_the_geometry_choice():
    # Codex late r2 #1: the evidence is rebuilt from the fills stored with each observation,
    # so a resumed pipeline reads the next frame with the same geometry as an uninterrupted
    # one.
    import sys

    sys.path.insert(0, str(Path(__file__).parents[1]))
    from helpers import REGISTRY, game

    from dlns_live.db.store import Store
    from dlns_live.engine.engine import Engine
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026
    from dlns_live.vision.minimap import StructureTracker

    def pipeline(store):
        p = Pipeline(
            "src", store, DLNS_2026, None, minimap=(MinimapReader.load_default(), StructureTracker)
        )
        p.engine = Engine("src", REGISTRY)
        p.process_frame = lambda o: p._advance(o, persist_obs=True, publish=True)
        return p

    keys = MinimapReader.load_default().keys
    stream = game(1000, 100, 30)
    for k, o in enumerate(stream):
        o.structures = [{"key": key, "present": True, "score": 1.0} for key in keys]
        # Round map best, with one frame where the finals map scores higher.
        o.minimap_fills = [0.9, 0.5] if k == 20 else [0.5, 0.85]
    store = Store(":memory:")
    whole = pipeline(store)
    whole.run(iter(stream), ends_recording=False)
    evidence = whole.minimap[0]._evidence
    assert evidence is not None and evidence[1] > evidence[0]

    resumed = pipeline(store)
    resumed.engine = Engine("src", REGISTRY)
    resumed.resume(continuing=True)
    assert resumed.minimap[0]._evidence == pytest.approx(evidence)

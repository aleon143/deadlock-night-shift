"""The scan replay with `minimap=True` reads the saved minimap crops through the same
`StructureFeed` the live pipeline uses. Synthetic stream (label_source = synthetic) over two
real minimap crops: it tests the plumbing, not reader accuracy."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

from helpers import game

from dlns_live.engine.structures import out_of_order
from dlns_live.eval.cv_eval import run_engine

MAP = Path(__file__).parent / "minimap" / "fixtures"


def _scan(tmp_path: Path, standing_s: int, destroyed_s: int, clock: int = 600) -> Path:
    scan = tmp_path / "scan"
    (scan / "map").mkdir(parents=True)
    rows = game(100, clock, standing_s + destroyed_s)
    with (scan / "obs.jsonl").open("w") as fh:
        for i, o in enumerate(rows):
            fh.write(json.dumps(dataclasses.asdict(o)) + "\n")
            src = "g1_all_standing.jpg" if i < standing_s else "g1_guardians_destroyed.jpg"
            shutil.copy(MAP / src, scan / "map" / f"{o.video_time_s:09.2f}.jpg")
    return scan


def test_without_the_minimap_the_replay_has_no_structure_state(tmp_path):
    scan = _scan(tmp_path, 10, 30)
    _, ticks = run_engine(scan)
    assert not any(t.match.objectives_observed for t in ticks if t.match)
    assert not any(e.type == "objective" for t in ticks for e in t.new_events)


def test_the_minimap_replay_records_destroyed_guardians(tmp_path):
    scan = _scan(tmp_path, 10, 30)
    engine, ticks = run_engine(scan, minimap=True)
    last = ticks[-1]
    assert last.match.objectives_observed
    lost = sum(last.match.structures_lost[s].get("guardian", 0) for s in ("amber", "sapphire"))
    assert lost >= 5
    # Destroyed guardians are objective events on the game clock, after the icons vanished.
    destroyed = [e for t in ticks for e in t.new_events if e.type == "objective"]
    assert len(destroyed) >= 5
    assert all(":guardian:" in e.subject and 610 <= e.game_time_s < 640 for e in destroyed)


def test_frames_without_a_saved_crop_are_unread_not_standing(tmp_path):
    scan = _scan(tmp_path, 10, 30)
    for p in (scan / "map").iterdir():
        p.unlink()
    _, ticks = run_engine(scan, minimap=True)
    assert not any(t.match.objectives_observed for t in ticks if t.match)


def test_a_loss_earlier_than_any_api_loss_switches_structure_state_off(tmp_path):
    # Guardians gone at game time 40: no DLNS match loses one before 171 s, so the map
    # geometry does not fit this broadcast (D37). Nothing is stated for the match.
    scan = _scan(tmp_path, 10, 30, clock=30)
    _, ticks = run_engine(scan, minimap=True)
    assert not any(t.match.objectives_observed for t in ticks if t.match)
    assert not any(e.type == "objective" for t in ticks for e in t.new_events)
    # Before the absence was declared the map showed every guardian standing; from the
    # switch-off on, no count reaches the model.
    tail = [t.features for t in ticks[-10:] if t.features is not None]
    assert tail and all(f["amber_guardians_lost"] is None for f in tail)


def test_structures_already_gone_at_an_early_join_are_not_counted(tmp_path):
    # The tracker's first frame already lacks the guardians, at game time 30.
    scan = _scan(tmp_path, 0, 40, clock=30)
    _, ticks = run_engine(scan, minimap=True)
    last = ticks[-1].match
    assert not last.objectives_observed
    assert all(not any(v for v in last.structures_lost[s].values()) for s in last.structures_lost)


def test_lane_order():
    assert not out_of_order({})
    assert not out_of_order({"guardian": 2, "walker": 1})
    assert out_of_order({"walker": 1})
    assert out_of_order({"guardian": 1, "base_guardian": 1})
    assert out_of_order({"guardian": 3, "walker": 1, "patron": 1})
    assert not out_of_order({"guardian": 1, "walker": 1, "shrine": 1, "patron": 1})

"""The scan replay with `minimap=True` reads the saved minimap crops through the same
`StructureFeed` the live pipeline uses. Synthetic stream (label_source = synthetic) over two
real minimap crops: it tests the plumbing, not reader accuracy."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

from helpers import game

from dlns_live.eval.cv_eval import run_engine

MAP = Path(__file__).parent / "minimap" / "fixtures"


def _scan(tmp_path: Path, standing_s: int, destroyed_s: int) -> Path:
    scan = tmp_path / "scan"
    (scan / "map").mkdir(parents=True)
    rows = game(100, 600, standing_s + destroyed_s)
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

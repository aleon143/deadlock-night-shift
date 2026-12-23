"""Whole recordings through one engine, from the cached scans (label_source = api for the
match IDs; the scans are real footage). Skipped where the scans are not on the machine: they
are git-ignored. These are the cases Codex reproduced on the recordings in rounds 2 and 3."""

from pathlib import Path

import pytest

from dlns_live.config import DATA_ROOT
from dlns_live.engine.engine import Engine
from dlns_live.tools import scanio
from dlns_live.vision.hud import observation_from_dict

SCANS = DATA_ROOT / "scans"
pytestmark = pytest.mark.footage


class Known:
    def __init__(self, ids):
        self.ids = set(ids)

    def registry_game(self, match_id):
        if match_id not in self.ids:
            return None
        return {"amber_team": None, "sapphire_team": None, "series_id": None, "game_number": None}

    def team_for_name(self, name):
        return None

    def team_name(self, team_id):
        return None


def replay(names, registry):
    engine, matches, out = Engine("replay", registry), [], []
    for name in names:
        folder = Path(SCANS) / name
        if not scanio.enrichment_is_current(folder):
            pytest.skip(f"no current enriched scan in {folder}")
        for row in scanio.observations(folder):
            tick = engine.process(observation_from_dict(row))
            out.append((name, tick))
            if tick.match is not None and all(tick.match is not m for m in matches):
                matches.append(tick.match)
    return engine, matches, out


@pytest.mark.parametrize("registry", [Known([112691800, 112714806]), None])
def test_na_finals_with_game_2_aired_twice(registry):
    names = ["kSoLtekXbKk", "kSoLtekXbKk_g2", "kSoLtekXbKk_g3"]
    engine, matches, out = replay(names, registry)
    assert [m.match_id for m in matches] == [112691800, 112714806]
    second = matches[1]
    assert second.last_video_time_s < 6000  # nothing of the second airing was applied
    rerun = [t for name, t in out if name == "kSoLtekXbKk_g3"]
    assert all(t.features is None and not t.new_events for t in rerun)
    deaths = [e for e in second.events if e.type == "death"]
    assert len(deaths) in (54, 55)  # 55 when scanned alone from the same frames


def test_eu_finals_whole_recording():
    engine, matches, out = replay(["qp0mpcj7qYs"], Known([109111762, 109130915]))
    assert [m.match_id for m in matches] == [109111762, 109130915]
    assert all(sum(e.type == "match_start" for e in m.events) == 1 for m in matches)
    late = [t for _, t in out if t.video_time_s > matches[1].last_video_time_s + 60]
    assert all(t.features is None and not t.new_events for t in late)

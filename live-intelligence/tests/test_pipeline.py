"""Pipeline and store on synthetic frames with a scripted reader (label_source = synthetic)."""

import json

import numpy as np
import pytest
from helpers import ScriptedReader, synthetic_frame

from dlns_live.db.store import Store
from dlns_live.pipeline import Pipeline, _latest_only
from dlns_live.video.source import Frame
from dlns_live.vision.hud import HudObservation
from dlns_live.vision.layout import DLNS_2026


class Model:
    model_version = "test-model"

    class _P:
        p_amber, p_sapphire, tier, model_version, missing = 0.4, 0.6, 1, "test-model", ()

    def predict(self, features):
        assert features["game_time_s"] is not None
        return self._P()


class Bus:
    def __init__(self):
        self.snapshots = []

    def publish(self, snapshot):
        self.snapshots.append(snapshot)


def frames(n, start_v=100.0, start_clock=0, in_game=True):
    reader = ScriptedReader()
    for i in range(n):
        c = start_clock + i
        reader.clock = f"{c // 60}:{c % 60:02d}"
        yield reader, Frame(i, start_v + i, synthetic_frame(in_game=in_game))


def make(store, source_id="src", **kw):
    return Pipeline(source_id, store, DLNS_2026, ScriptedReader(), model=Model(), fps=1.0, **kw)


def feed(pipeline, n, **kw):
    out = []
    for reader, frame in frames(n, **kw):
        pipeline.reader = reader
        out.append(pipeline.process_frame(frame))
    pipeline.store.commit()
    return out


def counts(store):
    return {
        t: store.conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in ("observations", "matches", "events", "snapshots", "predictions")
    }


def test_end_to_end_state_and_storage(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    bus = Bus()
    pipeline = make(store, bus=bus)
    snaps = feed(pipeline, 12)
    last = snaps[-1]
    assert last["schema"] == "dlns-live/state/1"
    assert last["match_id"] == 112691800 and last["game_time_s"] == 11
    assert last["sides"]["amber"]["screen"] == "left"
    assert last["sides"]["amber"]["souls"] == 10000
    assert last["health"]["status"] == "live"
    assert last["win_probability"] == {
        "amber": 0.4,
        "sapphire": 0.6,
        "tier": 1,
        "model_version": "test-model",
        "missing": [],
    }
    assert len(bus.snapshots) == 12
    c = counts(store)
    assert c["observations"] == 12 and c["matches"] == 1
    row = store.conn.execute("SELECT * FROM matches").fetchone()
    assert row["match_key"] == "src#112691800" and row["amber_screen"] == "left"
    # Three clocks stay distinct in storage.
    obs = store.conn.execute(
        "SELECT video_time_ms, game_time_s, processed_at FROM observations "
        "ORDER BY video_time_ms DESC LIMIT 1"
    ).fetchone()
    assert obs["video_time_ms"] == 111000 and obs["game_time_s"] == 11 and obs["processed_at"]


def test_processing_the_same_footage_twice_adds_nothing(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store, run_id="a"), 12)
    first = counts(store)
    events = [r[0] for r in store.conn.execute("SELECT event_id FROM events ORDER BY 1")]
    feed(make(store, run_id="b"), 12)
    assert counts(store) == first
    assert [r[0] for r in store.conn.execute("SELECT event_id FROM events ORDER BY 1")] == events


def test_resume_rebuilds_state_without_reading_video(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store), 10)
    store.clear_derived("src")
    again = make(store)
    reader = again.reader
    assert again.resume() == 109.0
    assert reader.calls == 0  # nothing was re-read
    assert again.engine.match.match_id == 112691800
    assert again.engine.clock.last == (9, 109.0)
    assert counts(store)["matches"] == 1


def test_no_hud_is_idle_and_shows_no_probability(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    snaps = feed(make(store), 3, in_game=False)
    assert snaps[-1]["health"]["status"] == "idle"
    assert snaps[-1]["win_probability"] is None
    assert counts(store)["snapshots"] == 0


def test_lost_clock_goes_stale_and_hides_the_probability(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    pipeline = make(store)
    feed(pipeline, 5)
    reader = ScriptedReader()
    reader.clock = "??"
    pipeline.reader = reader
    snaps = [pipeline.process_frame(Frame(10 + i, 105.0 + i, synthetic_frame())) for i in range(10)]
    assert snaps[2]["health"]["status"] == "live"  # a short dropout is tolerated
    assert snaps[-1]["health"]["status"] == "stale"  # more than 5 s without a trusted clock
    assert snaps[-1]["win_probability"] is None


def test_observation_payload_round_trips(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store), 3)
    payload = json.loads(store.conn.execute("SELECT payload FROM observations").fetchone()[0])
    assert payload["clock"]["text"] == "0:00" and payload["bar_faction"]["left"] == "amber"


def test_latest_only_drops_stale_frames():
    seen = []
    for item in _latest_only(iter(range(1000))):
        seen.append(item)
    assert seen[-1] == 999 and seen == sorted(seen)
    assert len(seen) <= 1000


def test_registry_load_and_lookup(tmp_path):
    reg = tmp_path / "reg"
    reg.mkdir()
    (reg / "teams.csv").write_text("team_id,display_name\ncloud9,Cloud9\n")
    (reg / "team_aliases.csv").write_text(
        "alias,team_id,valid_from,valid_to\nMelee Creeps,cloud9,,2026-11-10\n"
    )
    (reg / "games.csv").write_text(
        "game_key,event_id,series_id,game_number,match_id,amber_team,sapphire_team,status\n"
        "g1,e,s,1,112691800,new-legacy,cloud9,eligible\n"
    )
    store = Store(tmp_path / "live.sqlite")
    store.load_registry(reg)
    store.load_registry(reg)  # idempotent
    assert store.team_for_name("MELEE CREEPS") == "cloud9"
    assert store.registry_game(112691800)["sapphire_team"] == "cloud9"
    assert store.registry_game(1) is None


@pytest.mark.parametrize("in_game", [True, False])
def test_the_service_knows_of_a_slow_read_only_without_a_game(tmp_path, monkeypatch, in_game):
    from dlns_live.serve import StateBus

    pipeline = make(Store(tmp_path / "live.sqlite"))
    pipeline.bus = bus = StateBus()
    seen = []

    def hook(image, layout, obs):
        seen.append(bus.stats()["slow_read"])
        raise RuntimeError("stop here")

    pipeline.extra_readers = [hook]
    obs = HudObservation(video_time_s=0.0, in_game=in_game, bar_faction={})
    monkeypatch.setattr("dlns_live.pipeline.read_hud", lambda *a, **k: obs)
    with pytest.raises(RuntimeError):
        pipeline.process_frame(Frame(0, 0.0, np.zeros((4, 4, 3), np.uint8)))
    assert seen == [not in_game] and bus.stats()["slow_read"] is False

    at_publish = []
    pipeline.extra_readers = []
    monkeypatch.setattr(bus, "publish", lambda s: at_publish.append(bus.stats()["slow_read"]))
    pipeline.process_frame(Frame(1, 1.0, np.zeros((4, 4, 3), np.uint8)))
    # Cleared only once the new state is out (Claude r6 #3).
    assert at_publish == [not in_game] and bus.stats()["slow_read"] is False

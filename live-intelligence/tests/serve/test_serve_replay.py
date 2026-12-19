from __future__ import annotations

import importlib.util
import json
import threading
from pathlib import Path

import pytest

from dlns_live.serve.bus import StateBus
from dlns_live.serve.replay import load_snapshots, replay

PROJECT = Path(__file__).resolve().parents[2]
SAMPLE = PROJECT / "overlay" / "sample" / "state_sample.jsonl"


class FakeTime:
    """A clock that only moves when `sleep` is called."""

    def __init__(self) -> None:
        self.now = 50.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 6))
        self.now += seconds


def _run(video_times, make_snapshot, **kwargs):
    time = FakeTime()
    bus = StateBus()
    published_at: list[float] = []
    original = bus.publish

    def recording_publish(snapshot):
        published_at.append(round(time.now - 50.0, 6))
        return original(snapshot)

    bus.publish = recording_publish  # type: ignore[method-assign]
    snapshots = [make_snapshot(video_time_s=t) for t in video_times]
    sent = replay(snapshots, bus, sleep=time.sleep, clock=time.clock, **kwargs)
    return sent, published_at, time.sleeps, bus


def test_replay_follows_video_time_deltas(make_snapshot):
    sent, at, sleeps, bus = _run([100.0, 100.5, 102.5, 103.0], make_snapshot)
    assert sent == 4
    assert at == [0.0, 0.5, 2.5, 3.0]
    assert sleeps == [0.5, 2.0, 0.5]
    assert bus.latest()["video_time_s"] == 103.0


def test_replay_speed_divides_the_waits(make_snapshot):
    _, at, sleeps, _ = _run([0.0, 2.0, 6.0], make_snapshot, speed=4.0)
    assert at == [0.0, 0.5, 1.5]
    assert sleeps == [0.5, 1.0]


def test_replay_schedule_is_absolute_so_slow_publishing_does_not_drift(make_snapshot):
    time = FakeTime()
    bus = StateBus()
    original = bus.publish

    def slow_publish(snapshot):
        time.now += 0.3  # each publish costs 0.3 s
        return original(snapshot)

    bus.publish = slow_publish  # type: ignore[method-assign]
    replay(
        [make_snapshot(video_time_s=t) for t in (0.0, 1.0, 2.0, 3.0)],
        bus,
        sleep=time.sleep,
        clock=time.clock,
    )
    assert time.sleeps == [0.7, 0.7, 0.7]
    assert time.now - 50.0 == pytest.approx(3.3)


def test_replay_handles_gaps_backward_and_missing_times(make_snapshot):
    _, at, _, _ = _run([0.0, 60.0, 61.0], make_snapshot, max_gap_s=5.0)
    assert at == [0.0, 5.0, 6.0]
    _, at, _, _ = _run([10.0, 5.0, None, 6.0], make_snapshot)
    assert at == [0.0, 0.0, 0.0, 1.0]


def test_replay_restamps_wall_time_without_mutating_input(make_snapshot):
    bus = StateBus()
    source = make_snapshot()
    replay([source], bus)
    assert source["wall_time"] == "2026-01-01T00:00:00Z"
    assert bus.latest()["wall_time"] != source["wall_time"]
    bus2 = StateBus()
    replay([source], bus2, restamp=False)
    assert bus2.latest() is source


def test_replay_stops_on_event_and_rejects_bad_speed(make_snapshot):
    stop = threading.Event()
    stop.set()
    bus = StateBus()
    assert replay([make_snapshot()], bus, stop_event=stop) == 0
    with pytest.raises(ValueError):
        replay([], bus, speed=0)


def test_load_snapshots_reports_the_bad_line(tmp_path, make_snapshot):
    path = tmp_path / "state.jsonl"
    path.write_text(
        json.dumps(make_snapshot()) + "\n\n" + json.dumps({"schema": "other/1"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"state\.jsonl:3"):
        load_snapshots(path)
    path.write_text(json.dumps(make_snapshot()) + "\n{not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"state\.jsonl:2"):
        load_snapshots(path)


def _generator():
    spec = importlib.util.spec_from_file_location(
        "serve_make_sample", PROJECT / "scripts" / "serve_make_sample.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sample_file_is_valid_synthetic_and_reproducible():
    snapshots = load_snapshots(SAMPLE)
    assert len(snapshots) > 100
    assert {s["source_id"] for s in snapshots} == {"synthetic:serve-sample"}
    statuses = {s["health"]["status"] for s in snapshots}
    assert {"live", "idle", "unreliable"} <= statuses
    times = [s["video_time_s"] for s in snapshots]
    assert times == sorted(times)
    assert max(b - a for a, b in zip(times, times[1:], strict=False)) > 20  # the stale gap
    for snap in snapshots:  # contract §4: no probability unless live and in game
        if snap["health"]["status"] != "live" or snap["phase"] != "in_game":
            assert snap["win_probability"] is None
        else:
            wp = snap["win_probability"]
            assert wp["amber"] + wp["sapphire"] == pytest.approx(1.0)
        assert len(snap["recent_events"]) <= 5
    assert _generator().generate() == snapshots


def test_sample_replays_through_the_bus():
    bus = StateBus()
    snapshots = load_snapshots(SAMPLE)
    sent = replay(snapshots, bus, sleep=lambda _s: None, clock=lambda: 0.0)
    assert sent == len(snapshots)
    assert len(bus.history()) > 50

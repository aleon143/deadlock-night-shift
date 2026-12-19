"""Regressions for the Codex model-serve review, round 1, findings 6 and 7."""

import json

import pytest

from dlns_live.serve.bus import SchemaError, StateBus


def snap(**over):
    base = {
        "schema": "dlns-live/state/1",
        "phase": "in_game",
        "match_id": 1,
        "game_time_s": 100,
        "health": {"status": "live"},
        "win_probability": {"amber": 0.3, "sapphire": 0.7},
        "confidence": {"souls": 1.0},
    }
    base.update(over)
    return base


def test_ms6_probabilities_that_do_not_add_up_are_refused():
    bus = StateBus()
    with pytest.raises(SchemaError, match="add up"):
        bus.publish(snap(win_probability={"amber": 0.8, "sapphire": 0.8}))
    assert bus.latest() is None


@pytest.mark.parametrize(
    "over",
    [
        {"phase": "paused"},
        {"phase": "replay"},
        {"phase": None},
        {"health": {"status": "stale"}},
        {"health": {"status": "unreliable"}},
    ],
)
def test_ms6_a_probability_outside_live_play_is_not_served_or_recorded(over):
    bus = StateBus()
    bus.publish(snap(**over))
    assert bus.latest()["win_probability"] is None
    assert bus.history() == []


def test_ms6_live_play_is_served_unchanged():
    bus = StateBus()
    bus.publish(snap())
    assert bus.latest()["win_probability"] == {"amber": 0.3, "sapphire": 0.7}
    assert len(bus.history()) == 1


def test_ms7_a_snapshot_that_cannot_be_written_as_json_keeps_the_last_good_one():
    bus = StateBus()
    bus.publish(snap())
    for bad in ({"souls": float("nan")}, {"souls": float("inf")}, {"souls": object()}):
        with pytest.raises(SchemaError, match="JSON"):
            bus.publish(snap(game_time_s=200, confidence=bad))
    assert bus.latest()["game_time_s"] == 100
    json.dumps(bus.latest(), allow_nan=False)

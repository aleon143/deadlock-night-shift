from __future__ import annotations

import asyncio
import threading

import pytest

from dlns_live.serve.bus import SchemaError, StateBus


def test_publish_stores_latest_and_counts(make_snapshot, clock):
    bus = StateBus(clock=clock)
    assert bus.latest() is None
    assert bus.view().age_s is None
    first = make_snapshot(game_time_s=10)
    second = make_snapshot(game_time_s=11)
    assert bus.publish(first) == 1
    assert bus.publish(second) == 2
    clock.advance(2.5)
    view = bus.view()
    assert view.snapshot is second
    assert view.seq == 2
    assert view.age_s == pytest.approx(2.5)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        "dlns-live/state/1",
        {},
        {"schema": "dlns-live/state/2"},
        {"schema": "dlns-live/state/1", "phase": "halftime"},
        {"schema": "dlns-live/state/1", "health": {"status": "great"}},
        {"schema": "dlns-live/state/1", "health": "live"},
        {"schema": "dlns-live/state/1", "win_probability": {"amber": 1.2, "sapphire": -0.2}},
        {"schema": "dlns-live/state/1", "win_probability": {"amber": float("nan")}},
        {"schema": "dlns-live/state/1", "recent_events": {"not": "a list"}},
    ],
)
def test_schema_rejection_stores_nothing(bad, make_snapshot):
    bus = StateBus()
    good = make_snapshot()
    bus.publish(good)
    with pytest.raises(SchemaError):
        bus.publish(bad)
    assert bus.latest() is good
    assert bus.stats()["published"] == 1
    assert bus.stats()["rejected"] == 1


def test_minimal_snapshot_with_nulls_is_accepted():
    bus = StateBus()
    bus.publish(
        {
            "schema": "dlns-live/state/1",
            "phase": None,
            "sides": None,
            "win_probability": None,
            "confidence": None,
            "health": None,
            "recent_events": None,
        }
    )
    assert bus.history() == []


def _wp(p):
    return {"amber": p, "sapphire": 1 - p, "tier": 1, "model_version": "t"}


def test_history_records_only_live_in_game_probabilities(make_snapshot):
    bus = StateBus()
    bus.publish(make_snapshot(game_time_s=10, win_probability=_wp(0.4)))
    bus.publish(make_snapshot(game_time_s=11, win_probability=None))
    bus.publish(
        make_snapshot(game_time_s=12, win_probability=_wp(0.9), health={"status": "unreliable"})
    )
    bus.publish(make_snapshot(game_time_s=13, win_probability=_wp(0.9), phase="replay"))
    bus.publish(make_snapshot(game_time_s=None, win_probability=_wp(0.9)))
    bus.publish(make_snapshot(game_time_s=14, win_probability=_wp(0.45)))
    assert bus.history() == [(10.0, 0.4), (14.0, 0.45)]


def test_history_same_second_replaces_and_backward_clock_truncates(make_snapshot):
    bus = StateBus()
    for t, p in [(10, 0.4), (11, 0.41), (11, 0.42), (12, 0.43), (13, 0.44)]:
        bus.publish(make_snapshot(game_time_s=t, win_probability=_wp(p)))
    assert bus.history() == [(10.0, 0.4), (11.0, 0.42), (12.0, 0.43), (13.0, 0.44)]
    bus.publish(make_snapshot(game_time_s=11, win_probability=_wp(0.5)))
    assert bus.history() == [(10.0, 0.4), (11.0, 0.5)]


def test_history_resets_on_new_match_but_not_on_unread_match_id(make_snapshot):
    bus = StateBus()
    bus.publish(make_snapshot(match_id=1, game_time_s=10, win_probability=_wp(0.4)))
    bus.publish(make_snapshot(match_id=None, game_time_s=11, win_probability=_wp(0.41)))
    assert len(bus.history()) == 2
    bus.publish(make_snapshot(match_id=2, game_time_s=5, win_probability=_wp(0.5)))
    assert bus.history() == [(5.0, 0.5)]
    assert bus.view().match_id == 2


def test_history_is_bounded(make_snapshot):
    bus = StateBus(history_max=3)
    for t in range(10):
        bus.publish(make_snapshot(game_time_s=t, win_probability=_wp(0.5)))
    assert [t for t, _ in bus.history()] == [7.0, 8.0, 9.0]


def test_subscriber_receives_from_another_thread(make_snapshot):
    async def scenario():
        bus = StateBus()
        with bus.subscribe() as sub:
            thread = threading.Thread(target=bus.publish, args=(make_snapshot(game_time_s=42),))
            thread.start()
            seq, snap = await asyncio.wait_for(sub.get(), 2)
            thread.join()
            assert seq == 1
            assert snap["game_time_s"] == 42
            assert bus.stats()["subscribers"] == 1
        assert bus.stats()["subscribers"] == 0

    asyncio.run(scenario())


def test_slow_subscriber_drops_oldest_and_publisher_never_blocks(make_snapshot):
    async def scenario():
        bus = StateBus(queue_max=4)
        sub = bus.subscribe()
        done = threading.Event()

        def produce():
            for t in range(100):
                bus.publish(make_snapshot(game_time_s=t))
            done.set()

        # The subscriber's loop is busy (blocked here) while the publisher runs to completion.
        thread = threading.Thread(target=produce)
        thread.start()
        assert done.wait(5), "publisher blocked on a subscriber that is not reading"
        thread.join()
        await asyncio.sleep(0.05)  # let the loop run the queued offers
        assert sub.qsize() == 4
        assert sub.dropped == 96
        got = [(await sub.get())[1]["game_time_s"] for _ in range(4)]
        assert got == [96, 97, 98, 99]
        assert bus.stats()["dropped"] == 96
        sub.close()

    asyncio.run(scenario())


def test_publish_survives_a_subscriber_whose_loop_is_gone(make_snapshot):
    bus = StateBus()

    async def subscribe_and_leave():
        bus.subscribe()  # never closed, as after a crashed handler

    asyncio.run(subscribe_and_leave())  # the loop is closed now
    assert bus.publish(make_snapshot()) == 1


def test_invalid_sizes_rejected():
    with pytest.raises(ValueError):
        StateBus(queue_max=0)
    with pytest.raises(ValueError):
        StateBus(history_max=0)

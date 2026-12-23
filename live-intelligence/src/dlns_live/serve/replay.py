"""Replay a JSONL file of contract §4 snapshots through the bus and the server.

Demonstrates the overlay with no broadcast and no computer vision::

    uv run python -m dlns_live.serve.replay --file overlay/sample/state_sample.jsonl --speed 4

Timing follows the ``video_time_s`` deltas between consecutive snapshots, divided by ``--speed``.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dlns_live.serve.app import start_server_thread
from dlns_live.serve.bus import SchemaError, StateBus, validate_snapshot


def load_snapshots(path: Path | str) -> list[dict[str, Any]]:
    """Read and validate a JSONL file; blank lines are ignored."""
    snapshots: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                snapshot = json.loads(line)
                validate_snapshot(snapshot)
            except (json.JSONDecodeError, SchemaError) as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
            snapshots.append(snapshot)
    return snapshots


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def replay(
    snapshots: Iterable[dict[str, Any]],
    bus: StateBus,
    *,
    speed: float = 1.0,
    max_gap_s: float | None = None,
    restamp: bool = True,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    stop_event: threading.Event | None = None,
) -> int:
    """Publish ``snapshots`` in order with their original spacing. Returns how many were sent.

    The schedule is absolute (anchored at the first snapshot), so publish overhead does not
    accumulate as drift. A snapshot without ``video_time_s``, or one whose time goes backwards,
    is published immediately after its predecessor. ``max_gap_s`` caps a single wait (in video
    seconds) so that long breaks in a recording can be skipped. With ``restamp`` the published
    copy carries the current ``wall_time``.
    """
    if speed <= 0:
        raise ValueError("speed must be positive")
    sent = 0
    due = clock()
    previous: float | None = None
    for snapshot in snapshots:
        if stop_event is not None and stop_event.is_set():
            break
        video_time = snapshot.get("video_time_s")
        if isinstance(video_time, (int, float)) and not isinstance(video_time, bool):
            if previous is not None and video_time > previous:
                gap = video_time - previous
                if max_gap_s is not None:
                    gap = min(gap, max_gap_s)
                due += gap / speed
            previous = float(video_time)
        wait = due - clock()
        if wait > 0:
            sleep(wait)
        bus.publish({**snapshot, "wall_time": _now_iso()} if restamp else snapshot)
        sent += 1
    return sent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--file", required=True, type=Path, help="JSONL file of state snapshots")
    parser.add_argument("--speed", type=float, default=1.0, help="playback speed (default 1)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stale-after", type=float, default=5.0, help="seconds (default 5)")
    parser.add_argument("--max-gap", type=float, default=None, help="cap one wait, video seconds")
    parser.add_argument("--loop", action="store_true", help="start again at the end")
    parser.add_argument(
        "--hold", type=float, default=10.0, help="keep serving this long after the end (s)"
    )
    args = parser.parse_args(argv)

    snapshots = load_snapshots(args.file)
    if not snapshots:
        parser.error(f"{args.file} contains no snapshots")
    bus = StateBus()
    server = start_server_thread(bus, args.host, args.port, stale_after_s=args.stale_after)
    print(f"replaying {len(snapshots)} snapshots at {args.speed:g}x")
    print(f"  overlay: {server.url}/overlay/")
    print(f"  debug:   {server.url}/debug/")
    try:
        while True:
            replay(snapshots, bus, speed=args.speed, max_gap_s=args.max_gap)
            if not args.loop:
                break
        print(f"end of file; serving for another {args.hold:g} s (the overlay will go stale)")
        time.sleep(args.hold)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Extract labeled training frames from a broadcast VOD.

Every event in the events CSV becomes a window of frames around it, and each
frame gets a manifest row with the full label: event type, which team did it,
which team lost it, lane, map, match id and timing. Random "nothing happening"
frames can be added as negatives. The label format is described in
docs/labeling.md.

Events CSV columns (one row per event):
    map,timestamp,event_type,team,lane,game_clock,player,note
    1,00:31:57,walker,sapphire,left,15:58,Bischu,
    1,00:22:02,first_blood,amber,,6:13,,

Maps CSV columns (optional, one row per map):
    map,match_id,amber_name,sapphire_name,vod_start,vod_end,layout,minimap_bottom
    1,152324662,AUSKR,Team Focus,00:15:49,00:59:10,dlns_apac,amber

Output layout:
    <out>/map<N>/<event_type>/<event_id>_<type>_<team>_<HHhMMmSSs>_<offset>.png
    <out>/map<N>/background/<bg_id>_none_<HHhMMmSSs>_p0.0.png
    <out>/manifest.csv   (one row per frame)

Usage (PowerShell or WSL, needs ffmpeg + ffprobe on PATH):
    python tools/extract_events.py vod.mp4 events.csv --maps maps.csv --out screenshots
    python tools/extract_events.py vod.mp4 events.csv --window -2 6 --fps 2 --background 200
    python tools/extract_events.py vod.mp4 events.csv --offsets -1 0 1
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import subprocess
import sys
from bisect import bisect_left
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

TEAMS = ("amber", "sapphire")
API_TEAM = {"amber": "Team0", "sapphire": "Team1"}
TEAM_ALIASES = {
    **dict.fromkeys(
        ["amber", "team0", "left", "orange", "gold", "yellow", "hidden_king"], "amber"
    ),
    **dict.fromkeys(["sapphire", "team1", "right", "blue", "archmother"], "sapphire"),
}

LANES = ("left", "center", "right")
LANE_EVENTS = frozenset({"guardian", "walker", "base_guardian"})
EVENT_TYPES = frozenset(
    {
        "kill",
        "first_blood",
        "team_wipe",
        "guardian",
        "walker",
        "base_guardian",
        "shrine",
        "patron_phase",
        "patron_destroyed",
        "mid_boss",
        "urn",
        "rift",
    }
)

EVENT_COLUMNS = {"map", "timestamp", "event_type", "team"}
MANIFEST_FIELDS = [
    "path",
    "event_id",
    "sample_kind",
    "map",
    "match_id",
    "layout",
    "event_type",
    "team",
    "lost_by",
    "api_team",
    "team_name",
    "lost_by_name",
    "lane",
    "lane_owner_view",
    "minimap_bottom",
    "player",
    "event_seconds",
    "offset",
    "frame_seconds",
    "phase",
    "game_clock",
    "note",
    "source_video",
]


@dataclass(frozen=True)
class Event:
    event_id: str
    map: int
    seconds: float
    event_type: str
    team: str
    lane: str
    game_clock: float | None
    player: str
    note: str


@dataclass(frozen=True)
class MapInfo:
    map: int
    match_id: str = ""
    amber_name: str = ""
    sapphire_name: str = ""
    vod_start: float | None = None
    vod_end: float | None = None
    layout: str = ""
    minimap_bottom: str = (
        "amber"  # whose base is at the bottom of the broadcast minimap
    )

    def team_name(self, team: str) -> str:
        return {"amber": self.amber_name, "sapphire": self.sapphire_name}.get(team, "")


@dataclass(frozen=True)
class FramePlan:
    seconds: float
    path: str  # relative to the output folder
    row: dict[str, str]


# --- parsing helpers ----------------------------------------------------------


def parse_timestamp(text: str) -> float:
    """Accept 'SS', 'MM:SS', 'HH:MM:SS', each with optional decimals."""
    text = text.strip()
    if not re.fullmatch(r"\d+(\.\d+)?(:\d{1,2}(\.\d+)?){0,2}", text):
        raise ValueError(f"bad timestamp: {text!r}")
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def slugify(label: str) -> str:
    """Safe folder/file name: lowercase, letters/digits/underscore only."""
    slug = re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")
    if not slug:
        raise ValueError(f"label becomes empty after cleaning: {label!r}")
    return slug


def format_ts(seconds: float) -> str:
    """12345.6 -> '03h25m45.6s' (sorts correctly as text)."""
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}h{int(m):02d}m{s:04.1f}s"


def format_clock(seconds: float) -> str:
    """958 -> '15:58' (the in-game clock style)."""
    m, s = divmod(round(seconds), 60)
    return f"{m}:{s:02d}"


def offset_tag(offset: float) -> str:
    """-1 -> 'm1.0', 0 -> 'p0.0', 1.5 -> 'p1.5' (no '+'/'-' in filenames)."""
    return f"{'m' if offset < 0 else 'p'}{abs(offset):.1f}"


def normalize_team(raw: str) -> str:
    key = slugify(raw) if raw.strip() else ""
    if key not in TEAM_ALIASES:
        raise ValueError(f"unknown team {raw!r}; use amber or sapphire")
    return TEAM_ALIASES[key]


def other_team(team: str) -> str:
    return TEAMS[1 - TEAMS.index(team)]


def lane_from_owner_view(lane: str, owner: str, minimap_bottom: str) -> str:
    """Translate a minimap lane (left/center/right as seen on screen) to the owner's view.

    The broadcast minimap never rotates. A team whose base is at the bottom looks up
    the map, so its left is screen-left. A team whose base is at the top looks down
    the map, so its left is screen-right. Example with amber at the bottom: sapphire's
    left guardian sits on the right of the minimap, next to amber's right guardian.
    """
    if owner == minimap_bottom or lane in ("", "center"):
        return lane
    return {"left": "right", "right": "left"}[lane]


def _parse_map(raw: str) -> int:
    if not raw.strip().isdigit():
        raise ValueError(f"map must be a whole number, got {raw!r}")
    return int(raw)


def _optional_ts(raw: str | None) -> float | None:
    return parse_timestamp(raw) if raw and raw.strip() else None


# --- reading CSVs -------------------------------------------------------------


def _rows(csv_path: Path, required: set[str]) -> Iterable[tuple[int, dict[str, str]]]:
    with csv_path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = set(reader.fieldnames or [])
        missing = required - columns
        if missing:
            hint = ""
            if "label" in columns:
                hint = (
                    " (this looks like the old timestamp,label,note format; "
                    "see docs/labeling.md for the new columns)"
                )
            raise ValueError(f"{csv_path} is missing columns: {sorted(missing)}{hint}")
        for line, row in enumerate(reader, start=2):  # line 1 is the header
            yield line, {k: (v or "").strip() for k, v in row.items() if k}


def _parse_event(row: dict[str, str]) -> Event:
    map_no = _parse_map(row["map"])
    event_type = slugify(row["event_type"]) if row["event_type"] else ""
    if event_type not in EVENT_TYPES:
        raise ValueError(
            f"unknown event_type {row['event_type']!r}; "
            f"use one of {sorted(EVENT_TYPES)}"
        )
    team = normalize_team(row["team"])
    lane = row.get("lane", "").lower()
    if event_type in LANE_EVENTS and lane not in LANES:
        raise ValueError(f"{event_type} needs lane left/center/right, got {lane!r}")
    if event_type not in LANE_EVENTS and lane:
        raise ValueError(
            f"lane is only used for {sorted(LANE_EVENTS)}, not {event_type}"
        )
    return Event(
        event_id="",  # assigned after sorting
        map=map_no,
        seconds=parse_timestamp(row["timestamp"]),
        event_type=event_type,
        team=team,
        lane=lane,
        game_clock=_optional_ts(row.get("game_clock")),
        player=row.get("player", ""),
        note=row.get("note", ""),
    )


def read_events(csv_path: Path) -> list[Event]:
    """Read and validate events; ids are numbered per map in time order."""
    parsed: list[Event] = []
    for line, row in _rows(csv_path, EVENT_COLUMNS):
        try:
            parsed.append(_parse_event(row))
        except ValueError as e:
            raise ValueError(f"{csv_path.name}:{line}: {e}") from e

    parsed.sort(key=lambda e: (e.map, e.seconds))
    counters: dict[int, int] = {}
    events = []
    for ev in parsed:
        counters[ev.map] = counters.get(ev.map, 0) + 1
        events.append(
            Event(**{**ev.__dict__, "event_id": f"m{ev.map}_e{counters[ev.map]:03d}"})
        )
    return events


def read_maps(csv_path: Path) -> dict[int, MapInfo]:
    maps: dict[int, MapInfo] = {}
    for line, row in _rows(csv_path, {"map"}):
        try:
            info = MapInfo(
                map=_parse_map(row["map"]),
                match_id=row.get("match_id", ""),
                amber_name=row.get("amber_name", ""),
                sapphire_name=row.get("sapphire_name", ""),
                vod_start=_optional_ts(row.get("vod_start")),
                vod_end=_optional_ts(row.get("vod_end")),
                layout=row.get("layout", ""),
                minimap_bottom=normalize_team(row.get("minimap_bottom") or "amber"),
            )
        except ValueError as e:
            raise ValueError(f"{csv_path.name}:{line}: {e}") from e
        maps[info.map] = info
    return maps


# --- frame planning (pure) ----------------------------------------------------


def window_offsets(start: float, end: float, fps: float) -> list[float]:
    """Evenly spaced offsets from start to end inclusive, e.g. (-2, 6, 2) -> 17 values."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    if end < start:
        raise ValueError("window end must not be before its start")
    steps = round((end - start) * fps)
    return [round(start + i / fps, 3) for i in range(steps + 1)]


def phase_of(offset: float) -> str:
    return "before" if offset < 0 else "at" if offset == 0 else "after"


def sample_background(
    n: int,
    start: float,
    end: float,
    event_times: Sequence[float],
    min_gap: float,
    rng: random.Random,
    max_tries_per_frame: int = 200,
) -> list[float]:
    """Up to n random times in [start, end], each at least min_gap from every event."""
    events = sorted(event_times)

    def clear(t: float) -> bool:
        i = bisect_left(events, t)
        near = events[max(i - 1, 0) : i + 1]
        return all(abs(t - e) >= min_gap for e in near)

    times: list[float] = []
    tries = 0
    while len(times) < n and tries < n * max_tries_per_frame and end > start:
        tries += 1
        t = round(rng.uniform(start, end), 1)
        if clear(t) and t not in times:
            times.append(t)
    return sorted(times)


def plan_frames(
    events: Sequence[Event],
    maps: dict[int, MapInfo],
    offsets: Sequence[float],
    duration: float,
    background: int = 0,
    min_gap: float = 15.0,
    rng: random.Random | None = None,
    source_video: str = "",
) -> list[FramePlan]:
    """Decide every frame to extract and its manifest row, without touching the video."""
    plans: list[FramePlan] = []

    for ev in events:
        info = maps.get(ev.map, MapInfo(map=ev.map))
        lost_by = other_team(ev.team)
        for off in sorted(offsets):
            t = ev.seconds + off
            if not 0 <= t < duration:
                continue
            name = (
                f"{ev.event_id}_{ev.event_type}_{ev.team}_"
                f"{format_ts(ev.seconds)}_{offset_tag(off)}.png"
            )
            plans.append(
                FramePlan(
                    t,
                    f"map{ev.map}/{ev.event_type}/{name}",
                    {
                        "event_id": ev.event_id,
                        "sample_kind": "event",
                        "map": str(ev.map),
                        "match_id": info.match_id,
                        "layout": info.layout,
                        "event_type": ev.event_type,
                        "team": ev.team,
                        "lost_by": lost_by,
                        "api_team": API_TEAM[ev.team],
                        "team_name": info.team_name(ev.team),
                        "lost_by_name": info.team_name(lost_by),
                        "lane": ev.lane,
                        "lane_owner_view": lane_from_owner_view(
                            ev.lane, owner=lost_by, minimap_bottom=info.minimap_bottom
                        ),
                        "minimap_bottom": info.minimap_bottom,
                        "player": ev.player,
                        "event_seconds": f"{ev.seconds:.3f}",
                        "offset": f"{off:.1f}",
                        "frame_seconds": f"{t:.3f}",
                        "phase": phase_of(off),
                        "game_clock": format_clock(ev.game_clock + off)
                        if ev.game_clock is not None
                        else "",
                        "note": ev.note,
                        "source_video": source_video,
                    },
                )
            )

    if background > 0:
        rng = rng or random.Random(0)
        by_map: dict[int, list[float]] = {}
        for ev in events:
            by_map.setdefault(ev.map, []).append(ev.seconds)
        for map_no in sorted(by_map):
            times = by_map[map_no]
            info = maps.get(map_no, MapInfo(map=map_no))
            start = info.vod_start if info.vod_start is not None else min(times)
            end = info.vod_end if info.vod_end is not None else max(times)
            end = min(end, duration)
            for i, t in enumerate(
                sample_background(background, start, end, times, min_gap, rng), 1
            ):
                bg_id = f"m{map_no}_bg{i:03d}"
                plans.append(
                    FramePlan(
                        t,
                        f"map{map_no}/background/{bg_id}_none_{format_ts(t)}_p0.0.png",
                        {
                            "event_id": bg_id,
                            "sample_kind": "background",
                            "map": str(map_no),
                            "match_id": info.match_id,
                            "layout": info.layout,
                            "event_type": "none",
                            "team": "",
                            "lost_by": "",
                            "api_team": "",
                            "team_name": "",
                            "lost_by_name": "",
                            "lane": "",
                            "lane_owner_view": "",
                            "minimap_bottom": info.minimap_bottom,
                            "player": "",
                            "event_seconds": "",
                            "offset": "0.0",
                            "frame_seconds": f"{t:.3f}",
                            "phase": "",
                            "game_clock": "",
                            "note": "",
                            "source_video": source_video,
                        },
                    )
                )
    return plans


# --- video I/O ----------------------------------------------------------------


def video_duration(video: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def grab_frame(video: Path, seconds: float, dest: Path) -> None:
    # -ss before -i = fast keyframe seek, then exact decode to the timestamp.
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{seconds:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            str(dest),
        ],
        check=True,
    )


def write_manifest(path: Path, plans: Sequence[FramePlan]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for p in plans:
            writer.writerow({"path": p.path, **p.row})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("video", type=Path)
    ap.add_argument("events", type=Path, help="events CSV (see docs/labeling.md)")
    ap.add_argument(
        "--maps", type=Path, help="optional maps CSV with match ids and team names"
    )
    ap.add_argument("--out", type=Path, default=Path("screenshots"))
    ap.add_argument(
        "--window",
        type=float,
        nargs=2,
        default=[-2.0, 6.0],
        metavar=("START", "END"),
        help="seconds around each event (default: -2 6)",
    )
    ap.add_argument(
        "--fps",
        type=float,
        default=2.0,
        help="frames per second inside the window (default: 2 -> 17 frames)",
    )
    ap.add_argument(
        "--offsets",
        type=float,
        nargs="+",
        help="explicit offsets instead of --window/--fps, e.g. -1 0 1",
    )
    ap.add_argument(
        "--background",
        type=int,
        default=0,
        help="random no-event frames to add per map (default: 0)",
    )
    ap.add_argument(
        "--min-gap",
        type=float,
        default=15.0,
        help="background frames stay this many seconds from any event",
    )
    ap.add_argument(
        "--seed", type=int, default=0, help="random seed for background frames"
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="validate labels and write the manifest without extracting frames",
    )
    ap.add_argument(
        "--overwrite", action="store_true", help="re-extract frames that already exist"
    )
    args = ap.parse_args(argv)

    try:
        events = read_events(args.events)
        maps = read_maps(args.maps) if args.maps else {}
        offsets = args.offsets or window_offsets(
            args.window[0], args.window[1], fps=args.fps
        )
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    unknown = sorted({ev.map for ev in events} - set(maps)) if maps else []
    if unknown:
        print(f"warning: maps {unknown} have no row in {args.maps}", file=sys.stderr)

    # A dry run only checks labels, so it works without ffprobe or the video file.
    duration = math.inf if args.dry_run else video_duration(args.video)
    plans = plan_frames(
        events,
        maps,
        offsets,
        duration,
        background=args.background,
        min_gap=args.min_gap,
        rng=random.Random(args.seed),
        source_video=args.video.name,
    )

    extracted = skipped = 0
    if not args.dry_run:
        for i, p in enumerate(plans, 1):
            dest = args.out / p.path
            if dest.exists() and not args.overwrite:
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            grab_frame(args.video, p.seconds, dest)
            extracted += 1
            if i % 50 == 0:
                print(f"  {i}/{len(plans)} frames", file=sys.stderr)

    manifest = args.out / "manifest.csv"
    write_manifest(manifest, plans)
    n_bg = sum(p.row["sample_kind"] == "background" for p in plans)
    print(
        f"{len(events)} events, {len(plans) - n_bg} event frames, {n_bg} background frames; "
        f"extracted {extracted}, already existed {skipped}; manifest: {manifest}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

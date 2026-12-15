"""Tests for tools/extract_events.py (pure planning logic; ffmpeg is never called)."""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import extract_events as ee


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


EVENT_HEADER = [
    "map",
    "timestamp",
    "event_type",
    "team",
    "lane",
    "game_clock",
    "player",
    "note",
]


# --- existing helpers -------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [("754", 754.0), ("12:34", 754.0), ("1:02:05.5", 3725.5), (" 00:22:02 ", 1322.0)],
)
def test_parse_timestamp(text: str, expected: float) -> None:
    assert ee.parse_timestamp(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "1:2:3:4", "-5"])
def test_parse_timestamp_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError):
        ee.parse_timestamp(text)


def test_format_ts_and_offset_tag() -> None:
    assert ee.format_ts(1322.5) == "00h22m02.5s"
    assert ee.offset_tag(-1.5) == "m1.5"
    assert ee.offset_tag(0) == "p0.0"


# --- teams and lanes --------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("amber", "amber"),
        ("Team0", "amber"),
        ("LEFT", "amber"),
        ("orange", "amber"),
        ("Hidden King", "amber"),
        ("sapphire", "sapphire"),
        ("blue", "sapphire"),
        ("team1", "sapphire"),
        ("right", "sapphire"),
        ("archmother", "sapphire"),
    ],
)
def test_normalize_team_aliases(raw: str, expected: str) -> None:
    assert ee.normalize_team(raw) == expected


def test_normalize_team_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="team"):
        ee.normalize_team("purple")


def test_other_team_and_api_team() -> None:
    assert ee.other_team("amber") == "sapphire"
    assert ee.other_team("sapphire") == "amber"
    assert ee.API_TEAM["amber"] == "Team0"
    assert ee.API_TEAM["sapphire"] == "Team1"


# --- reading events ---------------------------------------------------------


def test_read_events_valid_rows(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "e.csv",
        EVENT_HEADER,
        [
            ["1", "00:31:57", "walker", "blue", "Left", "15:58", "Bischu", ""],
            ["1", "00:22:02", "first_blood", "amber", "", "6:13", "", ""],
        ],
    )
    events = ee.read_events(path)

    assert [e.event_id for e in events] == [
        "m1_e001",
        "m1_e002",
    ]  # numbered in time order
    fb, walker = events
    assert fb.event_type == "first_blood" and fb.seconds == 1322.0
    assert walker.team == "sapphire" and walker.lane == "left"
    assert walker.game_clock == 958.0 and walker.player == "Bischu"


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (["1", "00:10:00", "dragon", "amber", "", "", "", ""], "event_type"),
        (["1", "00:10:00", "kill", "", "", "", "", ""], "team"),
        (["1", "00:10:00", "guardian", "amber", "", "", "", ""], "lane"),
        (["1", "00:10:00", "shrine", "amber", "left", "", "", ""], "lane"),
        (["1", "00:10:00", "walker", "amber", "top", "", "", ""], "lane"),
        (["x", "00:10:00", "kill", "amber", "", "", "", ""], "map"),
    ],
)
def test_read_events_rejects_bad_rows_with_line_number(
    tmp_path: Path, row: list[str], message: str
) -> None:
    path = write_csv(tmp_path / "e.csv", EVENT_HEADER, [row])
    with pytest.raises(ValueError, match=rf"e\.csv:2: .*{message}"):
        ee.read_events(path)


def test_read_events_explains_old_format(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "old.csv",
        ["timestamp", "label", "note"],
        [["00:22:02", "first_blood", "map1"]],
    )
    with pytest.raises(ValueError, match="docs/labeling.md"):
        ee.read_events(path)


def test_read_maps(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "maps.csv",
        [
            "map",
            "match_id",
            "amber_name",
            "sapphire_name",
            "vod_start",
            "vod_end",
            "layout",
        ],
        [
            [
                "1",
                "152324662",
                "AUSKR",
                "Team Focus",
                "00:15:49",
                "00:59:10",
                "dlns_apac",
            ]
        ],
    )
    maps = ee.read_maps(path)
    m = maps[1]
    assert m.match_id == "152324662" and m.sapphire_name == "Team Focus"
    assert (m.vod_start, m.vod_end) == (949.0, 3550.0)


# --- frame windows ----------------------------------------------------------


def test_window_offsets_default_is_17_frames() -> None:
    offsets = ee.window_offsets(-2, 6, fps=2)
    assert len(offsets) == 17
    assert offsets[0] == -2.0 and offsets[-1] == 6.0 and 0.0 in offsets


def test_window_offsets_rejects_bad_args() -> None:
    with pytest.raises(ValueError):
        ee.window_offsets(3, 1, fps=2)
    with pytest.raises(ValueError):
        ee.window_offsets(-1, 1, fps=0)


@pytest.mark.parametrize(
    ("offset", "phase"), [(-0.5, "before"), (0.0, "at"), (2.0, "after")]
)
def test_phase(offset: float, phase: str) -> None:
    assert ee.phase_of(offset) == phase


# --- background sampling ----------------------------------------------------


def test_sample_background_keeps_gap_from_events() -> None:
    times = ee.sample_background(
        n=50,
        start=0,
        end=1000,
        event_times=[100, 500, 900],
        min_gap=30,
        rng=random.Random(1),
    )
    assert len(times) == 50
    assert times == sorted(times)
    assert all(0 <= t <= 1000 for t in times)
    assert all(abs(t - e) >= 30 for t in times for e in [100, 500, 900])


def test_sample_background_is_reproducible() -> None:
    a = ee.sample_background(5, 0, 1000, [500], 20, random.Random(7))
    b = ee.sample_background(5, 0, 1000, [500], 20, random.Random(7))
    assert a == b


def test_sample_background_returns_fewer_when_no_room() -> None:
    times = ee.sample_background(10, 0, 100, [50], min_gap=60, rng=random.Random(0))
    assert times == []


# --- planning frames ----------------------------------------------------------


def _events_and_maps(tmp_path: Path) -> tuple[list[ee.Event], dict[int, ee.MapInfo]]:
    events = ee.read_events(
        write_csv(
            tmp_path / "e.csv",
            EVENT_HEADER,
            [
                ["1", "00:31:57", "walker", "sapphire", "left", "15:58", "Bischu", ""],
            ],
        )
    )
    maps = ee.read_maps(
        write_csv(
            tmp_path / "maps.csv",
            [
                "map",
                "match_id",
                "amber_name",
                "sapphire_name",
                "vod_start",
                "vod_end",
                "layout",
            ],
            [
                [
                    "1",
                    "152324662",
                    "AUSKR",
                    "Team Focus",
                    "00:15:49",
                    "00:59:10",
                    "dlns_apac",
                ]
            ],
        )
    )
    return events, maps


def test_plan_event_frames_carry_full_metadata(tmp_path: Path) -> None:
    events, maps = _events_and_maps(tmp_path)
    plans = ee.plan_frames(events, maps, offsets=[-1.0, 0.0, 2.0], duration=10_000)

    assert len(plans) == 3
    after = plans[2]
    assert after.path == "map1/walker/m1_e001_walker_sapphire_00h31m57.0s_p2.0.png"
    row = after.row
    assert row["sample_kind"] == "event"
    assert row["team"] == "sapphire" and row["lost_by"] == "amber"
    assert row["api_team"] == "Team1"
    assert row["team_name"] == "Team Focus" and row["lost_by_name"] == "AUSKR"
    assert row["match_id"] == "152324662" and row["lane"] == "left"
    assert row["phase"] == "after" and row["frame_seconds"] == "1919.000"
    assert row["game_clock"] == "16:00"  # 15:58 + 2 s


def test_plan_skips_frames_outside_video(tmp_path: Path) -> None:
    events, maps = _events_and_maps(tmp_path)
    plans = ee.plan_frames(events, maps, offsets=[0.0, 5.0], duration=1920.0)
    assert [p.row["offset"] for p in plans] == ["0.0"]


def test_plan_background_frames(tmp_path: Path) -> None:
    events, maps = _events_and_maps(tmp_path)
    plans = ee.plan_frames(
        events,
        maps,
        offsets=[0.0],
        duration=10_000,
        background=4,
        min_gap=15,
        rng=random.Random(3),
    )
    bg = [p for p in plans if p.row["sample_kind"] == "background"]
    assert len(bg) == 4
    for p in bg:
        t = float(p.row["frame_seconds"])
        assert 949 <= t <= 3550 and abs(t - 1917) >= 15
        assert p.row["event_type"] == "none" and p.row["team"] == ""
        assert p.path.startswith("map1/background/m1_bg")


def test_plan_background_requires_some_range(tmp_path: Path) -> None:
    events, _ = _events_and_maps(tmp_path)
    # No maps file: the range falls back to the span of that map's events (a single
    # point here), so no background frame fits.
    plans = ee.plan_frames(
        events,
        {},
        offsets=[0.0],
        duration=10_000,
        background=3,
        min_gap=15,
        rng=random.Random(0),
    )
    assert all(p.row["sample_kind"] == "event" for p in plans)


# --- lanes: fixed minimap vs each team's own point of view -------------------


@pytest.mark.parametrize(
    ("lane", "owner", "bottom", "expected"),
    [
        # Owner's base at the bottom of the minimap: its left is screen-left.
        ("left", "amber", "amber", "left"),
        ("right", "amber", "amber", "right"),
        # Owner's base at the top: it looks down the map, so left and right flip.
        ("left", "sapphire", "amber", "right"),
        ("right", "sapphire", "amber", "left"),
        ("center", "sapphire", "amber", "center"),
        # Broadcast with the map flipped (sapphire at the bottom).
        ("left", "sapphire", "sapphire", "left"),
        ("left", "amber", "sapphire", "right"),
        ("", "amber", "amber", ""),
    ],
)
def test_lane_from_owner_view(
    lane: str, owner: str, bottom: str, expected: str
) -> None:
    assert ee.lane_from_owner_view(lane, owner=owner, minimap_bottom=bottom) == expected


def test_read_maps_minimap_bottom_defaults_to_amber(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "maps.csv", ["map", "minimap_bottom"], [["1", ""], ["2", "blue"]]
    )
    maps = ee.read_maps(path)
    assert maps[1].minimap_bottom == "amber"
    assert maps[2].minimap_bottom == "sapphire"


def test_plan_records_screen_lane_and_owner_view(tmp_path: Path) -> None:
    # Amber destroys sapphire's walker on the left of the minimap (amber at the bottom).
    # From sapphire's own base that is its right lane.
    events = ee.read_events(
        write_csv(
            tmp_path / "e.csv",
            EVENT_HEADER,
            [["1", "00:31:57", "walker", "amber", "left", "", "", ""]],
        )
    )
    plans = ee.plan_frames(events, {}, offsets=[0.0], duration=10_000)
    row = plans[0].row
    assert row["lane"] == "left"
    assert row["lost_by"] == "sapphire"
    assert row["lane_owner_view"] == "right"
    assert row["minimap_bottom"] == "amber"

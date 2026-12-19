"""Tests of src/dlns/drafts.py: SLMN records + our match heroes -> draft rows and a report."""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

from dlns.drafts import (
    DraftReport,
    DraftRow,
    SkipReason,
    SlmnRecords,
    assemble_drafts,
    write_drafts_csv,
)

FIXTURES = Path(__file__).parent / "fixtures" / "slmn"

SIDES = {
    152324662: {
        "amber": frozenset({10, 16, 19, 25, 72, 85}),
        "sapphire": frozenset({14, 31, 50, 52, 65, 67}),
    },
    152343093: {
        "amber": frozenset({17, 19, 31, 65, 67, 80}),
        "sapphire": frozenset({1, 6, 10, 16, 25, 88}),
    },
    38787362: {
        "amber": frozenset({2, 6, 27, 31, 35, 58}),
        "sapphire": frozenset({1, 4, 10, 12, 25, 52}),
    },
}
COUNTED = frozenset(SIDES)


def _load(name: str) -> dict[str, dict]:
    records = json.loads((FIXTURES / name).read_text())
    return {r["id"]: r for r in records}


def records() -> SlmnRecords:
    return SlmnRecords(
        matches=_load("matches.json"), games=_load("maps.json"), heroes=_load("heroes.json")
    )


def run(recs: SlmnRecords) -> tuple[list[DraftRow], DraftReport]:
    return assemble_drafts(recs, SIDES, COUNTED)


def rows_of(rows: list[DraftRow], match_id: int) -> list[DraftRow]:
    return sorted((r for r in rows if r.match_id == match_id), key=lambda r: r.order or 0)


def test_ordered_16_step_draft() -> None:
    rows, report = run(records())
    game = rows_of(rows, 152324662)
    assert len(game) == 16
    assert [r.order for r in game] == list(range(1, 17))
    # Team 1 of this game played the picks of our sapphire side; step 1 is its first ban.
    assert game[0] == DraftRow(152324662, 1, "sapphire", "ban", 90)
    assert game[1] == DraftRow(152324662, 2, "amber", "ban", 92)
    assert game[2] == DraftRow(152324662, 3, "sapphire", "pick", 14)
    assert game[3] == DraftRow(152324662, 4, "amber", "pick", 10)
    assert 152324662 in report.written


def test_flip_swaps_first_team() -> None:
    recs = records()
    recs.games["recGame1"]["flip_pick_ban_order"] = True
    game = rows_of(run(recs)[0], 152324662)
    assert len(game) == 16
    # Step 1 now belongs to SLMN team 2 (our amber side), first ban of team_2_bans.
    assert game[0] == DraftRow(152324662, 1, "amber", "ban", 92)
    assert game[1] == DraftRow(152324662, 2, "sapphire", "ban", 90)


def test_18_step_three_bans() -> None:
    game = rows_of(run(records())[0], 38787362)
    assert len(game) == 18
    assert [r.order for r in game] == list(range(1, 19))
    for side in ("amber", "sapphire"):
        assert sum(r.side == side and r.kind == "ban" for r in game) == 3
        assert sum(r.side == side and r.kind == "pick" for r in game) == 6
    assert game[16] == DraftRow(38787362, 17, "amber", "ban", 92)


def test_unordered_when_no_ordered_heroes() -> None:
    game = rows_of(run(records())[0], 152343093)
    assert len(game) == 16
    assert all(r.order is None for r in game)
    assert sum(r.kind == "ban" for r in game) == 4
    assert sum(r.kind == "pick" for r in game) == 12


def test_unordered_when_only_one_team_has_ordered_heroes() -> None:
    recs = records()
    del recs.games["recGame1"]["team_2_ordered_heroes"]
    game = rows_of(run(recs)[0], 152324662)
    assert len(game) == 16
    assert all(r.order is None for r in game)


def test_unordered_when_step_counts_disagree_with_bans() -> None:
    recs = records()
    recs.matches["recMatch1"]["pick_ban_order"] = "ban1,pick1,pick2,ban2"
    game = rows_of(run(recs)[0], 152324662)
    assert len(game) == 16
    assert all(r.order is None for r in game)


def test_picks_mismatch_skipped() -> None:
    recs = records()
    recs.games["recGame1"]["team_1_picks"][0] = "recHero090"
    recs.games["recGame1"]["team_1_ordered_heroes"][0] = "recHero090"
    rows, report = run(recs)
    assert rows_of(rows, 152324662) == []
    assert ("152324662", SkipReason.PICKS_MISMATCH) in report.skipped
    assert 152324662 not in report.written


def test_11_picks_skipped() -> None:
    recs = records()
    recs.games["recGame2"]["team_2_picks"].pop()
    rows, report = run(recs)
    assert rows_of(rows, 152343093) == []
    assert ("152343093", SkipReason.PICKS_MISMATCH) in report.skipped


def test_unequal_bans_skipped_and_no_bans_is_no_draft() -> None:
    recs = records()
    recs.games["recGame1"]["team_1_bans"].append("recHero095")
    recs.games["recGame2"]["team_1_bans"] = []
    recs.games["recGame2"]["team_2_bans"] = []
    rows, report = run(recs)
    assert ("152324662", SkipReason.BAN_SHAPE) in report.skipped
    assert ("152343093", SkipReason.NO_DRAFT) in report.skipped
    assert rows_of(rows, 152324662) == []
    assert rows_of(rows, 152343093) == []


def test_four_bans_is_ban_shape() -> None:
    recs = records()
    for key in ("team_1_bans", "team_2_bans"):
        recs.games["recGame1"][key] = ["recHero090", "recHero091", "recHero092", "recHero093"]
    assert ("152324662", SkipReason.BAN_SHAPE) in run(recs)[1].skipped


def test_hero_banned_and_picked_is_ban_shape() -> None:
    recs = records()
    recs.games["recGame1"]["team_1_bans"][0] = recs.games["recGame1"]["team_2_picks"][0]
    assert ("152324662", SkipReason.BAN_SHAPE) in run(recs)[1].skipped


def test_hero_banned_by_both_teams_is_ban_shape() -> None:
    recs = records()
    recs.games["recGame1"]["team_2_bans"][0] = recs.games["recGame1"]["team_1_bans"][0]
    assert ("152324662", SkipReason.BAN_SHAPE) in run(recs)[1].skipped


def test_unknown_hero_skipped() -> None:
    recs = records()
    del recs.heroes["recHero090"]
    assert ("152324662", SkipReason.UNKNOWN_HERO) in run(recs)[1].skipped


def test_not_archived_skipped() -> None:
    rows, report = assemble_drafts(
        records(), {k: v for k, v in SIDES.items() if k != 38787362}, COUNTED
    )
    assert ("38787362", SkipReason.NOT_ARCHIVED) in report.skipped
    assert rows_of(rows, 38787362) == []


def test_not_in_registry_and_duplicate_code() -> None:
    recs = records()
    rows, report = assemble_drafts(recs, SIDES, COUNTED - {152343093})
    assert ("152343093", SkipReason.NOT_IN_REGISTRY) in report.skipped
    assert rows_of(rows, 152343093) == []

    dup = copy.deepcopy(recs)
    clone = copy.deepcopy(dup.games["recGame1"])
    clone["id"] = "recGame1b"
    dup.games["recGame1b"] = clone
    rows, report = run(dup)
    assert report.skipped.count(("152324662", SkipReason.DUPLICATE_CODE)) == 2
    assert rows_of(rows, 152324662) == []
    assert 152324662 not in report.written


def test_written_lists_every_drafted_game() -> None:
    _, report = run(records())
    assert sorted(report.written) == [38787362, 152324662, 152343093]
    assert report.skipped == []


def test_csv_roundtrip_sorted(tmp_path: Path) -> None:
    rows = [
        DraftRow(20, None, "sapphire", "pick", 5),
        DraftRow(20, None, "amber", "ban", 9),
        DraftRow(10, 2, "amber", "pick", 3),
        DraftRow(10, 1, "sapphire", "ban", 4),
        DraftRow(20, None, "amber", "ban", 7),
    ]
    path = tmp_path / "drafts.csv"
    write_drafts_csv(path, rows)
    lines = path.read_text().splitlines()
    assert lines[0] == "match_id,order,side,kind,hero_id"
    assert lines[1:] == [
        "10,1,sapphire,ban,4",
        "10,2,amber,pick,3",
        "20,,amber,ban,7",
        "20,,amber,ban,9",
        "20,,sapphire,pick,5",
    ]
    assert len(list(csv.DictReader(path.open()))) == 5

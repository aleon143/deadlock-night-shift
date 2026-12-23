import copy
import gzip
import json
from datetime import date

import httpx
import pytest

from dlns_live.acquire.client import PoliteClient
from dlns_live.acquire.highrank import (
    STRATA,
    HighRankDownloader,
    iter_matches,
    project_match,
    scrub,
    validate_match,
    write_manifest,
)

DAY = date(2026, 12, 1)


def bulk_match(match_id: int, badge: int = 112, hour: int = 5) -> dict:
    players = []
    for slot in range(1, 13):
        players.append(
            {
                "account_id": 1000 + slot,
                "player_slot": slot,
                "team": "Team0" if slot <= 6 else "Team1",
                "stats": [
                    {"time_stamp_s": 180, "net_worth": 1500 + slot},
                    {"time_stamp_s": 360, "net_worth": 3500 + slot},
                    {"time_stamp_s": 400, "net_worth": 4000 + slot},
                ],
                "death_details": [],
            }
        )
    return {
        "match_id": match_id,
        "start_time": f"2026-12-01 {hour:02d}:00:00",
        "winning_team": "Team1",
        "duration_s": 400,
        "match_outcome": "TeamWin",
        "match_mode": "Ranked",
        "game_mode": "Normal",
        "average_badge": badge,
        "not_scored": False,
        "players": players,
        "objectives": [
            {"team": "Team0", "team_objective": "Core", "destroyed_time_s": 400},
        ],
        "mid_boss": [],
    }


def test_validate_accepts_complete_eternus_match():
    assert validate_match(bulk_match(1), STRATA["eternus"], DAY) is None


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda m: m.update(average_badge=105), "badge_out_of_stratum"),
        (lambda m: m.update(average_badge=None), "badge_unknown"),
        (lambda m: m.update(match_mode="Unranked"), "not_ranked"),
        (lambda m: m.update(game_mode="StreetBrawl"), "not_normal_mode"),
        (lambda m: m.update(winning_team=None), "no_winner"),
        (lambda m: m.update(not_scored=True), "not_scored"),
        (lambda m: m.update(start_time="2026-12-02 00:00:00"), "outside_day_window"),
        (lambda m: m["players"].pop(), "not_12_players"),
        (lambda m: m["players"][0].update(team="Team1"), "not_6v6"),
        (lambda m: m["players"][3].update(stats=[]), "missing_stats"),
        (lambda m: m["players"][3]["stats"].pop(), "misaligned_stats"),
        (lambda m: m.update(objectives=[]), "missing_objectives"),
    ],
)
def test_validate_rejects_ineligible_or_incomplete(mutate, reason):
    match = copy.deepcopy(bulk_match(1))
    mutate(match)
    assert validate_match(match, STRATA["eternus"], DAY) == reason


def make_downloader(tmp_path, pages, calls):
    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        assert params["min_average_badge"] == "110"
        assert params["match_mode"] == "ranked"
        cursor = int(params["min_match_id"])
        rows = [m for m in pages if m["match_id"] >= cursor][: int(params["limit"])]
        if not rows:
            return httpx.Response(404, json={"error": "No matches found"})
        return httpx.Response(200, text="\n".join(json.dumps(m) for m in rows))

    client = PoliteClient(
        transport=httpx.MockTransport(handler), min_interval_s=0.0, sleep=lambda s: None
    )
    return HighRankDownloader(
        client, STRATA["eternus"], root=tmp_path, page_size=2, log=lambda m: None
    )


def test_download_pages_validates_dedupes_and_resumes(tmp_path):
    served = [
        bulk_match(10),
        bulk_match(11),
        bulk_match(12, badge=95),
        bulk_match(13),
        bulk_match(14),
    ]
    calls: list = []
    downloader = make_downloader(tmp_path, served, calls)
    record = downloader.download_day(DAY)
    assert record["matches"] == 4
    assert record["rejected"] == {"badge_out_of_stratum": 1}
    assert [m["match_id"] for m in iter_matches(downloader.root)] == [10, 11, 13, 14]
    assert not (downloader.root / "pages" / "2026-12-01").exists()

    # A second run (new process) makes no request and keeps the same bytes.
    n_calls = len(calls)
    again = make_downloader(tmp_path, served, calls)
    assert again.download_day(DAY)["sha256"] == record["sha256"]
    assert len(calls) == n_calls


def test_interrupted_day_resumes_from_cached_pages(tmp_path):
    served = [bulk_match(i) for i in range(10, 15)]
    calls: list = []
    downloader = make_downloader(tmp_path, served, calls)
    downloader._fetch_page(DAY, 0)  # first page fetched, then the process "dies"
    assert len(calls) == 1
    resumed = make_downloader(tmp_path, served, calls)
    record = resumed.download_day(DAY)
    assert record["matches"] == 5
    assert [c["min_match_id"] for c in calls] == ["0", "12", "14"]


def test_empty_day_and_manifest(tmp_path):
    calls: list = []
    downloader = make_downloader(tmp_path, [bulk_match(10)], calls)
    downloader.run(DAY, days=1, max_matches=100)
    manifest = write_manifest(downloader.root)
    assert manifest["matches"] == 1
    assert manifest["files"][0]["sha256"] == downloader.state["days"]["2026-12-01"]["sha256"]
    with gzip.open(downloader.root / "days" / "2026-12-01.ndjson.gz", "rt") as fh:
        assert json.loads(fh.readline())["match_id"] == 10
    empty = make_downloader(tmp_path / "other", [], calls)
    assert empty.download_day(DAY)["matches"] == 0


def gz_text(path) -> str:
    with gzip.open(path, "rt") as fh:
        return fh.read()


def with_identity(match: dict) -> dict:
    """An API row carrying things that must never reach the disk."""
    match = copy.deepcopy(match)
    match["banned_hero_ids"] = [1, 2]
    for player in match["players"]:
        player["account_id"] = 76561198000000000 + player["player_slot"]
        player["personaname"] = "SomePlayerName"
        player["countrycode"] = "XX"
        player["realname"] = "Real Name"
        player["stats"][0]["player_damage"] = 123
        player["death_details"].append(
            {
                "game_time_s": 50,
                "death_duration_s": 5,
                "killer_player_slot": 3,
                "death_pos": [1, 2, 3],
            }
        )
    return match


FORBIDDEN = ("account_id", "personaname", "SomePlayerName", "countrycode", "realname", "Real Name")


def test_projection_keeps_model_fields_and_drops_identity():
    projected = project_match(with_identity(bulk_match(7)))
    text = json.dumps(projected)
    assert not any(word in text for word in FORBIDDEN)
    assert "death_pos" not in text and "player_damage" not in text and "banned" not in text
    assert validate_match(projected, STRATA["eternus"], DAY) is None
    assert projected["players"][0]["stats"][0] == {"time_stamp_s": 180, "net_worth": 1501}
    assert projected["players"][0]["death_details"] == [{"game_time_s": 50, "death_duration_s": 5}]
    assert project_match(projected) == projected


def test_neither_page_cache_nor_day_files_store_identity(tmp_path):
    """Review r1 #5: both disk writes go through the allowlist."""
    served = [with_identity(bulk_match(i)) for i in range(10, 15)]
    downloader = make_downloader(tmp_path, served, [])
    downloader._fetch_page(DAY, 0)
    pages = list((downloader.root / "pages").rglob("*.ndjson.gz"))
    assert pages
    downloader.download_day(DAY)
    for path in [*pages, downloader.root / "days" / "2026-12-01.ndjson.gz"]:
        if path.exists():
            text = gz_text(path)
            assert not any(word in text for word in FORBIDDEN), path
    assert len(list(iter_matches(downloader.root))) == 5


def test_scrub_removes_identity_from_an_old_corpus_and_refreshes_hashes(tmp_path):
    downloader = make_downloader(tmp_path, [bulk_match(10), bulk_match(11)], [])
    downloader.run(DAY, days=1, max_matches=100)
    day_path = downloader.root / "days" / "2026-12-01.ndjson.gz"
    old = [with_identity(m) for m in iter_matches(downloader.root)]
    day_path.write_bytes(gzip.compress("".join(json.dumps(m) + "\n" for m in old).encode()))
    assert "account_id" in gz_text(day_path)
    assert scrub(downloader.root) == {"files": 1, "matches": 2}
    assert not any(word in gz_text(day_path) for word in FORBIDDEN)
    manifest = json.loads((downloader.root / "manifest.json").read_text())
    state = json.loads((downloader.root / "state.json").read_text())
    assert manifest["files"][0]["sha256"] == state["days"]["2026-12-01"]["sha256"]
    assert "account_id" not in manifest["stored_fields"]["player"]
    first = manifest["files"][0]["sha256"]
    scrub(downloader.root)
    assert (
        json.loads((downloader.root / "manifest.json").read_text())["files"][0]["sha256"] == first
    )


def test_resume_with_another_page_size_does_not_reuse_cached_pages(tmp_path):
    """Review r1 #13: a page cached with page_size=2 must not end a page_size=3 run early."""
    served = [bulk_match(i) for i in range(10, 15)]
    calls: list = []
    make_downloader(tmp_path, served, calls)._fetch_page(DAY, 0)  # page_size=2 page cached
    resumed = make_downloader(tmp_path, served, calls)
    resumed.page_size = 3
    assert resumed.download_day(DAY)["matches"] == 5


def test_page_size_one_pages_through_every_match(tmp_path):
    """Review r1 #13: an id equal to the inclusive cursor is a valid advance."""
    served = [bulk_match(i) for i in range(10, 15)]
    downloader = make_downloader(tmp_path, served, [])
    downloader.page_size = 1
    assert downloader.download_day(DAY)["matches"] == 5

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

"""The sync job end to end: fake API, temporary registry and archive, controlled clock."""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from ingest_helpers import NO_SIDES_MATCH, FakeApi, fixture_payload, modified_payload, week

from dlns.ingest.archive import Archive
from dlns.ingest.cli import main
from dlns.ingest.sync import (
    InvalidRegistryError,
    Mode,
    ResetRefusedError,
    Result,
    SyncReport,
    reset_games,
    run_sync,
)

MISSING = "ns-week-01-na-finals-g2"
MISSING_MATCH = 38788265
ALL_MATCHES = [38787362, MISSING_MATCH, NO_SIDES_MATCH, 152324662, 152343093]


def sync(
    registry_dir: Path,
    archive: Archive,
    api: FakeApi,
    now: datetime,
    mode: Mode = Mode.SYNC,
) -> SyncReport:
    with api.client() as client:
        return run_sync(registry_dir, archive, client, now, mode)


def rows(registry_dir: Path, filename: str) -> dict[str, dict[str, str]]:
    with (registry_dir / filename).open(newline="", encoding="utf-8") as handle:
        return {row["game_key"]: row for row in csv.DictReader(handle)}


def statuses(registry_dir: Path) -> dict[str, str]:
    return {key: row["status"] for key, row in rows(registry_dir, "games.csv").items()}


def test_first_sync_fetches_archives_and_enriches(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    report = sync(registry_dir, archive, api, week(0))

    assert sorted(api.requests) == sorted(ALL_MATCHES)
    assert report.api_fetches == 5
    assert statuses(registry_dir) == {
        "ns-week-01-na-finals-g1": "eligible",
        MISSING: "pending_api",
        "open-1-m85619599": "eligible_no_sides",
        "shift06-apac-finals-g1": "eligible",
        "shift06-apac-finals-g2": "eligible",
    }
    assert all(archive.has(m) for m in ALL_MATCHES if m != MISSING_MATCH)
    assert not archive.has(MISSING_MATCH)
    assert archive.read(152324662) == fixture_payload(152324662)

    state = rows(registry_dir, "fetch_state.csv")
    assert set(state) == set(statuses(registry_dir))
    assert state[MISSING] == {
        "game_key": MISSING,
        "attempts": "1",
        "consecutive_failed_weeks": "1",
        "last_attempt_week": "2026-W51",
        "next_retry_utc": "2026-12-21T00:00:00Z",
        "last_error": "not served by the API (HTTP 404: Match salts not found)",
    }
    assert state["shift06-apac-finals-g1"]["last_error"] == ""
    assert [g.game_key for g in report.of(Result.FAILED)] == [MISSING]
    assert report.side_flags == ()


def test_second_sync_in_the_same_week_makes_no_calls(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    sync(registry_dir, archive, api, week(0))
    games_before = (registry_dir / "games.csv").read_bytes()
    state_before = (registry_dir / "fetch_state.csv").read_bytes()
    api.requests.clear()

    report = sync(registry_dir, archive, api, week(0).replace(hour=23))

    assert api.requests == []
    assert report.games == ()
    assert (registry_dir / "games.csv").read_bytes() == games_before
    assert (registry_dir / "fetch_state.csv").read_bytes() == state_before
    assert "Nothing was due." in report.to_markdown()


def test_next_week_retries_only_the_pending_game(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    sync(registry_dir, archive, api, week(0))
    api.requests.clear()
    sync(registry_dir, archive, api, week(1))
    assert api.requests == [MISSING_MATCH]


def test_four_failed_weeks_make_a_game_unavailable(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    for n in range(3):
        sync(registry_dir, archive, api, week(n))
        assert statuses(registry_dir)[MISSING] == "pending_api"
    report = sync(registry_dir, archive, api, week(3))

    assert statuses(registry_dir)[MISSING] == "unavailable"
    state = rows(registry_dir, "fetch_state.csv")[MISSING]
    assert state["consecutive_failed_weeks"] == "4"
    assert state["next_retry_utc"] == ""
    assert state["last_error"].startswith("not served by the API")
    assert "(now unavailable)" in report.to_markdown()

    api.requests.clear()
    sync(registry_dir, archive, api, week(4))
    assert api.requests == []


def test_recovery_in_week_three(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    served = modified_payload(38787362, lambda info: info.update(match_id=MISSING_MATCH))
    sync(registry_dir, archive, api, week(0))
    sync(registry_dir, archive, api, week(1))
    api.payloads[MISSING_MATCH] = served

    report = sync(registry_dir, archive, api, week(2))

    assert statuses(registry_dir)[MISSING] == "eligible"
    state = rows(registry_dir, "fetch_state.csv")[MISSING]
    assert (state["attempts"], state["consecutive_failed_weeks"], state["last_error"]) == (
        "3",
        "0",
        "",
    )
    assert [g.game_key for g in report.of(Result.ACCEPTED)] == [MISSING]


def test_new_only_skips_games_attempted_before(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    sync(registry_dir, archive, api, week(0))
    with (registry_dir / "games.csv").open("a", encoding="utf-8") as handle:
        handle.write(
            "open-1-m85629356,open-1,,,85629356,,,pending_api,dlns_repo,"
            "matches.json#/series/1/weeks/0/games/9,,,\n"
        )
    api.requests.clear()

    report = sync(registry_dir, archive, api, week(1), Mode.NEW_ONLY)

    assert api.requests == [85629356]
    assert [g.game_key for g in report.games] == ["open-1-m85629356"]
    assert rows(registry_dir, "fetch_state.csv")[MISSING]["attempts"] == "1"

    api.requests.clear()
    sync(registry_dir, archive, api, week(1))
    assert api.requests == [MISSING_MATCH]


def test_archived_matches_are_not_fetched_again(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    for match_id in api.payloads:
        archive.write(match_id, api.payloads[match_id])

    report = sync(registry_dir, archive, api, week(0))

    assert api.requests == [MISSING_MATCH]
    assert statuses(registry_dir)["shift06-apac-finals-g1"] == "eligible"
    accepted = report.of(Result.ACCEPTED)
    assert accepted
    assert not any(g.from_api for g in accepted)


def test_rejected_game_keeps_its_reason(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    api.payloads[38787362] = modified_payload(38787362, lambda info: info.update(match_mode=1))

    report = sync(registry_dir, archive, api, week(0))

    row = rows(registry_dir, "games.csv")["ns-week-01-na-finals-g1"]
    assert row["status"] == "rejected"
    assert row["note"] == ("rejected: not a Normal private lobby: match mode is Unranked (1)")
    assert [g.game_key for g in report.of(Result.REJECTED)] == ["ns-week-01-na-finals-g1"]
    assert archive.has(38787362)


def test_malformed_lineup_is_rejected_and_the_rest_of_the_batch_goes_on(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    """Regression: a duplicated hero passed enrichment and later stopped every build."""

    def duplicate_hero(info: dict[str, Any]) -> None:
        info["players"][1]["hero_id"] = info["players"][0]["hero_id"]

    api.payloads[152324662] = modified_payload(152324662, duplicate_hero)

    sync(registry_dir, archive, api, week(0))

    row = rows(registry_dir, "games.csv")["shift06-apac-finals-g1"]
    assert row["status"] == "rejected"
    assert row["note"].startswith("rejected: unusable lineup: duplicate hero id ")
    assert statuses(registry_dir)["shift06-apac-finals-g2"] == "eligible"


def test_rejection_reason_is_appended_to_an_existing_note(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    api.payloads[NO_SIDES_MATCH] = modified_payload(
        38787362, lambda info: info.update(match_id=NO_SIDES_MATCH, game_mode=4)
    )
    sync(registry_dir, archive, api, week(0))
    note = rows(registry_dir, "games.csv")["open-1-m85619599"]["note"]
    assert note.startswith("flat record: Qualifier R1 match-3; rejected: ")


def test_one_bad_game_does_not_block_the_batch(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    api.payloads[38787362] = b'{"match_info": {"match_id": "not a number"}}'
    api.payloads[152324662] = b"<html>maintenance</html>"
    api.statuses[152343093] = 503

    report = sync(registry_dir, archive, api, week(0))

    failed = {g.game_key: g.detail for g in report.of(Result.FAILED)}
    assert set(failed) == {
        "ns-week-01-na-finals-g1",
        MISSING,
        "shift06-apac-finals-g1",
        "shift06-apac-finals-g2",
    }
    assert (failed["ns-week-01-na-finals-g1"] or "").startswith(
        "archived payload does not match the model"
    )
    assert archive.has(38787362), "a JSON payload is kept for re-reading after a model fix"
    assert failed["shift06-apac-finals-g1"] == (
        "the API served a body that is not JSON (not archived)"
    )
    assert not archive.has(152324662)
    assert failed["shift06-apac-finals-g2"] == "HTTP 503 after 2 attempt(s)"
    assert statuses(registry_dir)["open-1-m85619599"] == "eligible_no_sides"
    assert statuses(registry_dir)["ns-week-01-na-finals-g1"] == "pending_api"


def test_swapped_sides_are_flagged_and_not_changed(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    path = registry_dir / "games.csv"
    text = path.read_text(encoding="utf-8")
    original = (
        "shift06-apac-finals-g2,shift06-apac,shift06-apac-finals,2,152343093,auskr,team-focus"
    )
    path.write_text(
        text.replace(original, original.replace("auskr,team-focus", "team-focus,auskr"))
    )

    report = sync(registry_dir, archive, api, week(0))

    assert [(f.game_key, f.match_id) for f in report.side_flags] == [
        ("shift06-apac-finals-g2", 152343093)
    ]
    row = rows(registry_dir, "games.csv")["shift06-apac-finals-g2"]
    assert (row["status"], row["amber_team"]) == ("eligible", "team-focus")
    assert "Side flags" in report.to_markdown()


def test_invalid_registry_is_refused_untouched(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    with (registry_dir / "games.csv").open("a", encoding="utf-8") as handle:
        handle.write("broken-g1,nowhere,,,,,,not-a-status,manual,,,,\n")
    before = (registry_dir / "games.csv").read_bytes()
    with pytest.raises(InvalidRegistryError):
        sync(registry_dir, archive, api, week(0))
    assert (registry_dir / "games.csv").read_bytes() == before
    assert api.requests == []


def test_summary_json(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    summary = sync(registry_dir, archive, api, week(0)).to_json()
    assert summary["mode"] == "sync"
    assert summary["iso_week"] == "2026-W51"
    assert (summary["attempted"], summary["api_fetches"]) == (5, 5)
    assert len(summary["accepted"]) == 4
    assert summary["rejected"] == []
    assert summary["failed"] == [
        {
            "game_key": MISSING,
            "match_id": MISSING_MATCH,
            "status": "pending_api",
            "from_api": True,
            "error": "not served by the API (HTTP 404: Match salts not found)",
        }
    ]
    assert summary["side_flags"] == []
    json.dumps(summary)


def test_summary_markdown(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    markdown = sync(registry_dir, archive, api, week(0)).to_markdown()
    assert markdown.startswith("## Ingest `sync` (2026-W51)\n")
    assert "| 5 | 5 | 4 | 0 | 1 | 0 |" in markdown
    assert f"| `{MISSING}` | {MISSING_MATCH} | not served by the API" in markdown


def make_unavailable(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    for n in range(4):
        sync(registry_dir, archive, api, week(n))


def test_reset_puts_an_unavailable_game_back(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    make_unavailable(registry_dir, archive, api)

    assert reset_games(registry_dir, [MISSING]) == [MISSING]

    assert statuses(registry_dir)[MISSING] == "pending_api"
    state = rows(registry_dir, "fetch_state.csv")[MISSING]
    assert (state["attempts"], state["consecutive_failed_weeks"]) == ("4", "0")
    assert state["last_attempt_week"] == ""
    api.requests.clear()
    sync(registry_dir, archive, api, week(4))
    assert api.requests == [MISSING_MATCH]


def test_reset_refuses_a_game_that_is_not_unavailable(registry_dir: Path) -> None:
    before = (registry_dir / "games.csv").read_bytes()
    with pytest.raises(ResetRefusedError, match="pending_api"):
        reset_games(registry_dir, [MISSING])
    with pytest.raises(ResetRefusedError, match=r"not in games\.csv"):
        reset_games(registry_dir, ["no-such-game-g1"])
    assert (registry_dir / "games.csv").read_bytes() == before


def test_cli_sync_with_nothing_due_makes_no_network_call(
    registry_dir: Path, archive: Archive, api: FakeApi, tmp_path: Path
) -> None:
    """Everything already attempted this week: the real client is built but never used."""
    make_unavailable(registry_dir, archive, api)
    summary_json, step_summary = tmp_path / "summary.json", tmp_path / "step.md"
    step_summary.write_text("earlier step\n", encoding="utf-8")
    argv = ["--registry", str(registry_dir), "sync", "--archive", str(archive.root)]
    argv += ["--json", str(summary_json), "--step-summary", str(step_summary)]

    assert main(argv) == 0

    summary: dict[str, Any] = json.loads(summary_json.read_text(encoding="utf-8"))
    assert summary["attempted"] == 0
    assert step_summary.read_text(encoding="utf-8").startswith("earlier step\n## Ingest")


def test_cli_reset_and_its_refusal(
    registry_dir: Path, archive: Archive, api: FakeApi, capsys: pytest.CaptureFixture[str]
) -> None:
    make_unavailable(registry_dir, archive, api)
    assert main(["--registry", str(registry_dir), "reset", MISSING]) == 0
    assert f"{MISSING}: reset to pending_api" in capsys.readouterr().out
    assert main(["--registry", str(registry_dir), "reset", MISSING]) == 2
    assert "only unavailable games" in capsys.readouterr().err


def test_cli_reports_an_invalid_registry(
    registry_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (registry_dir / "events.csv").unlink()
    assert main(["--registry", str(registry_dir), "reset", MISSING]) == 2
    assert "structural error" in capsys.readouterr().err

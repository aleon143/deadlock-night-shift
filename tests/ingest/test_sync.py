"""The sync job end to end: fake API, temporary registry and archive, controlled clock."""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from ingest_helpers import NO_SIDES_MATCH, FakeApi, fixture_payload, modified_payload, week

from dlns.api.client import MatchClient, RetryPolicy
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
    assert summary["deferred"] == []
    json.dumps(summary)


def test_summary_markdown(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    markdown = sync(registry_dir, archive, api, week(0)).to_markdown()
    assert markdown.startswith("## Ingest `sync` (2026-W51)\n")
    assert "| 5 | 5 | 4 | 0 | 1 | 0 | 0 |" in markdown
    assert f"| `{MISSING}` | {MISSING_MATCH} | not served by the API" in markdown


class CooldownApi:
    """The fake API, except that ``limited`` answers 429 with ``Retry-After: seconds``.

    The client runs on a fake clock that only moves when it sleeps, so waits are visible.
    """

    def __init__(self, api: FakeApi, limited: int, seconds: int) -> None:
        self.api, self.limited, self.seconds = api, limited, seconds
        self.now = 0.0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == f"/v1/matches/{self.limited}/metadata":
            self.api.requests.append(self.limited)
            return httpx.Response(429, headers={"Retry-After": str(self.seconds)})
        return self.api(request)

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def client(self, retry: RetryPolicy) -> MatchClient:
        return MatchClient(
            transport=httpx.MockTransport(self),
            retry=retry,
            clock=lambda: self.now,
            sleep=self.sleep,
        )


LATER = ["open-1-m85619599", "shift06-apac-finals-g1"]
"""The unarchived games after ``MISSING`` in registry order (g2 is archived in these tests)."""


def test_long_cooldown_defers_the_remaining_games(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    archive.write(152343093, api.payloads[152343093])
    cooldown = CooldownApi(api, MISSING_MATCH, 3600)
    with cooldown.client(RetryPolicy(max_attempts=2)) as client:
        report = run_sync(registry_dir, archive, client, week(0), Mode.SYNC)

    assert api.requests == [38787362, MISSING_MATCH], "nothing sent after the 429"
    assert [d.game_key for d in report.deferred] == [MISSING, *LATER]
    assert report.deferred[0].reason == (
        "HTTP 429 with Retry-After 3600 s: over the 60 s limit per wait"
    )
    assert [g.game_key for g in report.games] == [
        "ns-week-01-na-finals-g1",
        "shift06-apac-finals-g2",
    ], "an archived match needs no request and is still enriched"
    assert set(rows(registry_dir, "fetch_state.csv")) == {g.game_key for g in report.games}
    assert statuses(registry_dir)[MISSING] == "pending_api"

    api.requests.clear()
    sync(registry_dir, archive, api, week(0).replace(hour=23))
    assert api.requests == [MISSING_MATCH, NO_SIDES_MATCH, 152324662], "deferred games stay due"


def test_cooldown_on_the_final_attempt_defers_the_later_games(
    registry_dir: Path, archive: Archive, api: FakeApi
) -> None:
    archive.write(152343093, api.payloads[152343093])
    cooldown = CooldownApi(api, MISSING_MATCH, 120)
    with cooldown.client(RetryPolicy(max_attempts=1)) as client:
        report = run_sync(registry_dir, archive, client, week(0), Mode.SYNC)

    assert api.requests == [38787362, MISSING_MATCH]
    failed = report.of(Result.FAILED)
    assert [(g.game_key, g.detail) for g in failed] == [(MISSING, "HTTP 429 after 1 attempt(s)")]
    assert [d.game_key for d in report.deferred] == LATER
    state = rows(registry_dir, "fetch_state.csv")
    assert state[MISSING]["consecutive_failed_weeks"] == "1"
    assert not set(LATER) & set(state), "deferred games get no fetch state"


def test_a_short_cooldown_is_waited_out(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    cooldown = CooldownApi(api, MISSING_MATCH, 30)
    with cooldown.client(RetryPolicy(max_attempts=1)) as client:
        report = run_sync(registry_dir, archive, client, week(0), Mode.SYNC)

    assert report.deferred == ()
    assert len(report.games) == 5
    assert cooldown.now >= 30.0, "the games after the 429 waited for the cooldown"


def test_summary_counts_deferred_games(registry_dir: Path, archive: Archive, api: FakeApi) -> None:
    state_before = (registry_dir / "fetch_state.csv").read_bytes()
    cooldown = CooldownApi(api, 38787362, 3600)
    with cooldown.client(RetryPolicy()) as client:
        report = run_sync(registry_dir, archive, client, week(0), Mode.SYNC)

    summary = report.to_json()
    assert (summary["attempted"], summary["api_fetches"], len(summary["deferred"])) == (0, 0, 5)
    assert summary["deferred"][1] == {
        "game_key": MISSING,
        "match_id": MISSING_MATCH,
        "reason": "HTTP 429 with Retry-After 3600 s: over the 60 s limit per wait",
    }
    markdown = report.to_markdown()
    assert "| 0 | 0 | 0 | 0 | 0 | 5 | 0 |" in markdown
    assert "### Deferred (no attempt recorded; due again next run)" in markdown
    assert "Nothing was due." not in markdown
    assert (registry_dir / "fetch_state.csv").read_bytes() == state_before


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

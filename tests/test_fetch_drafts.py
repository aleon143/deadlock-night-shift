"""Tests of tools/fetch_drafts.py and dlns.drafts.fetch_records (no network)."""

from __future__ import annotations

import gzip
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from dlns.drafts import SlmnFetchError, fetch_records

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "slmn"
MATCH_FIXTURES = ROOT / "tests" / "fixtures" / "matches"


def _load_tool(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"tools_{name}", ROOT / "tools" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ra = _load_tool("refresh_assets")
fd = _load_tool("fetch_drafts")


def _all_records() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in ("theme", "events", "matches", "maps", "heroes"):
        for rec in json.loads((FIXTURES / f"{name}.json").read_text()):
            out[rec["id"]] = rec
    return out


class FakeSlmn:
    """Serves the fixture records for ``POST /things`` and remembers each request."""

    def __init__(self, records: dict[str, dict[str, Any]], status: int = 200) -> None:
        self.records = records
        self.status = status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, text="nope")
        ids = json.loads(request.content)["ids"].split(",")
        return httpx.Response(200, json=[self.records[i] for i in ids if i in self.records])


def _client(handler: FakeSlmn) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler), headers={"User-Agent": fd.USER_AGENT}
    )


def test_user_agent_is_the_shared_generic_one() -> None:
    with fd.make_client() as client:
        assert client.headers["User-Agent"] == ra.USER_AGENT


def test_fetch_records_walks_theme_to_heroes() -> None:
    handler = FakeSlmn(_all_records())
    recs = fetch_records(_client(handler), theme_id="recTheme")
    assert sorted(recs.matches) == ["recMatch1", "recMatch2", "recMatch3"]
    assert sorted(recs.games) == ["recGame1", "recGame2", "recGame3"]
    assert "recHero090" in recs.heroes
    first = handler.requests[0]
    assert str(first.url) == "https://data.slmn.gg/things"
    assert first.method == "POST"
    assert json.loads(first.content) == {"ids": "recTheme"}
    assert all(r.headers["User-Agent"] == ra.USER_AGENT for r in handler.requests)


def test_fetch_records_batches_ids() -> None:
    records = _all_records()
    # 250 extra matches on the event force the matches level into several batches.
    extra = {f"recX{i:03d}": {"id": f"recX{i:03d}", "maps": []} for i in range(250)}
    records.update(extra)
    records["recEvent"] = {
        **records["recEvent"],
        "matches": [*records["recEvent"]["matches"], *extra],
    }
    handler = FakeSlmn(records)
    recs = fetch_records(_client(handler), theme_id="recTheme")
    sizes = [len(json.loads(r.content)["ids"].split(",")) for r in handler.requests]
    assert max(sizes) == 100
    assert len(handler.requests) >= 1 + 1 + 3 + 1 + 1
    assert len(recs.matches) == 253


def test_fetch_records_raises_on_http_error() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        fetch_records(_client(FakeSlmn(_all_records(), status=500)), theme_id="recTheme")


# --- main() end to end ------------------------------------------------------------------

GAMES_HEADER = (
    "game_key,event_id,series_id,game_number,match_id,amber_team,sapphire_team,status,"
    "source,source_ref,vod,reported_winner,note\n"
)


def _registry(tmp_path: Path) -> Path:
    registry = tmp_path / "registry"
    registry.mkdir(exist_ok=True)
    rows = [
        "shift06-apac-finals-g1,shift06-apac,shift06-apac-finals,1,152324662,auskr,team-focus,eligible,manual,,,sapphire,",
        "shift06-apac-finals-g2,shift06-apac,shift06-apac-finals,2,152343093,,,eligible_no_sides,manual,,,,",
        "ns-week-01-na-finals-g1,ns-week-01,ns-week-01-na-finals,1,38787362,,,unavailable,manual,,,,",
    ]
    (registry / "games.csv").write_text(GAMES_HEADER + "\n".join(rows) + "\n")
    return registry


def _archive(tmp_path: Path) -> Path:
    archive = tmp_path / "archive"
    archive.mkdir()
    for match_id in (152324662, 152343093):
        raw = (MATCH_FIXTURES / f"{match_id}.json").read_bytes()
        (archive / f"{match_id}.json.gz").write_bytes(gzip.compress(raw))
    return archive


def _run(
    tmp_path: Path, records: dict[str, dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, Path]:
    registry, archive = _registry(tmp_path), _archive(tmp_path)
    handler = FakeSlmn(records)
    code = fd.main(
        ["--registry", str(registry), "--archive", str(archive), "--theme", "recTheme"],
        client_factory=lambda: _client(handler),
    )
    return code, capsys.readouterr().out, registry / "drafts.csv"


def test_main_writes_csv_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, csv_path = _run(tmp_path, _all_records(), capsys)
    assert code == 0
    lines = csv_path.read_text().splitlines()
    assert lines[0] == "match_id,order,side,kind,hero_id"
    assert len(lines) == 1 + 32
    assert {line.split(",")[0] for line in lines[1:]} == {"152324662", "152343093"}
    assert "written: 2" in out
    assert "not_in_registry: 1" in out  # 38787362 is a forfeit, not counted


def _rerun(
    tmp_path: Path, records: dict[str, dict[str, Any]], extra: list[str] | None = None
) -> tuple[int, Path]:
    """Run the CLI again on the registry and archive of an earlier ``_run``."""
    registry, archive = tmp_path / "registry", tmp_path / "archive"
    handler = FakeSlmn(records)
    code = fd.main(
        [
            "--registry",
            str(registry),
            "--archive",
            str(archive),
            "--theme",
            "recTheme",
            *(extra or []),
        ],
        client_factory=lambda: _client(handler),
    )
    return code, registry / "drafts.csv"


def _matches(csv_path: Path) -> set[str]:
    return {line.split(",")[0] for line in csv_path.read_text().splitlines()[1:]}


def test_main_refuses_to_drop_a_game_whose_picks_changed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, _, csv_path = _run(tmp_path, _all_records(), capsys)
    before = csv_path.read_text()
    records = _all_records()
    records["recGame2"]["team_1_picks"][0] = "recHero090"
    code, _ = _rerun(tmp_path, records)
    assert code == 1
    assert csv_path.read_text() == before
    assert "152343093" in capsys.readouterr().err


def test_allow_drop_writes_and_names_the_dropped_game(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, _, csv_path = _run(tmp_path, _all_records(), capsys)
    records = _all_records()
    records["recGame2"]["team_1_picks"][0] = "recHero090"
    code, _ = _rerun(tmp_path, records, ["--allow-drop"])
    out = capsys.readouterr().out
    assert code == 0
    assert _matches(csv_path) == {"152324662"}
    assert "picks_mismatch: 1" in out
    assert "dropped (was drafted) 152343093" in out


def test_a_match_without_maps_is_named_and_keeps_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, _, csv_path = _run(tmp_path, _all_records(), capsys)
    before = csv_path.read_text()
    records = _all_records()
    del records["recMatch2"]["maps"]
    code, _ = _rerun(tmp_path, records)
    assert code == 1
    assert csv_path.read_text() == before
    assert "152343093" in capsys.readouterr().err


def test_all_maps_removed_fails_and_keeps_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, _, csv_path = _run(tmp_path, _all_records(), capsys)
    before = csv_path.read_text()
    records = _all_records()
    for key in ("recMatch1", "recMatch2", "recMatch3"):
        del records[key]["maps"]
    with pytest.raises(SlmnFetchError):
        fetch_records(_client(FakeSlmn(records)), theme_id="recTheme")
    code, _ = _rerun(tmp_path, records)
    assert code == 1
    assert csv_path.read_text() == before


def test_partial_event_response_fails_and_keeps_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = _all_records()
    records["recEvent2"] = {"id": "recEvent2", "name": "Other", "matches": []}
    records["recTheme"]["event"] = [*records["recTheme"]["event"], "recEvent2"]
    _, _, csv_path = _run(tmp_path, records, capsys)
    before = csv_path.read_text()
    del records["recEvent2"]
    with pytest.raises(SlmnFetchError, match="event"):
        fetch_records(_client(FakeSlmn(records)), theme_id="recTheme")
    code, _ = _rerun(tmp_path, records)
    assert code == 1
    assert csv_path.read_text() == before


def test_counted_game_without_match_id_aborts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_with_games_csv(
        tmp_path, lambda t: t.replace("2,152343093,", "2,,"), capsys, expect="no match_id"
    )
    assert code == 1


@pytest.mark.parametrize("bad", ["0", 0, "-3", -3, 6.9, "6.9", True, "abc", "", None, "٣"])
def test_malformed_hero_ids_skip_the_game(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: Any
) -> None:
    records = _all_records()
    records["recHero090"]["internal_game_id"] = bad
    code, out, csv_path = _run(tmp_path, records, capsys)
    assert code == 0
    assert "unknown_hero" in out
    assert not any(line.split(",")[4:] == ["0"] for line in csv_path.read_text().splitlines()[1:])


def test_main_reports_games_missing_from_the_archive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    registry, archive = _registry(tmp_path), _archive(tmp_path)
    (archive / "152343093.json.gz").unlink()
    handler = FakeSlmn(_all_records())
    fd.main(
        ["--registry", str(registry), "--archive", str(archive), "--theme", "recTheme"],
        client_factory=lambda: _client(handler),
    )
    out = capsys.readouterr().out
    assert "not_archived: 1" in out
    assert "152343093" in out
    assert {x.split(",")[0] for x in (registry / "drafts.csv").read_text().splitlines()[1:]} == {
        "152324662"
    }


def test_main_overwrites_a_stale_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    registry = _registry(tmp_path)
    (registry / "drafts.csv").write_text("match_id,order,side,kind,hero_id\n1,1,amber,ban,1\n")
    _, _, csv_path = _run(tmp_path, _all_records(), capsys)
    assert "\n1,1,amber,ban,1" not in csv_path.read_text()


@pytest.mark.network
def test_live_theme_has_many_matches() -> None:
    with fd.make_client() as client:
        recs = fetch_records(client)
    assert len(recs.matches) >= 300


def test_empty_fetch_raises_and_main_keeps_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = _all_records()
    records["recTheme"] = {"id": "recTheme", "event": []}
    with pytest.raises(SlmnFetchError):
        fetch_records(_client(FakeSlmn(records)), theme_id="recTheme")

    registry, archive = _registry(tmp_path), _archive(tmp_path)
    (registry / "drafts.csv").write_text("keep\n")
    handler = FakeSlmn(records)
    code = fd.main(
        ["--registry", str(registry), "--archive", str(archive), "--theme", "recTheme"],
        client_factory=lambda: _client(handler),
    )
    assert code == 1
    assert (registry / "drafts.csv").read_text() == "keep\n"
    assert "left unchanged" in capsys.readouterr().err


def test_short_response_warns(capsys: pytest.CaptureFixture[str]) -> None:
    records = _all_records()
    del records["recHero090"]
    with pytest.raises(SlmnFetchError):
        fetch_records(_client(FakeSlmn(records)), theme_id="recTheme")
    assert "warning" in capsys.readouterr().err


def _drop(records: dict[str, dict[str, Any]], prefix: str, keep: int = 0) -> None:
    for key in [k for k in records if k.startswith(prefix)][keep:]:
        del records[key]


@pytest.mark.parametrize(
    ("prefix", "keep", "level"),
    [
        ("recGame", 0, "game"),
        ("recGame", 1, "game"),
        ("recHero", 0, "hero"),
        ("recHero", 5, "hero"),
        ("recMatch", 0, "match"),
        ("recMatch", 2, "match"),
    ],
)
def test_incomplete_responses_fail_and_keep_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], prefix: str, keep: int, level: str
) -> None:
    records = _all_records()
    _drop(records, prefix, keep)
    with pytest.raises(SlmnFetchError, match=level):
        fetch_records(_client(FakeSlmn(records)), theme_id="recTheme")

    registry, archive = _registry(tmp_path), _archive(tmp_path)
    (registry / "drafts.csv").write_text("keep\n")
    handler = FakeSlmn(records)
    code = fd.main(
        ["--registry", str(registry), "--archive", str(archive), "--theme", "recTheme"],
        client_factory=lambda: _client(handler),
    )
    assert code == 1
    assert (registry / "drafts.csv").read_text() == "keep\n"
    assert "left unchanged" in capsys.readouterr().err


def _run_with_games_csv(
    tmp_path: Path, edit: Any, capsys: pytest.CaptureFixture[str], expect: str = "games.csv"
) -> int:
    registry, archive = _registry(tmp_path), _archive(tmp_path)
    games = registry / "games.csv"
    games.write_text(edit(games.read_text()))
    (registry / "drafts.csv").write_text("keep\n")
    handler = FakeSlmn(_all_records())
    code = fd.main(
        ["--registry", str(registry), "--archive", str(archive), "--theme", "recTheme"],
        client_factory=lambda: _client(handler),
    )
    assert handler.requests == []
    assert (registry / "drafts.csv").read_text() == "keep\n"
    assert expect in capsys.readouterr().err
    return code


def test_malformed_games_header_aborts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run_with_games_csv(tmp_path, lambda t: t.replace("match_id", "match", 1), capsys) == 1


def test_bad_games_row_aborts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = _run_with_games_csv(
        tmp_path, lambda t: t.replace(",eligible_no_sides,", ",bogus,"), capsys
    )
    assert code == 1

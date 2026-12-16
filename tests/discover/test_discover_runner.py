"""End to end: ``python -m dlns.discover`` on the saved feed excerpt and week pages."""

import shutil
from pathlib import Path

import pytest
from discover_helpers import PAGES

from dlns.discover import main
from dlns.registry import errors_only, load_registry, validate_registry
from dlns.registry.enums import GameStatus, Source
from dlns.registry.loader import EVENTS, Registry
from dlns.registry.models import Game

#: Tables discovery must never write.
FOREIGN_TABLES = ("patches.csv", "fetch_state.csv", "players.csv")


@pytest.fixture
def registry_dir(tmp_path: Path) -> Path:
    """A registry with the events the feed excerpt cannot date and the Cloud9 rename."""
    data = Path(__file__).parents[2] / "data" / "nightshift"
    target = tmp_path / "registry"
    target.mkdir()
    for path in data.glob("*.csv"):
        header = path.read_text(encoding="utf-8").splitlines()[0]
        (target / path.name).write_text(header + "\n", encoding="utf-8")
    with (target / EVENTS.filename).open("a", encoding="utf-8") as handle:
        handle.write("open-1,Night Shift Open 1,open,,2026-05-29,2026-05-31\n")
        handle.write("ns-week-01,Night Shift Week 1,week,NA;EU,2025-08-13,2025-08-14\n")
        handle.write("ns-week-46,Night Shift Week 46,week,NA;EU,2026-07-07,2026-07-09\n")
        handle.write("ns-week-57,Night Shift Week 57,week,NA;EU,2026-09-23,2026-09-24\n")
    (target / "teams.csv").write_text("team_id,display_name\ncloud9,Cloud9\n", "utf-8")
    (target / "team_aliases.csv").write_text(
        "alias,team_id,valid_from,valid_to\n"
        "Melee Creeps,cloud9,,2026-11-10\n"
        "Cloud9,cloud9,2026-11-11,\n",
        "utf-8",
    )
    return target


@pytest.fixture
def pages_dir(tmp_path: Path) -> Path:
    target = tmp_path / "pages"
    target.mkdir()
    for week in (40, 66):
        shutil.copy(PAGES / f"week{week}.html", target / f"week{week}.html")
    return target


def run(registry_dir: Path, feed_dir: Path, pages_dir: Path, *extra: str) -> int:
    return main(
        [
            "--registry", str(registry_dir),
            "--feed-dir", str(feed_dir),
            "--pages-dir", str(pages_dir),
            "--weeks", "40-66",
            "--today", "2026-12-16",
            *extra,
        ]
    )  # fmt: skip


def contents(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(directory.glob("*.csv"))}


def games(registry: Registry) -> dict[str, Game]:
    return {row.value.game_key: row.value for row in registry.games}


def test_run_writes_a_valid_registry_from_both_adapters(
    registry_dir: Path, feed_dir: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = contents(registry_dir)
    assert run(registry_dir, feed_dir, pages_dir) == 0

    registry = load_registry(registry_dir)
    assert errors_only(validate_registry(registry)) == []
    found = games(registry)
    # 12 games from the feed excerpt, 12 from the week 66 page, and the 5 week 40 games
    # the excerpt leaves out.
    assert len(found) == 29
    assert all(
        game.status is GameStatus.PENDING_API
        for game in found.values()
        if game.match_id is not None
    )
    assert found["ns-week-66-yfp-cloud9-g2"].source is Source.DLNS_WEEK_PAGES
    assert found["ns-week-66-yfp-cloud9-g2"].match_id == 143856448
    # Week 40 had no event row: the page dated it, the feed supplied its regions.
    week_40 = next(row.value for row in registry.events if row.value.event_id == "ns-week-40")
    assert str(week_40.start_date) == "2026-05-27"
    assert str(week_40.end_date) == "2026-05-28"
    after = contents(registry_dir)
    assert all(after[name] == before[name] for name in FOREIGN_TABLES)

    summary = capsys.readouterr().out
    assert "new: 2 events, 15 series, 29 games, 16 teams, 16 aliases" in summary
    assert "conflicts (not applied): 1" in summary


def test_conflict_is_shown_in_the_summary_and_not_applied(
    registry_dir: Path, feed_dir: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(registry_dir, feed_dir, pages_dir)
    summary = capsys.readouterr().out
    # The page lists a played Game 1 where the feed records a forfeit.
    assert (
        "games ns-week-40-na-finals-g1: match_id is 'none (forfeit)', source says '85256685'"
        "  [https://dlns-stats.co.uk/week/40]"
    ) in summary
    forfeit = games(load_registry(registry_dir))["ns-week-40-na-finals-g1"]
    assert forfeit.match_id is None
    assert forfeit.status is GameStatus.FORFEIT


def test_second_run_changes_nothing(
    registry_dir: Path, feed_dir: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(registry_dir, feed_dir, pages_dir)
    first = contents(registry_dir)
    capsys.readouterr()

    assert run(registry_dir, feed_dir, pages_dir) == 0

    assert contents(registry_dir) == first
    summary = capsys.readouterr().out
    assert "new: 0 events, 0 series, 0 games, 0 teams, 0 aliases" in summary
    assert "Nothing to write" in summary


def test_dry_run_writes_nothing(
    registry_dir: Path, feed_dir: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = contents(registry_dir)
    assert run(registry_dir, feed_dir, pages_dir, "--dry-run") == 0
    assert contents(registry_dir) == before
    assert "Dry run" in capsys.readouterr().out


def test_single_source_run(registry_dir: Path, feed_dir: Path, pages_dir: Path) -> None:
    assert run(registry_dir, feed_dir, pages_dir, "--sources", "repo") == 0
    found = games(load_registry(registry_dir))
    # Week 40 has no dated event without the page, so its two forfeits are held back.
    assert len(found) == 10
    assert {game.source for game in found.values()} == {Source.DLNS_REPO}


def test_registry_with_errors_is_refused(
    registry_dir: Path, feed_dir: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (registry_dir / "teams.csv").write_text("team_id,display_name\nNot A Slug,x\n", "utf-8")
    before = contents(registry_dir)
    assert run(registry_dir, feed_dir, pages_dir) == 1
    assert contents(registry_dir) == before
    assert "fix them before running discovery" in capsys.readouterr().err


def test_committed_registry_is_already_reconciled_with_the_saved_week_pages(
    tmp_path: Path, pages_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real registry was built by this code: replaying saved pages must add nothing."""
    data = Path(__file__).parents[2] / "data" / "nightshift"
    copy = tmp_path / "data"
    shutil.copytree(data, copy)
    before = contents(copy)
    code = main(
        [
            "--registry", str(copy),
            "--sources", "pages",
            "--pages-dir", str(pages_dir),
            "--weeks", "40-66",
            "--today", "2026-12-16",
        ]
    )  # fmt: skip
    assert code == 0
    assert contents(copy) == before
    assert "Nothing to write" in capsys.readouterr().out

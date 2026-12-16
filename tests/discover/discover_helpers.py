"""Plain helpers for the discovery tests (fixtures live in conftest.py)."""

from datetime import date, timedelta
from pathlib import Path

from dlns.discover.candidate import Candidate, EventRef, SeriesRef
from dlns.discover.merge import RegistryDraft
from dlns.domain.sides import Side
from dlns.registry.enums import EventKind, GameStatus, Source
from dlns.registry.models import Event, Game, Series, Team, TeamAlias

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dlns"
PAGES = FIXTURES / "week_pages"

WEEK_1 = EventRef("ns-week-01", "Night Shift Week 1", EventKind.WEEK)
OPEN_1 = EventRef("open-1", "Night Shift Open 1", EventKind.OPEN)

#: First day of each event in the feed excerpt (the feed itself carries no dates).
EXCERPT_EVENT_DATES = {
    "ns-week-01": (EventKind.WEEK, date(2025, 8, 13)),
    "ns-week-40": (EventKind.WEEK, date(2026, 5, 27)),
    "ns-week-46": (EventKind.WEEK, date(2026, 7, 7)),
    "ns-week-57": (EventKind.WEEK, date(2026, 9, 23)),
    "open-1": (EventKind.OPEN, date(2026, 5, 29)),
    "ns-week-64": (EventKind.WEEK, date(2026, 11, 11)),
}
RENAME_DAY = date(2026, 11, 11)


def page_html(name: str) -> str:
    """A saved dlns-stats page, e.g. ``page_html("week66")``."""
    return (PAGES / f"{name}.html").read_text(encoding="utf-8")


def dated_draft() -> RegistryDraft:
    """A registry with the events of the feed excerpt and the one curated rename.

    Melee Creeps became Cloud9 on 2026-11-11 (week 64); everything else starts empty.
    """
    events = [
        Event(event_id=event_id, name=event_id, kind=kind, start_date=day)
        for event_id, (kind, day) in EXCERPT_EVENT_DATES.items()
    ]
    aliases = [
        TeamAlias(alias="Melee Creeps", team_id="cloud9", valid_to=RENAME_DAY - timedelta(days=1)),
        TeamAlias(alias="Cloud9", team_id="cloud9", valid_from=RENAME_DAY),
    ]
    return RegistryDraft(
        events=events,
        series=[],
        games=[],
        teams=[Team(team_id="cloud9", display_name="Cloud9")],
        team_aliases=aliases,
    )


def weekly(
    match_id: int | None,
    game_number: int,
    *,
    team_a: str = "Hydra Nation",
    team_b: str = "PKP",
    side: Side | None = Side.AMBER,
    series: SeriesRef | None = None,
    status: GameStatus = GameStatus.PENDING_API,
    source: Source = Source.DLNS_REPO,
    played_on: date | None = None,
) -> Candidate:
    """A week 1 candidate with sensible defaults; override what the test is about."""
    return Candidate(
        source=source,
        source_ref=f"test#{match_id}-g{game_number}",
        event=WEEK_1,
        match_id=match_id,
        status=status,
        series=series or SeriesRef(team_a=team_a, team_b=team_b),
        game_number=game_number,
        team_a_side=side,
        played_on=played_on,
    )


def game(draft: RegistryDraft, key: str) -> Game:
    """The game with ``key``; fails if there is none or more than one."""
    found = [g for g in draft.games if g.game_key == key]
    assert len(found) == 1, f"{key} matched {len(found)} games"
    return found[0]


def series(draft: RegistryDraft, series_id: str) -> Series:
    """The series with ``series_id``."""
    found = [s for s in draft.series if s.series_id == series_id]
    assert len(found) == 1, f"{series_id} matched {len(found)} series"
    return found[0]

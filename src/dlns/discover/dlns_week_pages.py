"""Adapter for the weekly result pages of dlns-stats.co.uk (``/week/{n}``).

Each page carries a server-rendered table (``Match | Game | Winner | Date``) inside
``<article class="prerender prerender-week">``; that table is all this adapter reads. It
gives match ids, team names, game numbers and UTC dates for weeks the repository feed does
not cover yet.

What the table does **not** give reliably, and what is therefore not taken from it:

* **Sides.** "A vs B" usually lists the amber team first, but the order (and with it the
  winner column) comes from the site's own side field, which is wrong for some games
  (week 59, checked against rosters; see ``docs/research/discovery-review.md``).
* **Region, stage and format.** They are not on the page.

Only ``/week`` paths are requested, at most one per second (robots.txt allows them and
disallows ``/db/``, which is never called), with a User-Agent that names the tool and
contains no personal data.
"""

import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from html.parser import HTMLParser

import httpx

from dlns.discover.candidate import Candidate, SeriesRef, week_event
from dlns.discover.normalize import parse_game_number
from dlns.registry.enums import EventKind, GameStatus, SeriesStatus, Source
from dlns.registry.models import Event, Series
from dlns.registry.teams import normalize_name

BASE_URL = "https://dlns-stats.co.uk"
USER_AGENT = "dlns-dashboard-discovery/0.1 (Night Shift analytics registry; weekly reconcile)"
#: Seconds between two requests to the site.
MIN_INTERVAL_S = 1.0
#: Weeks before the latest one that every run reads again (plan §10).
ROLLING_WINDOW_WEEKS = 4
#: A series whose last game is at least this old is taken as over.
SETTLED_AFTER = timedelta(days=7)

#: Names the site prints when it knows no teams for a game.
_SIDE_PLACEHOLDERS = frozenset({"amber", "sapphire"})
_ALLOWED_PATH_RE = re.compile(r"^/week(/[0-9]+)?$")
_WEEK_HREF_RE = re.compile(r"^/week/([0-9]+)$")
_MATCH_HREF_RE = re.compile(r"^/matches/(-?[0-9]+)$")
_WEEK_EVENT_RE = re.compile(r"^ns-week-([0-9]+)$")
_TITLE_RE = re.compile(r"Night Shift Week ([0-9]+)")
_DATE_RE = re.compile(r"^([0-9]{1,2}) ([A-Za-z]{3}) ([0-9]{4})$")
_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}


class PageError(ValueError):
    """The page does not have the expected server-rendered results table."""


@dataclass(frozen=True, slots=True)
class WeekRow:
    """One line of the results table, as printed."""

    raw_id: int
    match_label: str
    game_label: str
    played_on: date | None


@dataclass(frozen=True, slots=True)
class WeekPage:
    """The parsed results table of one week."""

    week: int
    rows: tuple[WeekRow, ...]


@dataclass(frozen=True, slots=True)
class PageResult:
    """Candidates from one page, plus the rows that could not become candidates."""

    candidates: tuple[Candidate, ...]
    skipped: tuple[str, ...]


def week_url(week: int) -> str:
    """Public address of a week page."""
    return f"{BASE_URL}/week/{week}"


def parse_week_page(html: str) -> WeekPage:
    """Read the prerendered table. Raises :class:`PageError` if it is not there."""
    parser = _PrerenderTable("prerender-week")
    parser.feed(html)
    parser.close()
    title = _TITLE_RE.search(parser.heading)
    if title is None or not parser.saw_table:
        raise PageError("no prerendered week table (the page layout may have changed)")
    rows = []
    for cells, hrefs in parser.rows:
        match = next((m for href in hrefs if (m := _MATCH_HREF_RE.match(href))), None)
        if match is None or len(cells) < 4:
            raise PageError(f"week {title.group(1)}: unreadable table row {cells!r}")
        rows.append(WeekRow(int(match.group(1)), cells[0], cells[1], _parse_date(cells[3])))
    return WeekPage(week=int(title.group(1)), rows=tuple(rows))


def parse_week_index(html: str) -> list[int]:
    """Week numbers linked from the ``/week`` overview (its most recent weeks), ascending."""
    parser = _PrerenderTable("prerender-weeks")
    parser.feed(html)
    parser.close()
    weeks = {
        int(m.group(1))
        for _, hrefs in parser.rows
        for href in hrefs
        if (m := _WEEK_HREF_RE.match(href))
    }
    if not weeks:
        raise PageError("no week links on the overview page (the layout may have changed)")
    return sorted(weeks)


def candidates_from_week_page(page: WeekPage, today: date) -> PageResult:
    """Turn a week's rows into candidates; rows without teams or game number are skipped.

    ``today`` decides whether a series may still be running: its status is ``in_progress``
    until its last game is :data:`SETTLED_AFTER` old.
    """
    url = week_url(page.week)
    event = week_event(page.week)
    readable: list[tuple[WeekRow, tuple[str, str], int]] = []
    skipped: list[str] = []
    for row in page.rows:
        teams = _split_teams(row.match_label)
        number = parse_game_number(row.game_label)
        if teams is None:
            skipped.append(f"{url}: match {row.raw_id} is listed without team names")
        elif number is None:
            skipped.append(f"{url}: match {row.raw_id} has no game number ({row.game_label!r})")
        else:
            readable.append((row, teams, number))

    series_by_pair: dict[frozenset[str], SeriesRef] = {}
    for pair in dict.fromkeys(_pair_key(teams) for _, teams, _ in readable):
        members = [(row, teams) for row, teams, _ in readable if _pair_key(teams) == pair]
        first_teams = members[0][1]
        series_by_pair[pair] = SeriesRef(
            team_a=first_teams[0],
            team_b=first_teams[1],
            status=_series_status([row for row, _ in members if row.raw_id > 0], today),
            placeholder_games=tuple(
                sorted(
                    number
                    for row, teams, number in readable
                    if _pair_key(teams) == pair and row.raw_id <= 0
                )
            ),
        )

    candidates = []
    for row, teams, number in readable:
        is_placeholder = row.raw_id <= 0
        candidates.append(
            Candidate(
                source=Source.DLNS_WEEK_PAGES,
                source_ref=url,
                event=event,
                match_id=None if is_placeholder else row.raw_id,
                status=GameStatus.UNAVAILABLE if is_placeholder else GameStatus.PENDING_API,
                series=series_by_pair[_pair_key(teams)],
                game_number=number,
                # A placeholder's date is when it was typed in, not when the game was played.
                played_on=None if is_placeholder else row.played_on,
                note=(
                    f"REVIEW: unflagged source placeholder id {row.raw_id}"
                    if is_placeholder
                    else None
                ),
            )
        )
    return PageResult(tuple(candidates), tuple(skipped))


def weeks_to_reconcile(
    latest_week: int, events: Iterable[Event], series: Iterable[Series]
) -> list[int]:
    """Weeks to read this run: the rolling window, plus weeks with an open series.

    "Open" is a series that is ``in_progress`` or ``unresolved``: late games and corrections
    show up there.
    """
    week_of_event = {
        event.event_id: int(match.group(1))
        for event in events
        if event.kind is EventKind.WEEK and (match := _WEEK_EVENT_RE.match(event.event_id))
    }
    open_statuses = {SeriesStatus.IN_PROGRESS, SeriesStatus.UNRESOLVED}
    weeks = set(range(max(1, latest_week - ROLLING_WINDOW_WEEKS + 1), latest_week + 1))
    weeks.update(
        week_of_event[s.event_id]
        for s in series
        if s.status in open_statuses and s.event_id in week_of_event
    )
    return sorted(week for week in weeks if week <= latest_week)


class WeekPageClient:
    """Fetches ``/week`` pages politely: an allow-list of paths and a minimum interval."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        min_interval_s: float = MIN_INTERVAL_S,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client or httpx.Client(
            base_url=BASE_URL, headers={"User-Agent": USER_AGENT}, timeout=30.0
        )
        self._min_interval_s = min_interval_s
        self._clock = clock
        self._sleep = sleep
        self._last_request: float | None = None

    def latest_weeks(self) -> list[int]:
        """Week numbers on the overview page, ascending; the last one is the latest week."""
        html = self._get("/week")
        if html is None:
            raise PageError("the /week overview page is missing")
        return parse_week_index(html)

    def week_html(self, week: int) -> str | None:
        """HTML of one week page, or ``None`` if the site has no such week."""
        return self._get(f"/week/{week}")

    def _get(self, path: str) -> str | None:
        if not _ALLOWED_PATH_RE.match(path):
            raise ValueError(f"refusing to request {path!r}: only /week pages are read")
        if self._last_request is not None:
            wait = self._min_interval_s - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()
        response = self._client.get(path)
        if response.status_code == httpx.codes.NOT_FOUND:
            return None
        response.raise_for_status()
        return response.text


def _series_status(rows: list[WeekRow], today: date) -> SeriesStatus:
    """From the real games only; placeholders are weighed later (``SeriesRef.status_for``)."""
    dates = [row.played_on for row in rows if row.played_on is not None]
    if not dates or today - max(dates) < SETTLED_AFTER:
        return SeriesStatus.IN_PROGRESS
    return SeriesStatus.COMPLETED


def _split_teams(label: str) -> tuple[str, str] | None:
    parts = [part.strip() for part in label.split(" vs ")]
    if len(parts) != 2 or not all(parts):
        return None
    if {normalize_name(part) for part in parts} <= _SIDE_PLACEHOLDERS:
        return None
    return parts[0], parts[1]


def _pair_key(teams: tuple[str, str]) -> frozenset[str]:
    return frozenset(normalize_name(team) for team in teams)


def _parse_date(text: str) -> date | None:
    match = _DATE_RE.match(text.strip())
    if match is None:
        return None
    month = _MONTHS.get(match.group(2).casefold())
    if month is None:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(1)))
    except ValueError:
        return None


@dataclass
class _OpenRow:
    cells: list[str] = field(default_factory=list)
    hrefs: list[str] = field(default_factory=list)


class _PrerenderTable(HTMLParser):
    """Collects the heading and the body rows of the first table in one prerender article."""

    def __init__(self, article_class: str) -> None:
        super().__init__(convert_charrefs=True)
        self._article_class = article_class
        self._article_depth = 0
        self._in_heading = False
        self._in_body = False
        self._tables_seen = 0
        self._row: _OpenRow | None = None
        self._cell: list[str] | None = None
        self.heading = ""
        self.rows: list[tuple[list[str], list[str]]] = []

    @property
    def saw_table(self) -> bool:
        """True once a table was found inside the article."""
        return self._tables_seen > 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "article":
            classes = (attributes.get("class") or "").split()
            if self._article_depth or self._article_class in classes:
                self._article_depth += 1
            return
        if not self._article_depth:
            return
        if tag == "h1":
            self._in_heading = True
        elif tag == "table":
            self._tables_seen += 1
        elif tag == "tbody":
            self._in_body = self._tables_seen == 1
        elif tag == "tr" and self._in_body:
            self._row = _OpenRow()
        elif tag == "td" and self._row is not None:
            self._cell = []
        elif tag == "a" and self._cell is not None and self._row is not None:
            self._row.hrefs.append(attributes.get("href") or "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "article" and self._article_depth:
            self._article_depth -= 1
        elif tag == "h1":
            self._in_heading = False
        elif tag == "tbody":
            self._in_body = False
        elif tag == "td" and self._cell is not None and self._row is not None:
            self._row.cells.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append((self._row.cells, self._row.hrefs))
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._in_heading:
            self.heading += data
        elif self._cell is not None:
            self._cell.append(data)

"""The week page adapter on saved dlns-stats pages, and its polite client."""

from datetime import date

import httpx
import pytest
from discover_helpers import page_html

from dlns.discover.dlns_week_pages import (
    USER_AGENT,
    PageError,
    PageResult,
    WeekPageClient,
    candidates_from_week_page,
    parse_week_index,
    parse_week_page,
    weeks_to_reconcile,
)
from dlns.registry.enums import (
    EventKind,
    GameStatus,
    SeriesFormat,
    SeriesStatus,
    Source,
    Stage,
)
from dlns.registry.models import Event, Series

LONG_AFTER = date(2026, 12, 16)


def test_week_66_table_is_read_row_by_row() -> None:
    page = parse_week_page(page_html("week66"))
    assert page.week == 66
    assert len(page.rows) == 12
    first_real = page.rows[1]
    assert first_real.raw_id == 142592828
    assert first_real.match_label == "Kastalia vs Lost Whisper"
    assert first_real.game_label == "Game 1"
    assert first_real.played_on == date(2026, 11, 23)


def test_week_66_candidates_have_teams_but_no_sides_region_or_format() -> None:
    result = candidates_from_week_page(parse_week_page(page_html("week66")), LONG_AFTER)
    assert result.skipped == ()
    assert len(result.candidates) == 12
    game = next(c for c in result.candidates if c.match_id == 143856448)
    assert game.source is Source.DLNS_WEEK_PAGES
    assert game.source_ref == "https://dlns-stats.co.uk/week/66"
    assert game.event.event_id == "ns-week-66"
    assert game.event.kind is EventKind.WEEK
    assert game.game_number == 2
    assert game.played_on == date(2026, 11, 26)
    assert game.status is GameStatus.PENDING_API
    assert game.series is not None
    assert (game.series.team_a, game.series.team_b) == ("Yfp", "Cloud9")
    # The page order is not trusted as a side, and it states no region, stage or format.
    assert game.team_a_side is None
    assert game.series.region is None
    assert game.series.stage is None
    assert game.series.format is SeriesFormat.UNKNOWN
    assert game.series.status is SeriesStatus.COMPLETED


def test_both_listing_orders_of_a_pair_are_one_series() -> None:
    result = candidates_from_week_page(parse_week_page(page_html("week66")), LONG_AFTER)
    # The page prints "Aimerz+ vs Ntmr" for game 1 and "Ntmr vs Aimerz+" for game 2.
    refs = {c.series for c in result.candidates if c.match_id in (142742481, 142764911)}
    assert len(refs) == 1


def test_page_placeholder_is_unavailable_undated_and_leaves_its_series_unresolved() -> None:
    result = candidates_from_week_page(parse_week_page(page_html("week66")), LONG_AFTER)
    (placeholder,) = [c for c in result.candidates if c.match_id is None]
    assert placeholder.status is GameStatus.UNAVAILABLE
    assert placeholder.game_number == 3
    assert placeholder.note == "REVIEW: unflagged source placeholder id -796084319417"
    # The page dates the placeholder 01 Dec 2026, days after the week: an entry date.
    assert placeholder.played_on is None
    assert placeholder.series is not None
    assert placeholder.series.placeholder_games == (3,)
    assert placeholder.series.status_for(SeriesFormat.UNKNOWN) is SeriesStatus.UNRESOLVED


def test_series_is_in_progress_until_its_last_game_is_a_week_old() -> None:
    page = parse_week_page(page_html("week66"))
    during = candidates_from_week_page(page, date(2026, 11, 27))
    settled = candidates_from_week_page(page, date(2026, 12, 3))

    def status(result: PageResult) -> SeriesStatus:
        game = next(c for c in result.candidates if c.match_id == 143856448)
        assert game.series is not None
        return game.series.status

    assert status(during) is SeriesStatus.IN_PROGRESS
    assert status(settled) is SeriesStatus.COMPLETED


def test_rows_without_teams_or_game_number_are_skipped_and_reported() -> None:
    html = (
        page_html("week66")
        .replace(
            '<a href="/matches/142592828">Kastalia vs Lost Whisper</a></td><td>Game 1</td>',
            '<a href="/matches/142592828">Amber vs Sapphire</a></td><td>—</td>',
        )
        .replace(
            '<a href="/matches/142617065">Kastalia vs Lost Whisper</a></td><td>Game 2</td>',
            '<a href="/matches/142617065">Kastalia vs Lost Whisper</a></td><td>Decider</td>',
        )
    )
    result = candidates_from_week_page(parse_week_page(html), LONG_AFTER)
    assert len(result.candidates) == 10
    assert result.skipped == (
        "https://dlns-stats.co.uk/week/66: match 142592828 is listed without team names",
        "https://dlns-stats.co.uk/week/66: match 142617065 has no game number ('Decider')",
    )


def test_html_entities_in_team_names_are_decoded() -> None:
    html = page_html("week66").replace("Lost Whisper", "Maht&#39;s Fan Club &amp; Co")
    page = parse_week_page(html)
    assert page.rows[1].match_label == "Kastalia vs Maht's Fan Club & Co"


@pytest.mark.parametrize(
    "html",
    [
        "<html><body><div id='root'></div></body></html>",
        "<article class='prerender prerender-week'><h1>Night Shift Week 3</h1></article>",
        "<article class='prerender prerender-week'><h1>Weeks</h1><table></table></article>",
    ],
)
def test_page_without_the_prerendered_table_is_an_error(html: str) -> None:
    with pytest.raises(PageError):
        parse_week_page(html)


def test_week_index_lists_the_most_recent_weeks() -> None:
    assert parse_week_index(page_html("index")) == list(range(47, 67))


def _event(week: int) -> Event:
    return Event(
        event_id=f"ns-week-{week:02d}",
        name=f"Night Shift Week {week}",
        kind=EventKind.WEEK,
        start_date=date(2026, 1, 1),
    )


def _series(week: int, status: SeriesStatus) -> Series:
    return Series(
        series_id=f"ns-week-{week:02d}-a-b",
        event_id=f"ns-week-{week:02d}",
        stage=Stage.OTHER,
        team_a="a",
        team_b="b",
        format=SeriesFormat.UNKNOWN,
        status=status,
    )


def test_rolling_window_is_the_last_four_weeks_plus_weeks_with_open_series() -> None:
    events = [_event(week) for week in (40, 46, 50, 66)]
    series = [
        _series(40, SeriesStatus.COMPLETED),
        _series(46, SeriesStatus.UNRESOLVED),
        _series(50, SeriesStatus.IN_PROGRESS),
        _series(66, SeriesStatus.COMPLETED),
    ]
    assert weeks_to_reconcile(66, events, series) == [46, 50, 63, 64, 65, 66]
    assert weeks_to_reconcile(2, [], []) == [1, 2]


def test_non_week_events_never_add_pages_to_the_window() -> None:
    shift = Event(
        event_id="shift06-apac", name="Shift", kind=EventKind.SHIFT, start_date=date(2026, 12, 11)
    )
    open_series = _series(1, SeriesStatus.UNRESOLVED).model_copy(
        update={"event_id": "shift06-apac"}
    )
    assert weeks_to_reconcile(10, [shift], [open_series]) == [7, 8, 9, 10]


class _FakeTime:
    """A clock that only moves when ``sleep`` is called, recording every wait."""

    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _client(handler: httpx.MockTransport, fake: _FakeTime) -> WeekPageClient:
    http = httpx.Client(
        transport=handler, base_url="https://dlns-stats.co.uk", headers={"User-Agent": USER_AGENT}
    )
    return WeekPageClient(http, clock=fake.clock, sleep=fake.sleep)


def test_client_waits_a_second_between_requests_and_only_reads_week_paths() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/week":
            return httpx.Response(200, text=page_html("index"))
        if request.url.path == "/week/66":
            return httpx.Response(200, text=page_html("week66"))
        return httpx.Response(404)

    fake = _FakeTime()
    client = _client(httpx.MockTransport(handler), fake)
    assert client.latest_weeks()[-1] == 66
    assert client.week_html(66) is not None
    fake.now += 0.4
    assert client.week_html(67) is None

    assert [r.url.path for r in requests] == ["/week", "/week/66", "/week/67"]
    assert fake.sleeps == pytest.approx([1.0, 0.6])
    assert {r.headers["User-Agent"] for r in requests} == {USER_AGENT}


@pytest.mark.parametrize("path", ["/db/weeks", "/db/nightshift/66", "/week/66/../../db/weeks", "/"])
def test_client_refuses_any_path_outside_week_pages(path: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected request to {request.url}")

    client = _client(httpx.MockTransport(handler), _FakeTime())
    with pytest.raises(ValueError, match="only /week pages"):
        client._get(path)


def test_user_agent_names_the_tool_and_holds_no_contact_details() -> None:
    assert USER_AGENT.startswith("dlns-dashboard-discovery/")
    assert "@" not in USER_AGENT
    assert "http" not in USER_AGENT

"""What the entity pages (home, event, players, player, teams, team) share, read once."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import duckdb

from dlns.export.common import JsonObject, fetch_dicts, utc_sql
from dlns.export.facts import FactRows
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord

#: Players need this many games in an event to be a top performer there. Players play two to
#: four games in a weekly event, so the season-wide threshold of 10 would leave every event
#: without performers; two games keep a single outlier game from topping a list.
TOP_PERFORMER_MIN_GAMES = 2

#: Glossary metrics a top performer is listed for, each with the player-summary field it reads.
TOP_PERFORMER_METRICS = ("kda", "souls_per_min", "damage_per_min", "healing_per_min")

#: Players listed per top-performer metric.
TOP_PERFORMERS_PER_METRIC = 3

#: Heroes listed as home's pick leaders.
HERO_PICK_LEADERS = 10


@dataclass(frozen=True)
class Spell:
    """One roster spell (``roster_spell``): a contiguous stint of a player on a team."""

    team_id: str
    account_id: int
    last_match_id: int
    first_start: str
    last_start: str
    games: int

    def as_json(self, refs: Refs, *, by: str) -> JsonObject:
        """The spell as a ``teams`` (``by="team"``) or ``roster_history`` (``by="player"``) row."""
        who = refs.team(self.team_id) if by == "team" else refs.player(self.account_id)
        return {
            by: who,
            "first_start": self.first_start,
            "last_start": self.last_start,
            "games": self.games,
        }


@dataclass
class PageContext:
    """Facts rows, references, series and roster spells for the entity pages."""

    refs: Refs
    facts: FactRows
    series: dict[str, SeriesRecord]
    dimensions: JsonObject
    #: RFC 3339 UTC start of every counted match.
    start_time: dict[int, str] = field(default_factory=dict)
    #: Roster spells, most recent first.
    spells: list[Spell] = field(default_factory=list)
    #: RFC 3339 UTC start boundary of every registered event: the earlier of its registry
    #: ``start_date`` (00:00 UTC) and the first start of any of its games with match data.
    event_start: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        con: duckdb.DuckDBPyConnection,
        refs: Refs,
        facts: FactRows,
        series: dict[str, SeriesRecord],
        dimensions: JsonObject,
    ) -> PageContext:
        start_time = dict(
            con.execute(f"SELECT match_id, {utc_sql('start_time')} FROM v_match_scope").fetchall()
        )
        spells = [
            Spell(**row)
            for row in fetch_dicts(
                con,
                f"""
                SELECT team_id, account_id, last_match_id,
                       {utc_sql("first_start")} AS first_start,
                       {utc_sql("last_start")} AS last_start, games
                FROM roster_spell
                ORDER BY roster_spell.last_start DESC, roster_spell.first_start DESC,
                         team_id, account_id
                """,
            )
        ]
        event_start = dict(
            con.execute(
                f"""
                SELECT e.event_id,
                       least(
                           strftime(e.start_date, '%Y-%m-%dT00:00:00Z'),
                           min({utc_sql("m.start_time")})
                       )
                FROM event AS e
                LEFT JOIN game AS g ON g.event_id = e.event_id
                LEFT JOIN match AS m ON m.match_id = g.match_id
                GROUP BY e.event_id, e.start_date
                """
            ).fetchall()
        )
        return cls(refs, facts, series, dimensions, start_time, spells, event_start)

    def event_order(self) -> list[str]:
        """Event ids with counted matches, oldest first (``dimensions.events`` order)."""
        return [event["event_id"] for event in self.dimensions["events"]]

    def player_rows(self) -> dict[int, list[JsonObject]]:
        """Player facts rows by account, in facts order."""
        grouped: dict[int, list[JsonObject]] = defaultdict(list)
        for row in self.facts.player:
            grouped[row["account_id"]].append(row)
        return dict(grouped)

    def current_team(self, account_id: int) -> JsonObject | None:
        """Team of the player's most recent roster spell; ``None`` without an eligible game."""
        for spell in self.spells:
            if spell.account_id == account_id:
                return self.refs.team(spell.team_id)
        return None

    def series_of_event(self, event_id: str) -> list[SeriesRecord]:
        """The event's series, by first start (unplayed last), then id."""
        return sorted(
            (r for r in self.series.values() if r.series.event_id == event_id),
            key=lambda r: (
                r.first_start_time() is None,
                r.first_start_time() or "",
                r.series.series_id,
            ),
        )

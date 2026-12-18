"""``pages/h2h/{team_a}--{team_b}.json`` and ``pages/series/{series_id}.json``.

Head-to-head pages exist for every pair of teams that met in an ``eligible`` game (the team
facts), with the two team ids in sorted order. Series pages exist for every registered series
and show the matchup *going in*: head-to-head, recent form and roster stats use only what
started before the series' ``cutoff`` (:func:`series_cutoff`), so a finished series keeps the
form its teams brought to it. Earlier series are cut at the cutoff too
(:meth:`SeriesRecord.as_of`): a game after it counts toward no score, result or strip. Team
numbers use ``eligible`` games only; player numbers use every counted game. Every rate comes
from :mod:`dlns.export.metrics`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from dlns.export.common import JsonObject, payload_base
from dlns.export.context import PageContext
from dlns.export.metrics import summarize_player_rows, summarize_team_rows
from dlns.export.series import SeriesRecord
from dlns.export.standings import series_winner_loser
from dlns.registry.enums import SeriesStatus

#: Series listed as a team's recent form on a series page (plan section 12).
RECENT_FORM_SERIES = 5

#: Team metrics compared on the head-to-head page, as ``summarize_team_rows`` names them.
COMPARED_TEAM_METRICS = (
    "games",
    "wins",
    "win_rate",
    "kda",
    "souls_per_min",
    "damage_per_min",
    "healing_per_min",
    "objective_damage_per_game",
    "soul_lead_720",
    "first_guardian_rate",
    "mid_boss_control",
    "comeback_rate",
)


def pair_key(team_a: str, team_b: str) -> tuple[str, str]:
    """The two team ids in sorted order (the head-to-head file name order)."""
    return (team_a, team_b) if team_a <= team_b else (team_b, team_a)


def _before(start: str | None, cutoff: str | None) -> bool:
    """Whether something that started at ``start`` counts going into ``cutoff``.

    ``None`` cutoff (a series not played yet) lets every played thing count. RFC 3339 UTC
    strings of one fixed format compare in time order.
    """
    return start is not None and (cutoff is None or start < cutoff)


def _newest_first(records: Iterable[SeriesRecord]) -> list[SeriesRecord]:
    """Played series newest first, then unplayed series by id."""
    records = list(records)
    played = sorted(
        (r for r in records if r.first_start_time() is not None),
        key=lambda r: (r.first_start_time() or "", r.series.series_id),
        reverse=True,
    )
    unplayed = sorted(
        (r for r in records if r.first_start_time() is None), key=lambda r: r.series.series_id
    )
    return played + unplayed


@dataclass(frozen=True)
class Matchups:
    """Team facts rows by team, series by team, and the start time of every counted match."""

    ctx: PageContext

    def team_rows(self, team_id: str, cutoff: str | None = None) -> list[JsonObject]:
        """The team's eligible facts rows that started before ``cutoff``."""
        return [
            row
            for row in self.ctx.facts.team
            if row["team_id"] == team_id and _before(self.ctx.start_time[row["match_id"]], cutoff)
        ]

    def series_of(self, team_id: str) -> list[SeriesRecord]:
        """The team's series, newest first; series not yet played last."""
        return _newest_first(
            r for r in self.ctx.series.values() if team_id in (r.series.team_a, r.series.team_b)
        )

    def between(self, team_a: str, team_b: str) -> list[SeriesRecord]:
        """Series between the two teams, newest first; series not yet played last."""
        return [
            r
            for r in self.series_of(team_a)
            if {r.series.team_a, r.series.team_b} == {team_a, team_b}
        ]

    def pair_record(
        self, team_a: str, team_b: str, series: Sequence[SeriesRecord], cutoff: str | None
    ) -> JsonObject:
        """Series record of ``series`` (counted results only) and eligible game record.

        Games come from the team facts, so ungrouped eligible games count too.
        """
        wins = {team_a: 0, team_b: 0}
        unresolved = 0
        for record in series:
            decided = series_winner_loser(record)
            if decided is None:
                unresolved += 1
            else:
                wins[decided[0]] += 1
        rows = [r for r in self.team_rows(team_a, cutoff) if r["opponent_team_id"] == team_b]
        games = sum(r["games"] for r in rows)
        game_wins = sum(r["wins"] for r in rows)
        return {
            "series": {"team_a": wins[team_a], "team_b": wins[team_b], "unresolved": unresolved},
            "games": {"team_a": game_wins, "team_b": games - game_wins},
        }

    def pairs(self) -> list[tuple[str, str]]:
        """Every pair of teams that met in an eligible game, sorted."""
        return sorted({pair_key(r["team_id"], r["opponent_team_id"]) for r in self.ctx.facts.team})


def head_to_head_pages(
    ctx: PageContext, generated_at: str
) -> Iterator[tuple[JsonObject, JsonObject]]:
    """One page per pair of teams that met in an eligible game; ids fill the export path."""
    m = Matchups(ctx)
    for team_a, team_b in m.pairs():
        series = m.between(team_a, team_b)

        def stats(team: str, opponent: str) -> JsonObject:
            rows = [r for r in m.team_rows(team) if r["opponent_team_id"] == opponent]
            summary = summarize_team_rows(rows)
            return {key: summary[key] for key in COMPARED_TEAM_METRICS}

        yield (
            {"team_a": team_a, "team_b": team_b},
            payload_base("head-to-head", generated_at)
            | {
                "team_a": ctx.refs.team(team_a),
                "team_b": ctx.refs.team(team_b),
                "record": m.pair_record(team_a, team_b, series, None),
                "series": [r.summary(ctx.refs) for r in series],
                "comparison": {"team_a": stats(team_a, team_b), "team_b": stats(team_b, team_a)},
            },
        )


def is_upcoming(ctx: PageContext, record: SeriesRecord) -> bool:
    """A series not played yet: no registered game, scheduled or in progress, newest event.

    Only such a series previews with unrestricted history (a ``None`` cutoff).
    """
    if record.games or record.series.status not in (
        SeriesStatus.SCHEDULED,
        SeriesStatus.IN_PROGRESS,
    ):
        return False
    newest = max(ctx.event_start.values(), default=None)
    own = ctx.event_start.get(record.series.event_id)
    return own is not None and newest is not None and own >= newest


def series_cutoff(ctx: PageContext, record: SeriesRecord) -> str | None:
    """What a series page may see: everything started before this (exclusive).

    The series' first game start when it has match data; ``None`` (no limit) for an upcoming
    series (:func:`is_upcoming`); otherwise its event's start boundary (``event_start``: the
    earlier of the registry date and the event's first game start), so a past series without
    match data never sees later meetings. Every series has an event and every event a
    registry ``start_date`` (both ``NOT NULL`` in the schema), so a past series always has a
    boundary.
    """
    first = record.first_start_time()
    if first is not None:
        return first
    if is_upcoming(ctx, record):
        return None
    return ctx.event_start[record.series.event_id]


def series_pages(ctx: PageContext, generated_at: str) -> Iterator[tuple[str, JsonObject]]:
    """One preview (or result) page per registered series."""
    m = Matchups(ctx)
    players_by_account: dict[int, list[JsonObject]] = defaultdict(list)
    for row in ctx.facts.player:
        players_by_account[row["account_id"]].append(row)
    for series_id, record in sorted(ctx.series.items()):
        team_a, team_b = record.series.team_a, record.series.team_b
        cutoff = series_cutoff(ctx, record)
        earlier = [
            r.as_of(cutoff)
            for r in m.between(team_a, team_b)
            if r.series.series_id != series_id and _before(r.first_start_time(), cutoff)
        ]
        yield (
            series_id,
            payload_base("series", generated_at)
            | {
                "series": record.summary(ctx.refs),
                "cutoff": cutoff,
                "head_to_head": {
                    "record": m.pair_record(team_a, team_b, earlier, cutoff),
                    "series": [r.summary(ctx.refs) for r in earlier],
                },
                "team_a": _side(m, record, team_a, cutoff, players_by_account),
                "team_b": _side(m, record, team_b, cutoff, players_by_account),
            },
        )


def _side(
    m: Matchups,
    record: SeriesRecord,
    team_id: str,
    cutoff: str | None,
    players_by_account: dict[int, list[JsonObject]],
) -> JsonObject:
    """Recent form, stats window and roster of one team of a series."""
    ctx = m.ctx
    form = [
        r.as_of(cutoff)
        for r in m.series_of(team_id)
        if r.series.series_id != record.series.series_id and _before(r.first_start_time(), cutoff)
    ][:RECENT_FORM_SERIES]
    window_from = form[-1].first_start_time() if form else None
    source, roster = _roster(ctx, record, team_id, cutoff)

    def in_window(row: JsonObject) -> bool:
        start = ctx.start_time[row["match_id"]]
        return window_from is not None and window_from <= start and _before(start, cutoff)

    players = []
    for account in roster:
        rows = [r for r in players_by_account[account] if in_window(r)]
        summary = summarize_player_rows(rows)
        players.append(
            {
                "player": ctx.refs.player(account),
                "games": summary["games"],
                "wins": summary["wins"],
                "win_rate": summary["win_rate"],
                "kda": summary["kda"],
                "souls_per_min": summary["souls_per_min"],
                "damage_per_min": summary["damage_per_min"],
                "healing_per_min": summary["healing_per_min"],
                "hero_pool": _hero_pool(ctx, rows),
            }
        )
    players.sort(key=lambda p: (-p["games"], p["player"]["account_id"]))
    return {
        "team": ctx.refs.team(team_id),
        "recent_form": [_form_row(ctx, r, team_id) for r in form],
        "window": {"from": window_from, "to": cutoff},
        "roster_source": source,
        "roster": players,
    }


def _roster(
    ctx: PageContext, record: SeriesRecord, team_id: str, cutoff: str | None
) -> tuple[str, list[int]]:
    """Players of the team in this series' eligible games, else of its latest earlier game."""
    series_id = record.series.series_id
    in_series = {
        r["account_id"]
        for r in ctx.facts.player
        if r["series_id"] == series_id and r["team_id"] == team_id
    }
    if in_series:
        return "series", sorted(in_series)
    earlier = [
        r
        for r in ctx.facts.player
        if r["team_id"] == team_id and _before(ctx.start_time[r["match_id"]], cutoff)
    ]
    if not earlier:
        return "none", []
    latest = max(earlier, key=lambda r: (ctx.start_time[r["match_id"]], r["match_id"]))
    return "latest_game", sorted(
        {r["account_id"] for r in earlier if r["match_id"] == latest["match_id"]}
    )


def _hero_pool(ctx: PageContext, rows: Sequence[JsonObject]) -> list[JsonObject]:
    """Heroes played in ``rows``: most games first, then most wins, then hero id."""
    tally: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        tally[row["hero_id"]][0] += row["games"]
        tally[row["hero_id"]][1] += row["wins"]
    order = sorted(tally, key=lambda h: (-tally[h][0], -tally[h][1], h))
    return [{"hero": ctx.refs.hero(h), "games": tally[h][0], "wins": tally[h][1]} for h in order]


def _form_row(ctx: PageContext, record: SeriesRecord, team_id: str) -> JsonObject:
    """One recent-form series from ``team_id``'s point of view."""
    series = record.series
    opponent = series.team_b if series.team_a == team_id else series.team_a
    team_score, opponent_score = record.score()
    if series.team_a != team_id:
        team_score, opponent_score = opponent_score, team_score
    decided = series_winner_loser(record)
    result = "unresolved" if decided is None else ("won" if decided[0] == team_id else "lost")
    return {
        "series_id": series.series_id,
        "event": ctx.refs.event(series.event_id),
        "stage": str(series.stage),
        "first_start_time": record.first_start_time(),
        "opponent": ctx.refs.team(opponent),
        "score": {"team": team_score, "opponent": opponent_score},
        "result": result,
    }

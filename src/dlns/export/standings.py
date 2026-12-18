"""Standings and series records, from the registry's series results (never re-inferred).

Series wins and losses count only series with a result (``awarded`` or ``inferred`` by
:mod:`dlns.registry.series_result`); an unresolved series adds none. Game wins and losses count
the ``eligible`` games of the series, whose two teams and winning side are known: a game result
stands even when the series around it is unresolved. ``eligible_no_sides`` games have no team
identity and never count here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from dlns.domain.sides import Side
from dlns.export.common import JsonObject
from dlns.export.refs import Refs
from dlns.export.series import SeriesRecord
from dlns.registry.enums import GameStatus, Region
from dlns.registry.series_result import ResultBasis


@dataclass
class Record:
    """Series and game wins and losses of one team in some set of series."""

    series_wins: int = 0
    series_losses: int = 0
    game_wins: int = 0
    game_losses: int = 0

    @property
    def game_diff(self) -> int:
        return self.game_wins - self.game_losses


def game_results(record: SeriesRecord) -> list[tuple[str, str]]:
    """``(winner, loser)`` team ids of each ``eligible`` game with a result, in game order."""
    results = []
    for game in record.games:
        if game.status is not GameStatus.ELIGIBLE or game.match_id is None:
            continue
        side = record.winning_side.get(game.match_id)
        if side is None:
            continue
        loser_side = Side.SAPPHIRE if side is Side.AMBER else Side.AMBER
        winner, loser = game.team_on(side), game.team_on(loser_side)
        if winner is not None and loser is not None:
            results.append((winner, loser))
    return results


def series_winner_loser(record: SeriesRecord) -> tuple[str, str] | None:
    """``(winner, loser)`` of a series with a counted result, else ``None``."""
    result = record.result()
    if result.basis is ResultBasis.UNRESOLVED or result.winner is None:
        return None
    series = record.series
    loser = series.team_b if result.winner == series.team_a else series.team_a
    return result.winner, loser


def records(series: Iterable[SeriesRecord]) -> dict[str, Record]:
    """Series and game record of every team that plays in ``series``."""
    table: dict[str, Record] = defaultdict(Record)
    for record in series:
        # A team without a counted result still gets a row.
        table.setdefault(record.series.team_a, Record())
        table.setdefault(record.series.team_b, Record())
        decided = series_winner_loser(record)
        if decided is not None:
            table[decided[0]].series_wins += 1
            table[decided[1]].series_losses += 1
        for winner, loser in game_results(record):
            table[winner].game_wins += 1
            table[loser].game_losses += 1
    return dict(table)


def _rank_key(record: Record) -> tuple[int, int, int]:
    return (-record.series_wins, -record.game_diff, -record.game_wins)


def standings_rows(table: dict[str, Record], refs: Refs) -> list[JsonObject]:
    """``standings_row`` list: by series wins, then game difference, then game wins.

    Tied teams share a rank (1, 1, 3) and are listed by name.
    """
    order = sorted(table, key=lambda t: (_rank_key(table[t]), refs.team_name(t), t))
    rows: list[JsonObject] = []
    rank = 0
    for position, team_id in enumerate(order, start=1):
        record = table[team_id]
        if position == 1 or _rank_key(table[order[position - 2]]) != _rank_key(record):
            rank = position
        rows.append(
            {
                "rank": rank,
                "team": refs.team(team_id),
                "series_wins": record.series_wins,
                "series_losses": record.series_losses,
                "game_wins": record.game_wins,
                "game_losses": record.game_losses,
                "game_diff": record.game_diff,
            }
        )
    return rows


def standings(series: Iterable[SeriesRecord], refs: Refs) -> list[JsonObject]:
    """``standings_group`` per region of the series (vocabulary order, unstated region last)."""
    by_region: dict[str | None, list[SeriesRecord]] = defaultdict(list)
    for record in series:
        region = record.series.region
        by_region[None if region is None else str(region)].append(record)
    order: list[str | None] = [str(r) for r in Region if str(r) in by_region]
    if None in by_region:
        order.append(None)
    return [
        {"region": region, "rows": standings_rows(records(by_region[region]), refs)}
        for region in order
    ]

"""The recap that opens an event page: who won each region, its MVP, and the night's best games.

EU and NA play separate brackets on the same night and never meet, so every region has its own
winner and its own MVP. An event without regions (Night Shift Open 1) is one bracket.

**Who won.** The winner of the region's deciding series (:func:`deciding_series`): the last series
of stage ``finals``. Weeks 61 to 68 were recorded without stages (``other``); there it is the last
series, if it is not the only one and took two wins (the series before it is a best of one). A
final still to be played, or without a counted result, leaves the region without a winner.

**MVP.** The series rule (:mod:`dlns.export.mvp`) over every series game the winning team played
in the event: a player of that team, by most match MVPs, then the same tie-breaks.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from dlns.export.comebacks import COMEBACK_MAX_CHANCE
from dlns.export.common import JsonObject
from dlns.export.context import PageContext
from dlns.export.mvp import SeriesMvp
from dlns.export.series import SeriesRecord
from dlns.export.standings import series_winner_loser
from dlns.registry.enums import Region, Stage
from dlns.registry.series_result import ResultBasis

#: Wins that show an unlabelled last series was the final, not the best-of-one before it.
FINAL_WINS = 2

#: Single-game bests: ``(record_id, facts column)``, named as on the Records page.
BEST_GAMES = (("kills", "kills"), ("damage", "damage"), ("healing", "healing"))


def _by_start(record: SeriesRecord) -> tuple[bool, str, str]:
    start = record.first_start_time()
    return (start is None, start or "", record.series.series_id)


def deciding_series(records: Sequence[SeriesRecord]) -> SeriesRecord | None:
    """The series that decides one region's event, or ``None`` while there is none (rule above).

    An unplayed series sorts last, so a pending grand final is never passed over for a semi-final.
    """
    finals = [r for r in records if r.series.stage is Stage.FINALS]
    if finals:
        return max(finals, key=_by_start)
    if len(records) < 2:
        return None
    last = max(records, key=_by_start)
    if last.series.stage is not Stage.OTHER or max(last.score()) < FINAL_WINS:
        return None
    return last


def event_mvp(winner: str, records: Iterable[SeriesRecord]) -> SeriesMvp | None:
    """The MVP of ``winner``'s event, over its games in ``records`` (one region's series)."""
    own = [r for r in records if winner in (r.series.team_a, r.series.team_b)]
    games = [r.counted_match_ids() for r in own]
    mvps = own[0].mvps if own else None
    if mvps is None or any(ids is None for ids in games):
        return None
    return mvps.of_series(winner, [m for ids in games if ids is not None for m in ids])


def _final(record: SeriesRecord, ctx: PageContext) -> JsonObject | None:
    result = series_winner_loser(record)
    if result is None:
        return None
    winner, loser = result
    a, b = record.score()
    awarded = record.result().basis is ResultBasis.AWARDED
    won, lost = (a, b) if winner == record.series.team_a else (b, a)
    return {
        "series_id": record.series.series_id,
        "winner": ctx.refs.team(winner),
        "loser": ctx.refs.team(loser),
        # An awarded series' recorded games do not establish its winner, so it shows no score.
        "score": None if awarded else {"winner": won, "loser": lost},
    }


def _mvp(mvp: SeriesMvp, match_ids: set[int], ctx: PageContext) -> JsonObject:
    rows = [
        r
        for r in ctx.facts.player
        if r["account_id"] == mvp.account_id and r["match_id"] in match_ids
    ]
    rows.sort(key=lambda r: (ctx.start_time[r["match_id"]], r["match_id"]))
    heroes = list(dict.fromkeys(r["hero_id"] for r in rows))
    return mvp.as_json(ctx.refs) | {
        "heroes": [ctx.refs.hero(hero) for hero in heroes],
        "kills": sum(r["kills"] for r in rows),
        "deaths": sum(r["deaths"] for r in rows),
        "assists": sum(r["assists"] for r in rows),
    }


def region_recaps(records: Iterable[SeriesRecord], ctx: PageContext) -> list[JsonObject]:
    """One entry per region of an event, by region; ``final`` and ``mvp`` are null without one."""
    groups: dict[Region | None, list[SeriesRecord]] = defaultdict(list)
    for record in records:
        groups[record.series.region].append(record)
    out: list[JsonObject] = []
    for region in sorted(groups, key=lambda r: "" if r is None else str(r)):
        group = groups[region]
        decider = deciding_series(group)
        final = None if decider is None else _final(decider, ctx)
        mvp = None
        if final is not None:
            winner = final["winner"]["team_id"]
            best = event_mvp(winner, group)
            if best is not None:
                own = [r for r in group if winner in (r.series.team_a, r.series.team_b)]
                mvp = _mvp(best, {m for r in own for m in r.counted_match_ids() or []}, ctx)
        out.append({"region": None if region is None else str(region), "final": final, "mvp": mvp})
    return out


def biggest_comeback(comebacks: Iterable[JsonObject], ctx: PageContext) -> JsonObject | None:
    """The win from the lowest win chance among ``comebacks`` (``match_comebacks`` rows).

    ``None`` unless that chance is low enough to count as a comeback on the team pages.
    """
    best = max(comebacks, key=lambda c: (c["value"], -c["match_id"]), default=None)
    if best is None or 100 - best["value"] > COMEBACK_MAX_CHANCE:
        return None
    return {
        "match_id": best["match_id"],
        "chance": 100 - best["value"],
        "team": ctx.refs.team(best["came_back"]),
        "opponent": ctx.refs.team(best["threw"]),
    }


def best_games(rows: Sequence[JsonObject], ctx: PageContext) -> list[JsonObject]:
    """The best single game per :data:`BEST_GAMES` record; ``tied`` counts others level with it.

    The first by match id, then account id, is named, as the Records page orders ties.
    """
    out: list[JsonObject] = []
    for record_id, column in BEST_GAMES:
        recorded = [r for r in rows if r[column] is not None]
        if not recorded:
            continue
        top = min(recorded, key=lambda r: (-r[column], r["match_id"], r["account_id"]))
        out.append(
            {
                "record_id": record_id,
                "value": top[column],
                "tied": sum(r[column] == top[column] for r in recorded) - 1,
                "match_id": top["match_id"],
                "player": ctx.refs.player(top["account_id"]),
                "hero": ctx.refs.hero(top["hero_id"]),
            }
        )
    return out


def event_recap(
    records: Sequence[SeriesRecord],
    player_rows: Sequence[JsonObject],
    comebacks: Mapping[int, JsonObject],
    ctx: PageContext,
) -> JsonObject:
    """``page-event.recap`` from the event's series, player facts rows and comebacks by match."""
    matches = sorted({r["match_id"] for r in player_rows})
    return {
        "regions": region_recaps(records, ctx),
        "biggest_comeback": biggest_comeback(
            (comebacks[m] for m in matches if m in comebacks), ctx
        ),
        "best_games": best_games(player_rows, ctx),
    }

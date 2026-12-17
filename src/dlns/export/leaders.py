"""Top performers and hero picks of a set of matches (an event, or every counted match)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from dlns.export.common import JsonObject
from dlns.export.context import (
    TOP_PERFORMER_METRICS,
    TOP_PERFORMER_MIN_GAMES,
    TOP_PERFORMERS_PER_METRIC,
    PageContext,
)
from dlns.export.metrics import summarize_hero_rows, summarize_player_rows


def top_performers(ctx: PageContext, player_rows: Sequence[JsonObject]) -> list[JsonObject]:
    """Best players of ``player_rows`` for each metric in :data:`TOP_PERFORMER_METRICS`.

    A player qualifies with at least :data:`TOP_PERFORMER_MIN_GAMES` games and an available
    value. Ties go to more games, then the lower account id. ``team`` is the team the player
    last played for in these rows (``None`` when they were all ``eligible_no_sides``).
    """
    by_player: dict[int, list[JsonObject]] = defaultdict(list)
    for row in player_rows:
        by_player[row["account_id"]].append(row)
    summaries = {
        account: summarize_player_rows(rows)
        for account, rows in by_player.items()
        if len(rows) >= TOP_PERFORMER_MIN_GAMES
    }
    performers = []
    for metric in TOP_PERFORMER_METRICS:
        ranked = sorted(
            (
                (summary[metric]["value"], summary["games"], account)
                for account, summary in summaries.items()
                if summary[metric]["value"] is not None
            ),
            key=lambda entry: (-entry[0], -entry[1], entry[2]),
        )
        for _, _, account in ranked[:TOP_PERFORMERS_PER_METRIC]:
            performers.append(
                {
                    "metric_id": metric,
                    "player": ctx.refs.player(account),
                    "team": ctx.refs.team(_last_team(ctx, by_player[account])),
                    "stat": summaries[account][metric],
                }
            )
    return performers


def _last_team(ctx: PageContext, rows: Sequence[JsonObject]) -> str | None:
    named = [r for r in rows if r["status"] == "eligible" and r["team_id"] is not None]
    if not named:
        return None
    latest = max(named, key=lambda r: (ctx.start_time[r["match_id"]], r["match_id"]))
    team_id: str = latest["team_id"]
    return team_id


def hero_picks(
    ctx: PageContext, hero_rows: Sequence[JsonObject], scope_matches: int
) -> list[JsonObject]:
    """``hero_pick_row`` per hero picked in ``hero_rows``, most picked first.

    ``scope_matches`` is the number of counted matches of the same scope (pick-rate
    denominator). Ties go to more wins, then the lower hero id.
    """
    by_hero: dict[int, list[JsonObject]] = defaultdict(list)
    for row in hero_rows:
        by_hero[row["hero_id"]].append(row)
    summaries = {hero: summarize_hero_rows(rows, scope_matches) for hero, rows in by_hero.items()}
    order = sorted(summaries, key=lambda h: (-summaries[h]["picks"], -summaries[h]["wins"], h))
    return [
        {
            "hero": ctx.refs.hero(hero),
            "pick_rate": summaries[hero]["pick_rate"],
            "win_rate": summaries[hero]["win_rate"],
        }
        for hero in order
    ]

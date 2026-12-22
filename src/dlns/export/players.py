"""``pages/players.json`` and ``pages/player/{account_id}.json``.

Players count every counted game, ``eligible`` and ``eligible_no_sides`` alike (plan section
11); team names appear only where the game is ``eligible``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence

from dlns.export.common import JsonObject, payload_base
from dlns.export.context import PageContext
from dlns.export.metrics import LOW_SAMPLE_GAMES, summarize_player_rows
from dlns.export.mvp import player_mvps

#: Default of the players list's minimum-games control (the low-sample threshold).
MIN_GAMES_DEFAULT = LOW_SAMPLE_GAMES


def players_page(ctx: PageContext, generated_at: str) -> JsonObject:
    """One row per player with a counted game: most games first, then most wins, then id."""
    rows = []
    for account, player_rows in ctx.player_rows().items():
        summary = summarize_player_rows(player_rows)
        rows.append(
            {
                "player": ctx.refs.player(account),
                "current_team": ctx.current_team(account),
                "games": summary["games"],
                "wins": summary["wins"],
                "win_rate": summary["win_rate"],
                "kda": summary["kda"],
                "souls_per_min": summary["souls_per_min"],
                "damage_per_min": summary["damage_per_min"],
                "low_sample": summary["low_sample"],
            }
        )
    rows.sort(key=lambda r: (-r["games"], -r["wins"], r["player"]["account_id"]))
    return payload_base("players", generated_at) | {
        "min_games_default": MIN_GAMES_DEFAULT,
        "rows": rows,
    }


def player_pages(ctx: PageContext, generated_at: str) -> Iterator[tuple[int, JsonObject]]:
    """One profile per player with a counted game."""
    mates = _teammates(ctx.facts.player)
    teams = _teams_by_match(ctx.facts.team)
    series_mvps = [mvp for record in ctx.series.values() if (mvp := record.mvp()) is not None]
    for account, rows in sorted(ctx.player_rows().items()):
        summary = summarize_player_rows(rows)
        yield (
            account,
            payload_base("player", generated_at)
            | {
                "player": ctx.refs.player(account),
                "current_team": ctx.current_team(account),
                "teams": [
                    s.as_json(ctx.refs, by="team") for s in ctx.spells if s.account_id == account
                ],
                "record": {key: summary[key] for key in ("games", "wins", "losses", "win_rate")},
                "mvps": player_mvps(rows, series_mvps, account),
                "averages": {
                    key: summary[key]
                    for key in (
                        "kda",
                        "kills_per_game",
                        "deaths_per_game",
                        "assists_per_game",
                        "souls_per_min",
                        "damage_per_min",
                        "healing_per_min",
                        "last_hits_per_min",
                    )
                },
                "hero_pool": _hero_pool(ctx, rows),
                "form": _form(ctx, rows),
                "teammates": _mates_rows(ctx, mates[account]),
                "match_history": _history(ctx, rows, teams),
            },
        )


def _hero_pool(ctx: PageContext, rows: Sequence[JsonObject]) -> list[JsonObject]:
    """Per hero played: most games first, then most wins, then hero id."""
    by_hero: dict[int, list[JsonObject]] = defaultdict(list)
    for row in rows:
        by_hero[row["hero_id"]].append(row)
    pool = []
    for hero, hero_rows in by_hero.items():
        summary = summarize_player_rows(hero_rows)
        pool.append(
            {
                "hero": ctx.refs.hero(hero),
                "games": summary["games"],
                "wins": summary["wins"],
                "win_rate": summary["win_rate"],
                "kda": summary["kda"],
                "souls_per_min": summary["souls_per_min"],
            }
        )
    pool.sort(key=lambda r: (-r["games"], -r["wins"], r["hero"]["hero_id"]))
    return pool


def _form(ctx: PageContext, rows: Sequence[JsonObject]) -> list[JsonObject]:
    """Per event played, oldest event first (chart order)."""
    by_event: dict[str, list[JsonObject]] = defaultdict(list)
    for row in rows:
        by_event[row["event_id"]].append(row)
    form = []
    for event_id in ctx.event_order():
        if event_id not in by_event:
            continue
        summary = summarize_player_rows(by_event[event_id])
        form.append(
            {
                "event": ctx.refs.event(event_id),
                "games": summary["games"],
                "win_rate": summary["win_rate"],
                "kda": summary["kda"],
            }
        )
    return form


def _teammates(rows: Sequence[JsonObject]) -> dict[int, dict[int, list[int]]]:
    """``{account: {mate: [games, wins]}}``: same side of the same counted match."""
    sides: dict[tuple[int, str], list[JsonObject]] = defaultdict(list)
    for row in rows:
        sides[(row["match_id"], row["side"])].append(row)
    mates: dict[int, dict[int, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for side_rows in sides.values():
        for row in side_rows:
            for other in side_rows:
                if other["account_id"] != row["account_id"]:
                    tally = mates[row["account_id"]][other["account_id"]]
                    tally[0] += 1
                    tally[1] += row["wins"]
    return mates


def _mates_rows(ctx: PageContext, mates: dict[int, list[int]]) -> list[JsonObject]:
    """Most games together first, then most wins, then account id."""
    order = sorted(mates, key=lambda a: (-mates[a][0], -mates[a][1], a))
    return [
        {"player": ctx.refs.player(a), "games": mates[a][0], "wins": mates[a][1]} for a in order
    ]


def _teams_by_match(team_rows: Sequence[JsonObject]) -> dict[tuple[int, str], tuple[str, str]]:
    """``(match, side) -> (team, opponent)`` for ``eligible`` matches (team facts rows)."""
    return {(r["match_id"], r["side"]): (r["team_id"], r["opponent_team_id"]) for r in team_rows}


def _history(
    ctx: PageContext,
    rows: Sequence[JsonObject],
    teams: dict[tuple[int, str], tuple[str, str]],
) -> list[JsonObject]:
    """Every counted game, newest first; ``team``/``opponent`` only for ``eligible`` games."""
    history = []
    for row in rows:
        team, opponent = teams.get((row["match_id"], row["side"]), (None, None))
        history.append(
            {
                "match_id": row["match_id"],
                "start_time": ctx.start_time[row["match_id"]],
                "event": ctx.refs.event(row["event_id"]),
                "team": ctx.refs.team(team),
                "opponent": ctx.refs.team(opponent),
                "side": row["side"],
                "hero": ctx.refs.hero(row["hero_id"]),
                "won": row["wins"] == 1,
                "kills": row["kills"],
                "deaths": row["deaths"],
                "assists": row["assists"],
                "net_worth": row["net_worth"],
                "duration_s": row["duration_s"],
            }
        )
    history.sort(key=lambda h: (h["start_time"], h["match_id"]), reverse=True)
    return history

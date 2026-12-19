"""``pages/heroes.json`` and ``pages/hero/{hero_id}.json``.

Heroes count every counted game, ``eligible`` and ``eligible_no_sides`` alike (plan section 11).
A hero banned but never picked in the scope still gets a row and a page (picks 0, win rate
unavailable). Ban rate is bans over the drafted matches of the scope; "banned by" names teams,
so it counts ``eligible`` games only (the banning side's team is known there).
Pick rate is matches with the hero over counted matches of the same scope (the list: every
counted match; a trend row: the matches of that patch or event). No page carries a side filter,
so the side rule of pick rate (PLAN-13) is the site's job (``summarizeHeroes``).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence

from dlns.export.common import JsonObject, payload_base
from dlns.export.context import PageContext
from dlns.export.metrics import summarize_hero_rows, summarize_player_rows

#: Games on a hero a player needs to be among its top players. Players rarely play one hero
#: ten times, so the season threshold of 10 would leave most heroes without top players; three
#: games keep one lucky game from topping the list.
TOP_PLAYER_MIN_GAMES = 3

#: Teams listed under "banned by" on a hero page.
BANNED_BY_LIMIT = 5

#: Recent matches listed on a hero page.
RECENT_MATCHES = 20


def _by[K](rows: Sequence[JsonObject], key: Callable[[JsonObject], K]) -> dict[K, list[JsonObject]]:
    """Rows grouped by ``key``, groups and rows in first-seen order."""
    grouped: dict[K, list[JsonObject]] = defaultdict(list)
    for row in rows:
        grouped[key(row)].append(row)
    return grouped


def _drafted(ctx: PageContext) -> int:
    """Matches in the scope with a recorded draft: the ban-rate denominator."""
    return sum(m["drafted"] for m in ctx.facts.scope_matches)


def _ban_counts(ctx: PageContext) -> dict[int, int]:
    """Bans per hero over the scope."""
    counts: dict[int, int] = defaultdict(int)
    for row in ctx.facts.ban_rows:
        counts[row["hero_id"]] += row["bans"]
    return counts


def _banned_by(ctx: PageContext, hero_id: int) -> list[JsonObject]:
    """Teams that banned the hero in eligible games: most bans, then team id; top 5."""
    counts: dict[str, int] = defaultdict(int)
    for row in ctx.facts.bans_by_team:
        if row["hero_id"] == hero_id and row["status"] == "eligible" and row["team_id"]:
            counts[row["team_id"]] += 1
    order = sorted(counts, key=lambda t: (-counts[t], t))[:BANNED_BY_LIMIT]
    return [{"team": ctx.refs.team(team), "bans": counts[team]} for team in order]


def heroes_page(ctx: PageContext, generated_at: str) -> JsonObject:
    """One row per hero picked or banned: most picks first, then most wins, then hero id."""
    scope_matches = len(ctx.facts.scope_matches)
    drafted = _drafted(ctx)
    bans = _ban_counts(ctx)
    picked = _by(ctx.facts.hero, lambda r: r["hero_id"])
    rows = []
    for hero in picked.keys() | bans.keys():
        s = summarize_hero_rows(
            picked.get(hero, []), scope_matches, bans=bans.get(hero, 0), drafted=drafted
        )
        rows.append(
            {
                "hero": ctx.refs.hero(hero),
                "picks": s["picks"],
                "wins": s["wins"],
                "bans": s["bans"],
                "pick_rate": s["pick_rate"],
                "ban_rate": s["ban_rate"],
                "win_rate": s["win_rate"],
                "kda": s["kda"],
                "souls_per_min": s["souls_per_min"],
                "damage_per_min": s["damage_per_min"],
                "low_sample": s["low_sample"],
            }
        )
    rows.sort(key=lambda r: (-r["picks"], -r["wins"], r["hero"]["hero_id"]))
    return payload_base("heroes", generated_at) | {
        "scope_matches": scope_matches,
        "drafted_matches": drafted,
        "rows": rows,
    }


def hero_pages(ctx: PageContext, generated_at: str) -> Iterator[tuple[int, JsonObject]]:
    """One profile per hero with a counted pick or ban."""
    scope = ctx.facts.scope_matches
    drafted = _drafted(ctx)
    bans = _ban_counts(ctx)
    by_hero = _by(ctx.facts.hero, lambda r: r["hero_id"])
    players_by_hero = _by(ctx.facts.player, lambda r: r["hero_id"])
    for hero_id in sorted(by_hero.keys() | bans.keys()):
        rows = by_hero.get(hero_id, [])
        s = summarize_hero_rows(rows, len(scope), bans=bans.get(hero_id, 0), drafted=drafted)
        yield (
            hero_id,
            payload_base("hero", generated_at)
            | {
                "hero": ctx.refs.hero(hero_id),
                "art": ctx.refs.hero_art(hero_id),
                "record": {
                    "picks": s["picks"],
                    "wins": s["wins"],
                    "losses": s["picks"] - s["wins"],
                    "bans": s["bans"],
                    "pick_rate": s["pick_rate"],
                    "ban_rate": s["ban_rate"],
                    "drafted_matches": drafted,
                    "win_rate": s["win_rate"],
                    "low_sample": s["low_sample"],
                },
                "banned_by": _banned_by(ctx, hero_id),
                "averages": {
                    key: s[key]
                    for key in ("kda", "souls_per_min", "damage_per_min", "healing_per_min")
                },
                "by_patch": _by_patch(ctx, rows, scope),
                "by_event": _by_event(ctx, rows, scope),
                "top_players_min_games": TOP_PLAYER_MIN_GAMES,
                "top_players": _top_players(ctx, players_by_hero.get(hero_id, [])),
                "recent_matches": _recent(ctx, players_by_hero.get(hero_id, [])),
            },
        )


def _trend_row(rows: Sequence[JsonObject], scope_matches: int) -> JsonObject:
    s = summarize_hero_rows(rows, scope_matches)
    return {
        "picks": s["picks"],
        "wins": s["wins"],
        "pick_rate": s["pick_rate"],
        "win_rate": s["win_rate"],
        "kda": s["kda"],
    }


def _by_patch(
    ctx: PageContext, rows: Sequence[JsonObject], scope: Sequence[JsonObject]
) -> list[JsonObject]:
    """Unknown patch first, then ``dimensions.patches`` order (oldest first)."""
    picks = _by(rows, lambda r: r["patch_id"])
    matches = _by(scope, lambda r: r["patch_id"])
    order = [None, *(p["patch_id"] for p in ctx.dimensions["patches"])]
    return [
        {"patch": ctx.refs.patch(patch)} | _trend_row(picks[patch], len(matches[patch]))
        for patch in order
        if patch in picks
    ]


def _by_event(
    ctx: PageContext, rows: Sequence[JsonObject], scope: Sequence[JsonObject]
) -> list[JsonObject]:
    """``dimensions.events`` order (oldest first)."""
    picks = _by(rows, lambda r: r["event_id"])
    matches = _by(scope, lambda r: r["event_id"])
    return [
        {"event": ctx.refs.event(event)} | _trend_row(picks[event], len(matches[event]))
        for event in ctx.event_order()
        if event in picks
    ]


def _top_players(ctx: PageContext, rows: Sequence[JsonObject]) -> list[JsonObject]:
    """Players with :data:`TOP_PLAYER_MIN_GAMES` games on the hero, most games first."""
    top = []
    for account, player_rows in _by(rows, lambda r: r["account_id"]).items():
        s = summarize_player_rows(player_rows)
        if s["games"] < TOP_PLAYER_MIN_GAMES:
            continue
        top.append(
            {
                "player": ctx.refs.player(account),
                "games": s["games"],
                "wins": s["wins"],
                "win_rate": s["win_rate"],
                "kda": s["kda"],
                "souls_per_min": s["souls_per_min"],
                "low_sample": s["low_sample"],
            }
        )
    top.sort(key=lambda r: (-r["games"], -r["wins"], r["player"]["account_id"]))
    return top


def _recent(ctx: PageContext, rows: Sequence[JsonObject]) -> list[JsonObject]:
    """The :data:`RECENT_MATCHES` newest games with the hero."""
    ordered = sorted(
        rows, key=lambda r: (ctx.start_time[r["match_id"]], r["match_id"]), reverse=True
    )
    return [
        {
            "match_id": row["match_id"],
            "start_time": ctx.start_time[row["match_id"]],
            "event": ctx.refs.event(row["event_id"]),
            "player": ctx.refs.player(row["account_id"]),
            "side": row["side"],
            "won": row["wins"] == 1,
            "kills": row["kills"],
            "deaths": row["deaths"],
            "assists": row["assists"],
            "net_worth": row["net_worth"],
            "duration_s": row["duration_s"],
        }
        for row in ordered[:RECENT_MATCHES]
    ]

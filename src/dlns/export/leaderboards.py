"""``pages/leaderboards.json``: player leaderboards per glossary metric, and single-game records.

Default scope only (all counted games, ``eligible`` and ``eligible_no_sides``, as for every
player stat). The site's leaderboards island recomputes other scopes and thresholds from
``facts/player_match.json`` with the same rules, which are:

- **Average** boards rank players with at least ``min_games_default`` games by the metric from
  :func:`dlns.export.metrics.summarize_player_rows` (the mirror of ``summarizePlayerRows``).
- **Total** boards rank every player by the sum of the metric's facts column over the rows
  that recorded it (no threshold).
- ``low_sample`` marks an entry whose ``n`` (the observations the value actually used: rows
  that recorded the stat, abandons left out of per-minute rates) is under
  ``LOW_SAMPLE_GAMES`` (10). It is separate from the ``min_games`` eligibility threshold, which
  counts games: a player with 10 games but damage recorded in 3 is ranked and flagged.
- ``mvps`` ranks players with at least one match MVP; ``estimated`` says how many of an entry's
  MVPs are estimates (:mod:`dlns.export.mvp`), and is ``None`` on every other board.
- A player whose value is unavailable is not ranked (never ranked as 0); the ranking counts
  them in ``unranked``.
- Order: value descending, then more games, then the lower account id. Ranks are standard
  competition ranks (equal values share a rank, the next rank skips).
- **Records** are single player-match values (match duration for ``duration``), highest
  first, ties by match id then account id; rows without the stat are counted in ``unrecorded``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from dlns.export.common import JsonObject, payload_base
from dlns.export.context import PageContext
from dlns.export.metrics import LOW_SAMPLE_GAMES, is_low_sample, summarize_player_rows

#: Default games threshold of the average boards (the low-sample threshold, plan section 11).
MIN_GAMES_DEFAULT = LOW_SAMPLE_GAMES

#: Players listed per board, and values per record.
TOP_N = 25
RECORDS_TOP_N = 10

#: ``(metric_id, name, summary field of the average or None, facts column of the total or
#: None, total label)``; average labels are the metric name.
BOARDS: tuple[tuple[str, str, str | None, str | None, str], ...] = (
    ("games", "Games", None, "games", "Games played"),
    ("win_rate", "Win rate", "win_rate", "wins", "Wins"),
    ("kda", "KDA", "kda", None, ""),
    ("souls_per_min", "Souls per minute", "souls_per_min", "net_worth", "Total souls"),
    ("damage_per_min", "Damage per minute", "damage_per_min", "damage", "Total damage"),
    ("healing_per_min", "Healing per minute", "healing_per_min", "healing", "Total healing"),
    ("mvps", "Match MVPs", None, "mvp", "MVPs"),
)

#: ``(record_id, name, unit, facts column)``; ``duration`` is one value per match.
RECORDS: tuple[tuple[str, str, str, str], ...] = (
    ("kills", "Most kills", "count", "kills"),
    ("deaths", "Most deaths", "count", "deaths"),
    ("assists", "Most assists", "count", "assists"),
    ("souls", "Most souls", "souls", "net_worth"),
    ("damage", "Most hero damage", "count", "damage"),
    ("healing", "Most healing", "count", "healing"),
    ("last_hits", "Most last hits", "count", "last_hits"),
    ("denies", "Most denies", "count", "denies"),
    ("duration", "Longest match", "seconds", "duration_s"),
    ("biggest_swing", "Biggest swing", "percentage_points", "swing_pp"),
    ("biggest_comeback", "Biggest comeback", "percent", "comeback"),
)

#: Records with one value per match (no player or hero).
MATCH_RECORDS = ("duration", "biggest_swing", "biggest_comeback")


def _ranked(
    candidates: list[tuple[float, int, int, JsonObject]], limit: int, ctx: PageContext
) -> list[JsonObject]:
    """Sort ``(value, games, account_id, entry)`` best first; keep ``limit``, ranked and named."""
    candidates.sort(key=lambda c: (-c[0], -c[1], c[2]))
    out: list[JsonObject] = []
    for position, (value, _, account, entry) in enumerate(candidates[:limit]):
        rank = position + 1
        if out and candidates[position - 1][0] == value:
            rank = out[-1]["rank"]
        who = {"player": ctx.refs.player(account), "current_team": ctx.current_team(account)}
        out.append({"rank": rank} | who | entry)
    return out


def _average(
    summaries: dict[int, JsonObject], field: str, ctx: PageContext, min_games: int, limit: int
) -> JsonObject:
    candidates = []
    unranked = 0
    for account, summary in summaries.items():
        if summary["games"] < min_games:
            continue
        metric = summary[field]
        if metric["value"] is None:
            unranked += 1
            continue
        is_rate = "denominator" in metric
        n = metric["denominator"] if is_rate else metric["n"]
        entry = {
            "games": summary["games"],
            "value": metric["value"],
            "n": n,
            "interval": metric["interval"] if is_rate else None,
            "low_sample": is_low_sample(n),
            "estimated": None,
        }
        candidates.append((metric["value"], summary["games"], account, entry))
    return {"entries": _ranked(candidates, limit, ctx), "unranked": unranked}


def _total(
    rows_by_player: dict[int, list[JsonObject]],
    column: str,
    ctx: PageContext,
    limit: int,
) -> JsonObject:
    candidates = []
    unranked = 0
    for account, rows in rows_by_player.items():
        recorded = [row[column] for row in rows if row[column] is not None]
        games = len(rows)
        if not recorded:
            unranked += 1
            continue
        total = sum(recorded)
        # A ranking of MVPs lists who has one, not everyone who has none.
        if column == "mvp" and total == 0:
            continue
        entry = {
            "games": games,
            "value": total,
            "n": len(recorded),
            "interval": None,
            "low_sample": is_low_sample(len(recorded)),
            "estimated": sum(row["mvp_estimated"] for row in rows) if column == "mvp" else None,
        }
        candidates.append((total, games, account, entry))
    return {"entries": _ranked(candidates, limit, ctx), "unranked": unranked}


def _record(
    rows: Sequence[JsonObject],
    column: str,
    ctx: PageContext,
    describe: Callable[[JsonObject], JsonObject],
    limit: int,
) -> tuple[list[JsonObject], int]:
    recorded = [row for row in rows if row[column] is not None]
    recorded.sort(key=lambda r: (-r[column], r["match_id"], r.get("account_id", 0)))
    out: list[JsonObject] = []
    for position, row in enumerate(recorded[:limit]):
        rank = position + 1
        if out and recorded[position - 1][column] == row[column]:
            rank = out[-1]["rank"]
        out.append(
            {
                "rank": rank,
                "value": row[column],
                "match_id": row["match_id"],
                "event": ctx.refs.event(row["event_id"]),
            }
            | describe(row)
        )
    return out, len(rows) - len(recorded)


def leaderboards_page(
    ctx: PageContext,
    generated_at: str,
    swings: Mapping[int, int | None] | None = None,
    comebacks: Sequence[JsonObject] = (),
) -> JsonObject:
    """Every board and record for the default scope, with the directories the site needs.

    ``swings`` maps a match to its largest win-probability swing in percentage points
    (:meth:`dlns.export.winprob.WinProbabilities.largest_swing_pp`); a match without one is
    unrecorded for ``biggest_swing``. ``comebacks`` are
    :func:`dlns.export.comebacks.match_comebacks` (team ids); a match without one (no win
    probability, or sides unknown) is unrecorded for ``biggest_comeback``.
    """
    comeback_by_match = {c["match_id"]: c for c in comebacks}
    rows_by_player = ctx.player_rows()
    summaries = {account: summarize_player_rows(rows) for account, rows in rows_by_player.items()}
    boards = []
    for metric_id, name, average_field, total_column, total_label in BOARDS:
        boards.append(
            {
                "metric_id": metric_id,
                "name": name,
                "average": None
                if average_field is None
                else {"label": name}
                | _average(summaries, average_field, ctx, MIN_GAMES_DEFAULT, TOP_N),
                "total": None
                if total_column is None
                else {"label": total_label} | _total(rows_by_player, total_column, ctx, TOP_N),
            }
        )

    players = ctx.facts.player
    matches: dict[int, JsonObject] = {}
    for row in players:
        matches.setdefault(row["match_id"], row)
    by_player: Callable[[JsonObject], JsonObject] = lambda row: {  # noqa: E731
        "player": ctx.refs.player(row["account_id"]),
        "hero": ctx.refs.hero(row["hero_id"]),
        "teams": None,
    }

    def by_match(record_id: str) -> Callable[[JsonObject], JsonObject]:
        def describe(row: JsonObject) -> JsonObject:
            c = comeback_by_match.get(row["match_id"]) if record_id == "biggest_comeback" else None
            return {"player": None, "hero": None, "teams": None if c is None else teams_of(c)}

        return describe

    def teams_of(c: JsonObject) -> JsonObject:
        return {"came_back": ctx.refs.team(c["came_back"]), "threw": ctx.refs.team(c["threw"])}

    records = []
    for record_id, name, unit, column in RECORDS:
        if record_id in MATCH_RECORDS:
            source: list[Any] = [
                {
                    "match_id": m,
                    "event_id": r["event_id"],
                    "duration_s": r["duration_s"],
                    "swing_pp": (swings or {}).get(m),
                    "comeback": comeback_by_match[m]["value"] if m in comeback_by_match else None,
                }
                for m, r in matches.items()
            ]
            entries, unrecorded = _record(source, column, ctx, by_match(record_id), RECORDS_TOP_N)
        else:
            entries, unrecorded = _record(players, column, ctx, by_player, RECORDS_TOP_N)
        records.append(
            {
                "record_id": record_id,
                "name": name,
                "unit": unit,
                "entries": entries,
                "unrecorded": unrecorded,
            }
        )

    return payload_base("leaderboards", generated_at) | {
        "min_games_default": MIN_GAMES_DEFAULT,
        "top_n": TOP_N,
        "records_top_n": RECORDS_TOP_N,
        "boards": boards,
        "records": records,
        "match_swings": [
            {"match_id": m, "value": swing}
            for m in sorted(matches)
            if (swing := (swings or {}).get(m)) is not None
        ],
        "match_comebacks": [
            {"match_id": c["match_id"], "value": c["value"]} | teams_of(c)
            for c in sorted(comebacks, key=lambda c: c["match_id"])
            if c["match_id"] in matches
        ],
        "players": [
            {"player": ctx.refs.player(a), "current_team": ctx.current_team(a)}
            for a in sorted(rows_by_player)
        ],
        "heroes": [ctx.refs.hero(h) for h in sorted({row["hero_id"] for row in players})],
    }

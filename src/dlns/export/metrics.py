"""Default-scope rates for page payloads: a line-for-line mirror of ``site/src/lib/metrics.ts``.

The page contracts (home, event, players, player, teams, team) carry display-ready numbers for
the default scope; other scopes are recomputed in the browser by ``metrics.ts`` from the facts
files. So that the two can never disagree, this module takes the *same facts rows* the export
writes and applies the *same formulas in the same order* (sums before division, the same Wilson
constant, the same unavailable reasons). Any change to a formula must be made in both files;
``tests/export/test_metrics.py`` pins the shared hand-computed values.

Rows are the dicts of the facts views (``v_player_match_facts``, ``v_team_match_facts``,
``v_hero_match_facts``) with their contract column names.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from typing import Any, TypedDict

from dlns.export.common import JsonObject

Row = dict[str, Any]

#: Default sample size below which a rate is flagged "low sample" (plan section 11).
LOW_SAMPLE_GAMES = 10

#: Default games a player needs to enter the percentile pool (plan section 11).
PERCENTILE_MIN_GAMES = 10

#: Two-sided 95% quantile of the standard normal distribution (same digits as metrics.ts).
WILSON_Z_95 = 1.959963984540054


def wilson(successes: int, n: int, z: float = WILSON_Z_95) -> tuple[float, float] | None:
    """Wilson score interval ``(low, high)``; ``None`` when ``n`` is 0."""
    if n <= 0:
        return None
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = p + z2 / (2 * n)
    margin = z * math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n))
    low = 0 if successes == 0 else max(0, (centre - margin) / denom)
    high = 1 if successes == n else min(1, (centre + margin) / denom)
    return low, high


def rate(
    numerator: int,
    denominator: int,
    *,
    low_sample_threshold: int | None = LOW_SAMPLE_GAMES,
    empty_reason: str = "no_games",
    interval: bool = True,
) -> JsonObject:
    """A ``defs.schema.json#/$defs/rate``: value, counts, 95% Wilson interval, low-sample flag."""
    if numerator < 0 or numerator > denominator:
        raise ValueError(f"rate needs 0 <= numerator <= denominator, got {numerator}/{denominator}")
    low_sample = low_sample_threshold is not None and denominator < low_sample_threshold
    if denominator == 0:
        return {
            "value": None,
            "numerator": numerator,
            "denominator": denominator,
            "interval": None,
            "low_sample": low_sample,
            "unavailable_reason": empty_reason,
        }
    bounds = wilson(numerator, denominator) if interval else None
    return {
        "value": numerator / denominator,
        "numerator": numerator,
        "denominator": denominator,
        "interval": None
        if bounds is None
        else {"low": bounds[0], "high": bounds[1], "level": 0.95},
        "low_sample": low_sample,
    }


def is_low_sample(games: int, threshold: int = LOW_SAMPLE_GAMES) -> bool:
    """True when a sample is too small to show a rate without a warning."""
    return games < threshold


def _sum(rows: Iterable[Row], pick: Callable[[Row], int]) -> int:
    total = 0
    for row in rows:
        total += pick(row)
    return total


def unavailable(reason: str, n: int = 0) -> JsonObject:
    """A ``stat`` with no value and the reason why."""
    return {"value": None, "n": n, "unavailable_reason": reason}


def kda(rows: Sequence[Row]) -> JsonObject:
    """``(Σ kills + Σ assists) / max(1, Σ deaths)``, n = rows."""
    if not rows:
        return unavailable("no_games")
    takedowns = _sum(rows, lambda r: r["kills"] + r["assists"])
    return {"value": takedowns / max(1, _sum(rows, lambda r: r["deaths"])), "n": len(rows)}


def per_minute(rows: Sequence[Row], column: str) -> JsonObject:
    """``Σ stat / (Σ duration_s / 60)`` over rows that recorded the stat and did not abandon."""
    if not rows:
        return unavailable("no_games")
    played = [row for row in rows if row.get("abandoned") != 1]
    if not played:
        return unavailable("not_applicable")
    total = 0
    seconds = 0
    used = 0
    for row in played:
        value = row[column]
        if value is None:
            continue
        total += value
        seconds += row["duration_s"]
        used += 1
    if used == 0:
        return unavailable("not_recorded")
    return {"value": total / (seconds / 60), "n": used}


def per_game(rows: Sequence[Row], column: str, empty_reason: str = "not_recorded") -> JsonObject:
    """Mean of a stat over the rows that recorded it."""
    if not rows:
        return unavailable("no_games")
    total = 0
    used = 0
    for row in rows:
        value = row[column]
        if value is None:
            continue
        total += value
        used += 1
    if used == 0:
        return unavailable(empty_reason)
    return {"value": total / used, "n": used}


def summarize_player_rows(
    rows: Sequence[Row], low_sample_threshold: int = LOW_SAMPLE_GAMES
) -> JsonObject:
    """``summarizePlayerRows``: every player metric from player-match rows of one scope."""
    games = _sum(rows, lambda r: r["games"])
    wins = _sum(rows, lambda r: r["wins"])
    return {
        "games": games,
        "wins": wins,
        "losses": games - wins,
        "win_rate": rate(wins, games, low_sample_threshold=low_sample_threshold),
        "kda": kda(rows),
        "kills_per_game": per_game(rows, "kills"),
        "deaths_per_game": per_game(rows, "deaths"),
        "assists_per_game": per_game(rows, "assists"),
        "souls_per_min": per_minute(rows, "net_worth"),
        "damage_per_min": per_minute(rows, "damage"),
        "healing_per_min": per_minute(rows, "healing"),
        "last_hits_per_min": per_minute(rows, "last_hits"),
        "denies_per_min": per_minute(rows, "denies"),
        "low_sample": is_low_sample(games, low_sample_threshold),
    }


def side_win_rates(
    rows: Sequence[Row], low_sample_threshold: int = LOW_SAMPLE_GAMES
) -> dict[str, JsonObject]:
    """``sideWinRates``: win rate on each side over team-match rows."""

    def for_side(side: str) -> JsonObject:
        played = [row for row in rows if row["side"] == side]
        return rate(
            _sum(played, lambda r: r["wins"]),
            _sum(played, lambda r: r["games"]),
            low_sample_threshold=low_sample_threshold,
        )

    return {"amber": for_side("amber"), "sapphire": for_side("sapphire")}


def summarize_team_rows(
    rows: Sequence[Row], low_sample_threshold: int = LOW_SAMPLE_GAMES
) -> JsonObject:
    """``summarizeTeamRows``: every team metric from team-match rows of one scope.

    Denominators: first guardian over ``first_guardian_decided`` games; mid boss control over
    all mid boss claims of the team's games (no interval: claims in a game are not independent);
    comeback rate over ``comeback_decided_wins``.
    """
    games = _sum(rows, lambda r: r["games"])
    wins = _sum(rows, lambda r: r["wins"])

    def when_played(reason: str) -> str:
        return "no_games" if games == 0 else reason

    return {
        "games": games,
        "wins": wins,
        "losses": games - wins,
        "win_rate": rate(wins, games, low_sample_threshold=low_sample_threshold),
        "kda": kda(rows),
        "souls_per_min": per_minute(rows, "net_worth"),
        "damage_per_min": per_minute(rows, "damage"),
        "healing_per_min": per_minute(rows, "healing"),
        "objective_damage_per_game": per_game(rows, "objective_damage"),
        "first_guardian_rate": rate(
            _sum(rows, lambda r: r["first_guardian"]),
            _sum(rows, lambda r: r["first_guardian_decided"]),
            low_sample_threshold=low_sample_threshold,
            empty_reason=when_played("not_destroyed"),
        ),
        "mid_boss_control": rate(
            _sum(rows, lambda r: r["mid_boss_claims"]),
            _sum(rows, lambda r: r["match_mid_boss_claims"]),
            low_sample_threshold=low_sample_threshold,
            empty_reason=when_played("not_applicable"),
            interval=False,
        ),
        "soul_lead_720": per_game(rows, "soul_lead_720", "no_snapshot"),
        "comeback_rate": rate(
            _sum(rows, lambda r: r["comeback_wins"]),
            _sum(rows, lambda r: r["comeback_decided_wins"]),
            low_sample_threshold=low_sample_threshold,
            empty_reason=when_played("not_applicable" if wins == 0 else "no_snapshot"),
        ),
        "side_split": side_win_rates(rows, low_sample_threshold),
        "low_sample": is_low_sample(games, low_sample_threshold),
    }


def ban_rate(bans: int, drafted: int) -> JsonObject:
    """``banRate``: bans / drafted matches in scope; unavailable (``no_draft``) without a draft.

    No low-sample threshold: the denominator is one number per scope, shared by every hero.
    """
    return rate(bans, drafted, low_sample_threshold=None, empty_reason="no_draft")


def summarize_hero_rows(
    rows: Sequence[Row],
    scope_matches: int,
    low_sample_threshold: int = LOW_SAMPLE_GAMES,
    *,
    bans: int = 0,
    drafted: int = 0,
) -> JsonObject:
    """``summarizeHeroRows``: every hero metric from hero-match rows of one scope.

    Pick rate = Σ picks / matches in scope, with no low-sample threshold (glossary). Ban rate =
    ``bans`` / ``drafted`` matches in scope (the caller counts both from the ban rows and the
    scope matches).
    """
    picks = _sum(rows, lambda r: r["picks"])
    wins = _sum(rows, lambda r: r["wins"])
    return {
        "picks": picks,
        "wins": wins,
        "bans": bans,
        "pick_rate": rate(picks, scope_matches, low_sample_threshold=None),
        "ban_rate": ban_rate(bans, drafted),
        "win_rate": rate(wins, picks, low_sample_threshold=low_sample_threshold),
        "kda": kda(rows),
        "souls_per_min": per_minute(rows, "net_worth"),
        "damage_per_min": per_minute(rows, "damage"),
        "healing_per_min": per_minute(rows, "healing"),
        "low_sample": is_low_sample(picks, low_sample_threshold),
    }


class PercentileSubject(TypedDict):
    """One member of a percentile population (``PercentileSubject`` in metrics.ts)."""

    games: int
    value: float | None


def percentile(
    subject: PercentileSubject,
    population: Sequence[PercentileSubject],
    min_games: int = PERCENTILE_MIN_GAMES,
) -> float | None:
    """``percentile``: 100 x rank / pool among members with ``min_games``+ games and a value.

    The rank counts from the bottom and tied values share the lower rank (1 + members strictly
    below), so only an untied maximum scores 100. ``population`` must include the subject. ``None``
    (unavailable) when the subject is below the threshold or has no value.
    """
    value = subject["value"]
    if subject["games"] < min_games or value is None:
        return None
    pool = below = tied = 0
    for other in population:
        other_value = other["value"]
        if other["games"] < min_games or other_value is None:
            continue
        pool += 1
        if other_value < value:
            below += 1
        elif other_value == value:
            tied += 1
    if tied == 0:
        raise ValueError("percentile: the population must include the subject")
    return 100 * (below + 1) / pool

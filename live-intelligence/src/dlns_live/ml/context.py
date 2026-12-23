"""Pre-game context features (contract §6.1): team strength and draft.

Everything here is computed from results **available strictly before** the match start, inside
the model bundle; the caller only supplies the ``context`` mapping (team ids, hero ids, start
time). A result becomes available when its game ends (``start + duration``), not at kickoff:
two overlapping games never see each other's result, and a cutoff equal to a game's own
kickoff (or a few seconds after it) never admits that game's result.

* :class:`TeamRatings` - Elo per registry team from league results, with optional decay of
  ratings towards the mean between games. Unknown or never-seen teams get the prior mean 0.
* :class:`HeroPrior` - league hero win rates (as a pick, by result) from earlier DLNS games,
  shrunk towards 50 %; the draft score is the mean hero logit of amber minus that of sapphire.
* :class:`RankedHeroPrior` - Eternus ranked hero win rates from weekly API aggregates of the
  weeks that ended before the match; also a late-game scaling proxy (win rate in games of 40+
  minutes minus win rate in games of at most 30 minutes).

All three are antisymmetric: swapping the sides negates every feature.
"""

from __future__ import annotations

import bisect
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

SIDES = ("amber", "sapphire")
WEEK_S = 7 * 86400
CONTEXT_KEYS = (
    "amber_team",
    "sapphire_team",
    "amber_heroes",
    "sapphire_heroes",
    "amber_bans",
    "sapphire_bans",
    "match_start_utc",
)


@dataclass(frozen=True)
class GameResult:
    """One league result. ``end`` (epoch seconds, start + duration) is when the result became
    known; ``None`` only for legacy (schema-3, pre-v4) bundle rows, which fall back to
    ``start`` exactly as those bundles were fitted."""

    start: int
    amber_team: str | None
    sapphire_team: str | None
    amber_heroes: tuple[int, ...]
    sapphire_heroes: tuple[int, ...]
    amber_won: bool
    end: int | None = None

    @property
    def available_at(self) -> int:
        """Epoch second from which the result may be used (replayed when ``< t``)."""
        return self.start if self.end is None else self.end

    def to_json(self) -> list[Any]:
        row = [
            self.start,
            self.amber_team,
            self.sapphire_team,
            list(self.amber_heroes),
            list(self.sapphire_heroes),
            int(self.amber_won),
        ]
        return row if self.end is None else [*row, self.end]

    @classmethod
    def from_json(cls, row: Sequence[Any]) -> GameResult:
        end = int(row[6]) if len(row) > 6 and row[6] is not None else None
        return cls(int(row[0]), row[1], row[2], tuple(row[3]), tuple(row[4]), bool(row[5]), end)


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


class _History:
    """Games sorted by result availability (end); ``state(t)`` replays the games whose result
    was available strictly before ``t`` (``available_at < t``), in that order (cached)."""

    def __init__(self, games: Sequence[GameResult]) -> None:
        self.games = sorted(
            games, key=lambda g: (g.available_at, g.start, g.amber_team or "", g.amber_won)
        )
        self.available = [g.available_at for g in self.games]
        self._cache: dict[int, Any] = {}

    def count_before(self, t: int) -> int:
        return bisect.bisect_left(self.available, t)

    def state(self, t: int) -> Any:
        n = self.count_before(t)
        if n not in self._cache:
            if len(self._cache) > 4096:
                self._cache.clear()
            self._cache[n] = self._replay(n)
        return self._cache[n]

    def _replay(self, n: int) -> Any:  # pragma: no cover - abstract
        raise NotImplementedError


class TeamRatings(_History):
    """Elo ratings (400-point logistic scale) from league games, decayed towards 0."""

    def __init__(
        self, games: Sequence[GameResult], k: float = 24.0, half_life_days: float | None = None
    ) -> None:
        super().__init__([g for g in games if g.amber_team and g.sapphire_team])
        self.k = k
        self.half_life_days = half_life_days

    def _decay(self, rating: float, since: int, now: int) -> float:
        if self.half_life_days is None or now <= since:
            return rating
        return rating * 0.5 ** ((now - since) / (86400.0 * self.half_life_days))

    def _replay(self, n: int) -> tuple[dict[str, float], dict[str, int], dict[str, int]]:
        ratings: dict[str, float] = {}
        last: dict[str, int] = {}
        played: dict[str, int] = {}
        for game in self.games[:n]:
            a, s = game.amber_team, game.sapphire_team
            assert a is not None and s is not None
            when = game.available_at  # the update happens when the result is known
            ra = self._decay(ratings.get(a, 0.0), last.get(a, when), when)
            rs = self._decay(ratings.get(s, 0.0), last.get(s, when), when)
            expected = 1.0 / (1.0 + 10.0 ** (-(ra - rs) / 400.0))
            delta = self.k * (float(game.amber_won) - expected)
            ratings[a], ratings[s] = ra + delta, rs - delta
            last[a] = last[s] = when
            played[a] = played.get(a, 0) + 1
            played[s] = played.get(s, 0) + 1
        return ratings, last, played

    def rating(self, team: str | None, t: int) -> tuple[float, int]:
        """``(rating, results known before t)``; ``(0.0, 0)`` for an unknown or new team."""
        if not team:
            return 0.0, 0
        ratings, last, played = self.state(t)
        if team not in ratings:
            return 0.0, 0
        return self._decay(ratings[team], last[team], t), played[team]

    def expected_log_loss(self, start: int | None = None, end: int | None = None) -> float:
        """Log loss of Elo's own pre-game expectation over games starting in ``[start, end)``."""
        total, n = 0.0, 0
        for game in self.games:
            if (start is not None and game.start < start) or (
                end is not None and game.start >= end
            ):
                continue
            ra, _ = self.rating(game.amber_team, game.start)
            rs, _ = self.rating(game.sapphire_team, game.start)
            p = 1.0 / (1.0 + 10.0 ** (-(ra - rs) / 400.0))
            p = min(max(p, 1e-9), 1 - 1e-9)
            total -= math.log(p) if game.amber_won else math.log(1 - p)
            n += 1
        return total / max(n, 1)


class HeroPrior(_History):
    """League hero win rates from earlier games, shrunk with ``shrink`` pseudo-wins/losses."""

    def __init__(self, games: Sequence[GameResult], shrink: float = 10.0) -> None:
        super().__init__([g for g in games if len(g.amber_heroes) and len(g.sapphire_heroes)])
        self.shrink = shrink

    def _replay(self, n: int) -> dict[int, tuple[int, int]]:
        counts: dict[int, list[int]] = {}
        for game in self.games[:n]:
            for heroes, won in (
                (game.amber_heroes, game.amber_won),
                (game.sapphire_heroes, not game.amber_won),
            ):
                for hero in heroes:
                    entry = counts.setdefault(hero, [0, 0])
                    entry[0] += int(won)
                    entry[1] += 1
        return {h: (w, g) for h, (w, g) in counts.items()}

    def hero_logit(self, hero: int, t: int) -> float:
        wins, games = self.state(t).get(hero, (0, 0))
        return _logit((wins + self.shrink) / (games + 2 * self.shrink))

    def score(self, amber: Sequence[int], sapphire: Sequence[int], t: int) -> float:
        a = sum(self.hero_logit(h, t) for h in amber) / len(amber)
        s = sum(self.hero_logit(h, t) for h in sapphire) / len(sapphire)
        return a - s


@dataclass
class RankedHeroPrior:
    """Eternus weekly hero aggregates: ``rows[window] = [(week_start, hero, wins, matches)]``."""

    rows: dict[str, list[tuple[int, int, int, int]]]
    weeks: int = 4
    shrink: float = 50.0
    min_matches: int = 2000  # games of all heroes in the window (12 hero rows per game)
    _cache: dict[tuple[str, tuple[int, ...]], dict[int, tuple[int, int]] | None] = field(
        default_factory=dict, repr=False
    )

    @classmethod
    def from_api(cls, payload: Mapping[str, Any], **kwargs: Any) -> RankedHeroPrior:
        rows = {
            window: [
                (int(r["bucket"]), int(r["hero_id"]), int(r["wins"]), int(r["matches"]))
                for r in entry["rows"]
            ]
            for window, entry in payload["windows"].items()
        }
        return cls(rows, **kwargs)

    def _window(self, window: str, t: int) -> dict[int, tuple[int, int]] | None:
        """Hero totals over the last ``weeks`` week buckets that ended at or before ``t``.

        None when the newest such week ended more than 14 days before ``t`` (stale or no data)
        or when the window holds fewer than ``min_matches`` games (a quarter of that for the
        short / long windows)."""
        buckets = sorted({row[0] for row in self.rows.get(window, [])})
        chosen = tuple(b for b in buckets if b + WEEK_S <= t)[-self.weeks :]
        if not chosen or t - (chosen[-1] + WEEK_S) > 2 * WEEK_S:
            return None
        key = (window, chosen)
        if key not in self._cache:
            wanted = set(chosen)
            totals: dict[int, list[int]] = {}
            hero_games = 0
            for week, hero, wins, matches in self.rows.get(window, []):
                if week in wanted:
                    entry = totals.setdefault(hero, [0, 0])
                    entry[0] += wins
                    entry[1] += matches
                    hero_games += matches
            ok = hero_games / 12 >= self.min_matches * (1 if window == "all" else 0.25)
            self._cache[key] = {h: (w, m) for h, (w, m) in totals.items()} if ok else None
        return self._cache[key]

    def _rate(self, totals: dict[int, tuple[int, int]], hero: int) -> float:
        wins, matches = totals.get(hero, (0, 0))
        return (wins + self.shrink) / (matches + 2 * self.shrink)

    def score(self, amber: Sequence[int], sapphire: Sequence[int], t: int) -> float | None:
        totals = self._window("all", t)
        if totals is None:
            return None
        a = sum(_logit(self._rate(totals, h)) for h in amber) / len(amber)
        s = sum(_logit(self._rate(totals, h)) for h in sapphire) / len(sapphire)
        return a - s

    def scaling(self, amber: Sequence[int], sapphire: Sequence[int], t: int) -> float | None:
        long, short = self._window("long", t), self._window("short", t)
        if long is None or short is None:
            return None

        def team(heroes: Sequence[int]) -> float:
            values = [self._rate(long, h) - self._rate(short, h) for h in heroes]
            return sum(values) / len(values)

        return team(amber) - team(sapphire)

    def to_json(self) -> dict[str, Any]:
        return {
            "rows": {w: [list(r) for r in rows] for w, rows in self.rows.items()},
            "weeks": self.weeks,
            "shrink": self.shrink,
            "min_matches": self.min_matches,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> RankedHeroPrior:
        rows = {w: [tuple(int(v) for v in r) for r in rs] for w, rs in data["rows"].items()}
        return cls(
            rows,  # type: ignore[arg-type]
            weeks=int(data["weeks"]),
            shrink=float(data["shrink"]),
            min_matches=int(data["min_matches"]),
        )


# -- context -> features -------------------------------------------------------------------


def _team(value: Any, known: set[str] | None) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value if known is None or value in known else None


def _heroes(value: Any) -> tuple[int, ...] | None:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return None
    if not isinstance(value, list | tuple) or len(value) != 6:
        return None
    if not all(isinstance(h, int) and not isinstance(h, bool) and h > 0 for h in value):
        return None
    return tuple(sorted(value))


CONTEXT_FEATURES = ("elo_diff", "draft_league", "draft_ranked", "draft_scaling")


@dataclass
class ContextModel:
    """Turns a §6.1 ``context`` mapping into antisymmetric pre-game features."""

    ratings: TeamRatings | None = None
    heroes: HeroPrior | None = None
    ranked: RankedHeroPrior | None = None
    known_teams: set[str] | None = None

    def features(self, context: Mapping[str, Any] | None) -> tuple[dict[str, float], list[str]]:
        """``(features, used context keys)``. A feature is absent when its inputs are."""
        out: dict[str, float] = {}
        used: list[str] = []
        if not context:
            return out, used
        start = context.get("match_start_utc")
        if (
            not isinstance(start, int | float)
            or isinstance(start, bool)
            or not math.isfinite(start)
        ):
            return out, used
        t = int(start)
        if self.ratings is not None:
            teams = [_team(context.get(f"{s}_team"), self.known_teams) for s in SIDES]
            if any(teams):
                ra, _ = self.ratings.rating(teams[0], t)
                rs, _ = self.ratings.rating(teams[1], t)
                out["elo_diff"] = (ra - rs) / 400.0
                used.extend(f"{s}_team" for s, team in zip(SIDES, teams, strict=True) if team)
        amber, sapphire = (
            _heroes(context.get("amber_heroes")),
            _heroes(context.get("sapphire_heroes")),
        )
        if amber and sapphire:
            if self.heroes is not None:
                out["draft_league"] = self.heroes.score(amber, sapphire, t)
            if self.ranked is not None:
                score = self.ranked.score(amber, sapphire, t)
                scaling = self.ranked.scaling(amber, sapphire, t)
                if score is not None:
                    out["draft_ranked"] = score
                if scaling is not None:
                    out["draft_scaling"] = scaling
            if any(k.startswith("draft_") for k in out):
                used.extend(("amber_heroes", "sapphire_heroes"))
        if out:
            used.append("match_start_utc")
        return out, used

    def restricted(self, before: int) -> ContextModel:
        """The same model with only the results available strictly before ``before`` (same
        parameters; the ranked prior holds no league result and is shared). Used to build
        cross-validation fitting inputs from the eligible past only."""
        ratings = heroes = None
        if self.ratings is not None:
            games = [g for g in self.ratings.games if g.available_at < before]
            ratings = TeamRatings(games, self.ratings.k, self.ratings.half_life_days)
        if self.heroes is not None:
            games = [g for g in self.heroes.games if g.available_at < before]
            heroes = HeroPrior(games, self.heroes.shrink)
        return ContextModel(ratings, heroes, self.ranked, self.known_teams)

    def to_json(self) -> dict[str, Any]:
        games: dict[tuple[Any, ...], GameResult] = {}
        for source in (self.ratings, self.heroes):
            if source is not None:
                for g in source.games:
                    games[tuple(g.to_json()[:3])] = g
        return {
            "games": [g.to_json() for g in sorted(games.values(), key=lambda g: g.start)],
            "elo": None
            if self.ratings is None
            else {"k": self.ratings.k, "half_life_days": self.ratings.half_life_days},
            "hero_prior": None if self.heroes is None else {"shrink": self.heroes.shrink},
            "ranked": None if self.ranked is None else self.ranked.to_json(),
            "known_teams": None if self.known_teams is None else sorted(self.known_teams),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ContextModel:
        games = [GameResult.from_json(row) for row in data["games"]]
        elo, hero = data.get("elo"), data.get("hero_prior")
        return cls(
            ratings=None
            if elo is None
            else TeamRatings(games, float(elo["k"]), elo.get("half_life_days")),
            heroes=None if hero is None else HeroPrior(games, float(hero["shrink"])),
            ranked=None
            if data.get("ranked") is None
            else RankedHeroPrior.from_json(data["ranked"]),
            known_teams=None if data.get("known_teams") is None else set(data["known_teams"]),
        )


def with_end_times(context: Any, snapshots: Any | None = None) -> Any:
    """``context`` with an ``end_time`` column (start + duration: when the result is known).

    Uses ``end_time`` or ``duration_s`` of ``context`` when present, otherwise ``duration_s`` of
    the snapshot rows (``snapshots``, one or more rows per match). Raises when a match has no
    duration: a result without an availability time must not be replayed."""
    frame = context.copy()
    if "end_time" not in frame.columns:
        if "duration_s" not in frame.columns:
            if snapshots is None or "duration_s" not in snapshots.columns:
                raise ValueError("context table has no end_time / duration_s; pass snapshots")
            durations = snapshots.groupby("match_id")["duration_s"].first()
            frame["duration_s"] = frame["match_id"].map(durations)
        frame["end_time"] = frame["start_time"] + frame["duration_s"]
    bad = frame["end_time"].isna() | (frame["end_time"] <= frame["start_time"])
    if bad.any():
        ids = frame.loc[bad, "match_id"].head(5).tolist()
        raise ValueError(f"{int(bad.sum())} context rows without a valid end time, e.g. {ids}")
    frame["end_time"] = frame["end_time"].astype("int64")
    return frame


def games_from_context_frame(frame: Any) -> list[GameResult]:
    """League results from a ``dlns_context`` table (one row per match) with ``end_time``
    (see :func:`with_end_times`)."""
    if "end_time" not in frame.columns:
        raise ValueError("context table needs end_time (result availability); see with_end_times")
    games = []
    for row in frame.itertuples(index=False):
        games.append(
            GameResult(
                start=int(row.start_time),
                amber_team=row.amber_team if isinstance(row.amber_team, str) else None,
                sapphire_team=row.sapphire_team if isinstance(row.sapphire_team, str) else None,
                amber_heroes=_heroes(row.amber_heroes) or (),
                sapphire_heroes=_heroes(row.sapphire_heroes) or (),
                amber_won=bool(row.label),
                end=int(row.end_time),
            )
        )
    return games


def context_of_row(row: Any) -> dict[str, Any]:
    """The §6.1 ``context`` mapping a live caller would pass, from a context-table row."""
    return {
        "amber_team": row.amber_team if isinstance(row.amber_team, str) else None,
        "sapphire_team": row.sapphire_team if isinstance(row.sapphire_team, str) else None,
        "amber_heroes": _heroes(row.amber_heroes),
        "sapphire_heroes": _heroes(row.sapphire_heroes),
        "match_start_utc": int(row.start_time),
    }

"""``pages/teams.json`` and ``pages/team/{team_id}.json``.

Team numbers use ``eligible`` games only: the team facts view holds no other status, and hero
picks are read from player rows of ``eligible`` games. Series records come from the registry's
series results (:mod:`dlns.export.standings`). Team bans likewise: ``eligible`` games only, where
the banning side's team is known.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence

import duckdb

from dlns.export.comebacks import team_games, team_summary
from dlns.export.common import JsonObject, fetch_dicts, payload_base
from dlns.export.context import PageContext
from dlns.export.metrics import LOW_SAMPLE_GAMES, rate, summarize_team_rows
from dlns.export.series import SeriesRecord
from dlns.export.standings import Record, records, series_winner_loser
from dlns.winprob.moments import Point

#: Heroes listed per team ban list.
BANS_LISTED = 5


class TeamPages:
    """Teams list and team profiles, for every team with an eligible game or a series."""

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        ctx: PageContext,
        win_series: Mapping[int, tuple[Point, ...]] | None = None,
    ) -> None:
        """``win_series`` is every match's win-probability series (``comebacks_and_throws``)."""
        self.ctx = ctx
        self.win_series = win_series or {}
        self.aliases: dict[str, list[JsonObject]] = defaultdict(list)
        for row in fetch_dicts(
            con,
            """
            SELECT team_id, alias, strftime(valid_from, '%Y-%m-%d') AS valid_from,
                   strftime(valid_to, '%Y-%m-%d') AS valid_to
            FROM team_alias ORDER BY team_id, team_alias.valid_from NULLS FIRST, alias
            """,
        ):
            team_id = row.pop("team_id")
            self.aliases[team_id].append(row)
        self.rows: dict[str, list[JsonObject]] = defaultdict(list)
        for row in ctx.facts.team:
            self.rows[row["team_id"]].append(row)
        self.series_records = records(ctx.series.values())
        teams = set(self.rows) | set(self.series_records)
        self.team_ids = sorted(teams, key=lambda t: (ctx.refs.team_name(t).casefold(), t))

    def _team_ref(self, team_id: str) -> JsonObject:
        """A known team's ref (team facts rows always name both teams)."""
        ref = self.ctx.refs.team(team_id)
        if ref is None:
            raise ValueError(f"no team ref for {team_id}")
        return ref

    def _record(self, team_id: str) -> JsonObject:
        summary = summarize_team_rows(self.rows[team_id])
        series = self.series_records.get(team_id, Record())
        return {
            "games": summary["games"],
            "wins": summary["wins"],
            "losses": summary["losses"],
            "win_rate": summary["win_rate"],
            "series_wins": series.series_wins,
            "series_losses": series.series_losses,
        }

    def _last_played(self, team_id: str) -> str | None:
        starts = [self.ctx.start_time[r["match_id"]] for r in self.rows[team_id]]
        return max(starts, default=None)

    def list_page(self, generated_at: str) -> JsonObject:
        """One row per team, by name."""
        rows = [
            {
                "team": self.ctx.refs.team(team_id),
                "aliases": sorted({a["alias"] for a in self.aliases[team_id]}),
                "record": self._record(team_id),
                "last_played": self._last_played(team_id),
            }
            for team_id in self.team_ids
        ]
        return payload_base("teams", generated_at) | {"rows": rows}

    def pages(self, generated_at: str) -> Iterator[tuple[str, JsonObject]]:
        """One profile per team."""
        for team_id in self.team_ids:
            rows = self.rows[team_id]
            summary = summarize_team_rows(rows)
            series = self._series(team_id)
            yield (
                team_id,
                payload_base("team", generated_at)
                | {
                    "team": self.ctx.refs.team(team_id),
                    "aliases": self.aliases[team_id],
                    "record": self._record(team_id),
                    "current_roster": self._current_roster(team_id),
                    "roster_history": [
                        s.as_json(self.ctx.refs, by="player")
                        for s in self.ctx.spells
                        if s.team_id == team_id
                    ],
                    "series": [record.summary(self.ctx.refs) for record in series],
                    "hero_pool": self._hero_pool(team_id),
                    "bans": self._bans(team_id),
                    "objective_habits": {
                        key: summary[key]
                        for key in (
                            "first_guardian_rate",
                            "mid_boss_control",
                            "soul_lead_720",
                            "objective_damage_per_game",
                            "comeback_rate",
                        )
                    },
                    "comebacks_and_throws": team_summary(
                        self.win_series, team_games(rows), self._team_ref
                    ),
                    "side_split": summary["side_split"],
                    "head_to_head": self._head_to_head(team_id, rows, series),
                },
            )

    def _series(self, team_id: str) -> list[SeriesRecord]:
        """The team's series, newest first; series not yet played come last."""
        mine = [
            r for r in self.ctx.series.values() if team_id in (r.series.team_a, r.series.team_b)
        ]
        played = sorted(
            (r for r in mine if r.first_start_time() is not None),
            key=lambda r: (r.first_start_time() or "", r.series.series_id),
            reverse=True,
        )
        unplayed = sorted(
            (r for r in mine if r.first_start_time() is None), key=lambda r: r.series.series_id
        )
        return played + unplayed

    def _current_roster(self, team_id: str) -> list[JsonObject]:
        """Players of the team's latest eligible game, with the games of their current spell."""
        rows = self.rows[team_id]
        if not rows:
            return []
        latest = max(rows, key=lambda r: (self.ctx.start_time[r["match_id"]], r["match_id"]))
        spells = [
            s
            for s in self.ctx.spells
            if s.team_id == team_id and s.last_match_id == latest["match_id"]
        ]
        spells.sort(key=lambda s: (-s.games, s.account_id))
        return [{"player": self.ctx.refs.player(s.account_id), "games": s.games} for s in spells]

    def _hero_pool(self, team_id: str) -> list[JsonObject]:
        """Heroes the team's players picked in eligible games: most picks first."""
        tally: dict[int, list[int]] = defaultdict(lambda: [0, 0])
        for row in self.ctx.facts.player:
            if row["status"] == "eligible" and row["team_id"] == team_id:
                tally[row["hero_id"]][0] += row["games"]
                tally[row["hero_id"]][1] += row["wins"]
        order = sorted(tally, key=lambda h: (-tally[h][0], -tally[h][1], h))
        return [
            {
                "hero": self.ctx.refs.hero(hero),
                "picks": tally[hero][0],
                "wins": tally[hero][1],
                "win_rate": rate(
                    tally[hero][1], tally[hero][0], low_sample_threshold=LOW_SAMPLE_GAMES
                ),
            }
            for hero in order
        ]

    def _bans(self, team_id: str) -> JsonObject:
        """Bans the team made and faced in its eligible drafted games; top 5, most bans first."""
        drafted = {
            m["match_id"]
            for m in self.ctx.facts.scope_matches
            if m["drafted"] and m["status"] == "eligible"
        }
        sides = {(r["match_id"], r["side"]) for r in self.rows[team_id]}
        made: dict[int, int] = defaultdict(int)
        against: dict[int, int] = defaultdict(int)
        games = {match_id for match_id, _ in sides} & drafted
        for ban in self.ctx.facts.bans_by_team:
            if ban["status"] != "eligible" or ban["match_id"] not in games:
                continue
            if (ban["match_id"], ban["side"]) in sides:
                made[ban["hero_id"]] += 1
            else:
                against[ban["hero_id"]] += 1

        def top(counts: dict[int, int]) -> list[JsonObject]:
            order = sorted(counts, key=lambda h: (-counts[h], h))[:BANS_LISTED]
            return [{"hero": self.ctx.refs.hero(hero), "bans": counts[hero]} for hero in order]

        return {"drafted_games": len(games), "made": top(made), "against": top(against)}

    def _head_to_head(
        self, team_id: str, rows: Sequence[JsonObject], series: Sequence[SeriesRecord]
    ) -> list[JsonObject]:
        """Per opponent: series record (counted results only) and eligible game record.

        Games come from the team facts, so ungrouped eligible games count too. Most games
        played first, then opponent name.
        """
        table: dict[str, Record] = defaultdict(Record)
        for row in rows:
            entry = table[row["opponent_team_id"]]
            entry.game_wins += row["wins"]
            entry.game_losses += row["games"] - row["wins"]
        for record in series:
            opponent = (
                record.series.team_b if record.series.team_a == team_id else record.series.team_a
            )
            entry = table[opponent]
            decided = series_winner_loser(record)
            if decided is not None:
                entry.series_wins += decided[0] == team_id
                entry.series_losses += decided[1] == team_id
        order = sorted(
            table,
            key=lambda t: (
                -(table[t].game_wins + table[t].game_losses),
                self.ctx.refs.team_name(t).casefold(),
                t,
            ),
        )
        return [
            {
                "opponent": self.ctx.refs.team(opponent),
                "series_wins": table[opponent].series_wins,
                "series_losses": table[opponent].series_losses,
                "game_wins": table[opponent].game_wins,
                "game_losses": table[opponent].game_losses,
            }
            for opponent in order
        ]

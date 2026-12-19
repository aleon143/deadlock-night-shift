"""``search/index.json``: every entity the global search can find, each with a page to link.

Players are those with a counted game (they have a player page) and are found by their display
name, their pinned Steam name and their account id. Teams are the teams list's teams, found by
display name and every registered alias (``team_aliases.csv``). Heroes are those picked in a
counted game, events every registered event (each has an event page), and matches every counted
match, found by match id. The site loads the entries into MiniSearch and builds each link from
``kind`` and ``id``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import duckdb

from dlns.export.common import SCHEMA_VERSION, JsonObject, fetch_dicts
from dlns.export.context import PageContext
from dlns.export.teams import TeamPages

#: Search kinds in the order the index lists them.
KINDS = ("player", "team", "hero", "event", "match")


def _entry(
    kind: str, id_: object, name: str, aliases: Iterable[str | None], detail: str | None
) -> JsonObject:
    others = sorted({a for a in aliases if a and a != name})
    return {"kind": kind, "id": str(id_), "name": name, "aliases": others, "detail": detail}


def search_index(
    con: duckdb.DuckDBPyConnection,
    ctx: PageContext,
    teams: TeamPages,
    steam_names: Mapping[int, str],
    generated_at: str,
) -> JsonObject:
    """The index document: entries grouped by kind, each kind in id order."""
    refs = ctx.refs
    entries: list[JsonObject] = []

    for account in sorted(ctx.player_rows()):
        name = refs.player(account)["name"]
        team = ctx.current_team(account)
        entries.append(
            _entry(
                "player",
                account,
                name,
                [steam_names.get(account), str(account)],
                None if team is None else team["name"],
            )
        )

    for team_id in sorted(teams.team_ids):
        name = refs.team_name(team_id)
        aliases = [a["alias"] for a in teams.aliases[team_id]]
        entries.append(_entry("team", team_id, name, aliases, None))

    # Same set as the hero pages: picked or banned in the scope.
    hero_ids = {row["hero_id"] for row in ctx.facts.hero} | {
        row["hero_id"] for row in ctx.facts.ban_rows
    }
    for hero_id in sorted(hero_ids):
        entries.append(_entry("hero", hero_id, refs.hero(hero_id)["name"], [], None))

    for event in fetch_dicts(
        con, "SELECT event_id, name, strftime(start_date, '%Y-%m-%d') AS d FROM event"
    ):
        entries.append(_entry("event", event["event_id"], event["name"], [], event["d"]))

    sides: dict[int, dict[str, str]] = {}
    for row in ctx.facts.team:
        sides.setdefault(row["match_id"], {})[row["side"]] = refs.team_name(row["team_id"])
    for match in ctx.facts.scope_matches:
        match_id = match["match_id"]
        event_name = refs.event(match["event_id"])["name"]
        teams_of = sides.get(match_id, {})
        detail = event_name
        if "amber" in teams_of and "sapphire" in teams_of:
            detail = f"{event_name} · {teams_of['amber']} vs {teams_of['sapphire']}"
        entries.append(_entry("match", match_id, f"Match {match_id}", [], detail))

    entries.sort(key=lambda e: (KINDS.index(e["kind"]), _id_key(e)))
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "kind": "search_index",
        "entries": entries,
    }


def _id_key(entry: JsonObject) -> tuple[int, str]:
    """Numeric ids in numeric order, slugs alphabetically."""
    text = str(entry["id"])
    return (int(text), "") if text.isdigit() else (0, text)

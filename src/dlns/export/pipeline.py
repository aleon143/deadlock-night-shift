"""Build every document, validate all of them, then write them.

Validation runs before the first write, so an export that breaks a contract leaves the
previous output untouched instead of half replaced.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import duckdb

from dlns.contracts import Contracts
from dlns.export.catalog import exports_index
from dlns.export.comebacks import match_comebacks, team_games
from dlns.export.common import JsonObject
from dlns.export.context import PageContext
from dlns.export.coverage import coverage_page
from dlns.export.elo import ratings_page
from dlns.export.events import event_pages, home_page
from dlns.export.facts import facts_documents, load_fact_rows, scope_dimensions
from dlns.export.glossary import glossary_page
from dlns.export.head_to_head import head_to_head_pages, series_pages
from dlns.export.hero_art import ART_SUBDIR, HeroArt
from dlns.export.heroes import hero_pages, heroes_page
from dlns.export.leaderboards import leaderboards_page
from dlns.export.match import MatchPages
from dlns.export.matches import matches_page
from dlns.export.players import player_pages, players_page
from dlns.export.refs import Refs
from dlns.export.search import search_index
from dlns.export.series import load_series
from dlns.export.source_notes import source_notes_page
from dlns.export.team_logos import LOGO_SUBDIR, TeamLogos
from dlns.export.teams import TeamPages
from dlns.export.winprob import WinProbabilities
from dlns.export.writer import remove_stale, render, write_atomic

#: Output subdirectories the exporter owns; stale ``*.json`` files there are removed. It also
#: owns the hero images (``hero_art.ART_SUBDIR``), where every stale file is removed.
OWNED_DIRS = ("facts", "pages", "search")


@dataclass(frozen=True)
class Document:
    """One file to export: its contract, the ids filling the contract's path, and its body."""

    contract: str
    body: JsonObject
    ids: Mapping[str, object] | None = None


def build_documents(
    con: duckdb.DuckDBPyConnection,
    generated_at: str,
    steam_names: Mapping[int, str],
    hero_art: HeroArt | None = None,
    team_logos: TeamLogos | None = None,
) -> Iterator[Document]:
    """Every document: the three facts files and every page payload.

    Pages with rates (home, event, players, player, heroes, hero, teams, team) carry them for
    the default scope only, computed by :mod:`dlns.export.metrics` from the same facts rows the
    facts files hold; the site recomputes other scopes from those files with ``metrics.ts``.
    ``hero_art`` and ``team_logos`` remember the images the documents refer to (none without them).
    """
    refs = Refs(con, steam_names, hero_art, team_logos)
    series = load_series(con)
    facts = load_fact_rows(con)
    dimensions = scope_dimensions(con)
    for contract, body in facts_documents(facts, dimensions, generated_at):
        yield Document(contract, body)
    yield Document("page-matches", matches_page(con, generated_at, refs, series, dimensions))
    win = WinProbabilities(con)
    for match_id, page in MatchPages(con, refs, series, win).pages(generated_at):
        yield Document("page-match", page, {"match_id": match_id})
    yield Document("page-coverage", coverage_page(con, generated_at, refs, series))
    yield Document("page-glossary", glossary_page(generated_at))
    yield Document("source-notes", source_notes_page(con, generated_at, refs))
    ctx = PageContext.load(con, refs, facts, series, dimensions)
    yield Document("page-home", home_page(con, ctx, generated_at))
    comebacks = match_comebacks(win.series_by_match, team_games(facts.team))
    for event_id, page in event_pages(con, ctx, generated_at, comebacks):
        yield Document("page-event", page, {"event_id": event_id})
    yield Document("page-players", players_page(ctx, generated_at))
    for account_id, page in player_pages(ctx, generated_at):
        yield Document("page-player", page, {"account_id": account_id})
    yield Document("page-heroes", heroes_page(ctx, generated_at))
    for hero_id, page in hero_pages(ctx, generated_at):
        yield Document("page-hero", page, {"hero_id": hero_id})
    teams = TeamPages(con, ctx, win.series_by_match)
    yield Document("page-teams", teams.list_page(generated_at))
    for team_id, page in teams.pages(generated_at):
        yield Document("page-team", page, {"team_id": team_id})
    for ids, page in head_to_head_pages(ctx, generated_at):
        yield Document("page-head-to-head", page, ids)
    for series_id, page in series_pages(ctx, generated_at):
        yield Document("page-series", page, {"series_id": series_id})
    yield Document(
        "page-leaderboards",
        leaderboards_page(
            ctx,
            generated_at,
            win.largest_swings_pp(),
            comebacks,
        ),
    )
    yield Document("page-ratings", ratings_page(ctx, generated_at))
    yield Document("search-index", search_index(con, ctx, teams, steam_names, generated_at))


def export(
    con: duckdb.DuckDBPyConnection,
    out_dir: Path,
    generated_at: str,
    steam_names: Mapping[int, str] | None = None,
    contracts: Contracts | None = None,
    hero_art: HeroArt | None = None,
    team_logos: TeamLogos | None = None,
) -> list[Path]:
    """Export every document into ``out_dir`` and return the written paths, sorted.

    With ``hero_art``, the documents refer to the pinned hero images and the export copies
    those images (only the ones this export refers to, even when ``hero_art`` was used for
    another export before) into ``out_dir/heroes/``; ``team_logos`` does the same for the team
    logos in ``out_dir/teams/``. They are binary files without a contract, so ``index.json``
    does not list them.

    Raises:
        dlns.contracts.ContractError: a document breaks its contract; nothing is written.
    """
    contracts = contracts or Contracts()
    # A fresh tracker per export: only the images this export's documents refer to are copied,
    # whatever the caller's instance was used for before (Codex hero-art r1, finding 1).
    hero_art = hero_art.fresh() if hero_art is not None else HeroArt()
    team_logos = team_logos.fresh() if team_logos is not None else TeamLogos()
    rendered: dict[Path, bytes] = {}
    catalogue: list[tuple[str, str, str]] = []
    for document in build_documents(con, generated_at, steam_names or {}, hero_art, team_logos):
        relative = contracts.export_path(document.contract, document.ids)
        contracts.validate(document.contract, document.body, target=relative)
        rendered[out_dir / relative] = render(document.body)
        catalogue.append((relative, document.contract, document.body["schema_version"]))
    index = exports_index(catalogue, contracts, generated_at)
    index_path = contracts.export_path("exports-index")
    contracts.validate("exports-index", index, target=index_path)
    rendered[out_dir / index_path] = render(index)
    # Read before the first write, so an unreadable image also leaves the output untouched.
    for relative, source in hero_art.files().items():
        rendered[out_dir / relative] = source.read_bytes()
    for relative, source in team_logos.files().items():
        rendered[out_dir / relative] = source.read_bytes()
    for path, data in rendered.items():
        write_atomic(path, data)
    remove_stale(out_dir, OWNED_DIRS, set(rendered))
    remove_stale(out_dir, (ART_SUBDIR, LOGO_SUBDIR), set(rendered), pattern="*")
    return sorted(rendered)

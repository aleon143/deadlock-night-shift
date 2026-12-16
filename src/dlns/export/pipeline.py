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
from dlns.export.common import JsonObject
from dlns.export.coverage import coverage_page
from dlns.export.facts import facts_documents, scope_dimensions
from dlns.export.glossary import glossary_page
from dlns.export.match import MatchPages
from dlns.export.matches import matches_page
from dlns.export.refs import Refs
from dlns.export.series import load_series
from dlns.export.writer import remove_stale, render, write_atomic

#: Output subdirectories the exporter owns; stale files there are removed.
OWNED_DIRS = ("facts", "pages")


@dataclass(frozen=True)
class Document:
    """One file to export: its contract, the ids filling the contract's path, and its body."""

    contract: str
    body: JsonObject
    ids: Mapping[str, object] | None = None


def build_documents(
    con: duckdb.DuckDBPyConnection, generated_at: str, steam_names: Mapping[int, str]
) -> Iterator[Document]:
    """Every rate-free document: the three facts files and the match, matches, coverage and
    glossary pages. Pages with rates are assembled by the site from the facts (plan section 7).
    """
    refs = Refs(con, steam_names)
    series = load_series(con)
    for contract, body in facts_documents(con, generated_at):
        yield Document(contract, body)
    yield Document(
        "page-matches", matches_page(con, generated_at, refs, series, scope_dimensions(con))
    )
    for match_id, page in MatchPages(con, refs, series).pages(generated_at):
        yield Document("page-match", page, {"match_id": match_id})
    yield Document("page-coverage", coverage_page(con, generated_at, refs, series))
    yield Document("page-glossary", glossary_page(generated_at))


def export(
    con: duckdb.DuckDBPyConnection,
    out_dir: Path,
    generated_at: str,
    steam_names: Mapping[int, str] | None = None,
    contracts: Contracts | None = None,
) -> list[Path]:
    """Export every document into ``out_dir`` and return the written paths, sorted.

    Raises:
        dlns.contracts.ContractError: a document breaks its contract; nothing is written.
    """
    contracts = contracts or Contracts()
    rendered: dict[Path, bytes] = {}
    for document in build_documents(con, generated_at, steam_names or {}):
        relative = contracts.export_path(document.contract, document.ids)
        contracts.validate(document.contract, document.body, target=relative)
        rendered[out_dir / relative] = render(document.body)
    for path, data in rendered.items():
        write_atomic(path, data)
    remove_stale(out_dir, OWNED_DIRS, set(rendered))
    return sorted(rendered)

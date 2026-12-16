"""The package contract loader: offline references, export paths and readable errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from dlns.contracts import ContractError, Contracts, json_pointer


def test_export_path_fills_placeholders(contracts: Contracts) -> None:
    assert contracts.export_path("facts-player-match") == "facts/player_match.json"
    assert contracts.export_path("page-match", {"match_id": 7}) == "pages/match/7.json"


def test_violation_names_contract_target_and_pointer(contracts: Contracts) -> None:
    doc = contracts.example("page-match")
    doc["sides"][1]["players"][0]["damage"] = {"value": 0, "unavailable_reason": "not_recorded"}
    with pytest.raises(ContractError) as caught:
        contracts.validate("page-match", doc, target="pages/match/152324662.json")
    error = caught.value
    assert error.contract == "page-match"
    assert error.pointer == "/sides/1/players/0/damage"
    assert str(error).startswith("page-match in pages/match/152324662.json at /sides/1/players/0")


def test_valid_document_passes(contracts: Contracts) -> None:
    contracts.validate("page-coverage", contracts.example("page-coverage"))


def test_json_pointer_escapes_tilde_and_slash() -> None:
    assert json_pointer(["a/b", "c~d", 0]) == "/a~1b/c~0d/0"
    assert json_pointer([]) == ""


def test_empty_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Contracts(tmp_path)

"""``percentile`` in Python and in ``metrics.ts`` reproduce the same shared cases.

``site/tests/fixtures/percentile-parity.json`` holds populations (real souls/min, win rate, KDA
and deaths of the site fixture's players, plus hand-made edge cases) with the percentile of each
member. This test checks the Python mirror against ``expected``;
``site/tests/payload-parity.test.ts`` checks ``metrics.ts`` against the same numbers, so the two
implementations cannot drift.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dlns.export.metrics import percentile

CASES_PATH = Path(__file__).resolve().parents[2] / "site/tests/fixtures/percentile-parity.json"

#: Set to 1 to rewrite ``expected`` from the Python implementation instead of comparing.
UPDATE_ENV = "DLNS_UPDATE_FIXTURES"


def _computed(case: dict[str, Any]) -> list[float | None]:
    population = case["population"]
    return [percentile(member, population, case["min_games"]) for member in population]


def test_python_percentile_reproduces_the_shared_cases() -> None:
    document = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if os.environ.get(UPDATE_ENV) == "1":
        for case in document["cases"]:
            case["expected"] = _computed(case)
        CASES_PATH.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    cases = document["cases"]
    assert len(cases) >= 5
    for case in cases:
        assert _computed(case) == case["expected"], case["name"]


def test_shared_cases_cover_ties_thresholds_and_missing_values() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    expected = [value for case in cases for value in case["expected"]]
    assert None in expected  # below the threshold or no value
    assert 100 in expected  # the best of a pool
    tied = [
        case
        for case in cases
        if any(
            m["value"] is not None
            and m["games"] >= case["min_games"]
            and sum(o["value"] == m["value"] for o in case["population"]) > 1
            for m in case["population"]
        )
    ]
    assert tied, "no case has tied values"

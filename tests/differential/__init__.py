"""Differential test of the formula module (plan section 7, "Filtering model").

DuckDB SQL computes every metric for a list of scopes over a toy database and writes the
results, with the facts rows they were computed from, to ``site/tests/fixtures/differential.json``.
Vitest then recomputes the same numbers with ``site/src/lib/metrics.ts`` from those rows. The SQL
here is a reference implementation for this test only; production formulas live in ``metrics.ts``.
"""

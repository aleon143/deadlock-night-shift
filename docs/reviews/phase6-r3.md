# Phase 6 — Round 3 review

**No P2+ findings.** All six round 2 findings are resolved. Two P3 test coverage gaps remain.

Reviewed `main...HEAD` at `503d6b6`, limited to the requested changes.

## Round 2 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| P6-2b | **Resolved** | `tools/refresh_assets.py:157–163` checks the resulting pinned names before writing. Mocked responses losing 396 names or one name both produced zero write attempts. |
| P6-7b | **Resolved** | `site/scripts/lhci-median.mjs:3–7` averages the middle pair. Verified agreement with LHCI across six samples, including `[2000, 2800]` → 2400 ms. |
| P6-9b | **Resolved** | `site/e2e/j2-matches-filters.spec.ts:71–83` requires exactly one visible match anchor per row, distinct IDs and membership in the expected newest 25. |
| P6-10b | **Resolved** | `DataTable.svelte:309–311` and `match/[id].astro:368–370` apply the focus-ring token with sufficient specificity. Confirmed both rules in compiled output. The QA sweep compares focused and unfocused styles. |
| P6-11 | **Resolved** | `MatchesExplorer.svelte:123–125,152–157` and `PlayersExplorer.svelte:91–99,150–155` identify incomplete results and display recovery guidance. Both mounted components retained their subset and exposed zero sort buttons after HTTP 503. |
| P6-12 | **Resolved** | `DataTable.svelte:72–79` resets pagination on filter-key changes. Both mounted explorers preserved page 2 and its first row after deferred completion. Changing a filter returned each to page 1. |

## New findings

### P3 — J2 accepts matches in the wrong order

`site/e2e/j2-matches-filters.spec.ts:83`

Converting both ID arrays to sets discards the ordering that the test describes.

**Evidence:** The fixture expects `[40937186, 39915107]`. I verified that the current Playwright assertion accepts `[39915107, 40937186]`.

**Smallest fix:** Replace the final assertion with `expect(ids).toEqual(expected)`.

### P3 — The deferred players journey accepts an empty-state row

`site/e2e/list-deferred-rows.spec.ts:25`

The first `tbody tr` can be the empty-state placeholder, so the assertion does not establish that embedded player rows remain usable after a failed request.

**Evidence:** The fixture contains 55 players, with a maximum of seven games and a default threshold of ten. Its rendered table displays “No players in this scope” and contains zero player links. The visibility assertion accepts that row.

**Smallest fix:** Assert a visible player link in the existing synthetic 120-player failure test. Keep the fixture journey’s empty-state coverage.

## Verification

- Exercised both Svelte explorers in memory with delayed, successful and failed requests.
- Verified pagination preservation, subsequent filter resets and sorting availability.
- Exercised the Steam guard with all 396 pinned accounts and intercepted writes.
- Compared the shared median helper against the installed LHCI assertion library.
- Inspected compiled focus styles and fixture output.

I did not rerun the complete Playwright suite or Lighthouse collection. The review was read-only. No files were modified.

**Recommendation:** Clean at the project's P2+ merge threshold. The two P3 findings are non-blocking.
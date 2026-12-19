## Round 2 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| VR-9 · P2 | Resolved | `LeaderboardsExplorer.svelte:180–183,257` supplies the unfiltered record maximum. The committed helpers reproduce 11 ÷ 16 = 68.75% on the fixture. |
| VR-10 · P2 | Resolved | `DataTable.svelte:718–725` restricts ellipsis to links and allows plain labels to wrap. The AUSKR patch label measures approximately 182px, with both parts fitting separately within the 168.75px phone cap. |
| VR-11 · P2 | Resolved | `visual-refresh-layout.spec.ts:39–56` checks intrinsic text width before asserting absence of truncation. `WORK IN PROGRESS` measures approximately 140px against 136.75px available. Sticky-width and Games-column assertions remain. |

## New finding

### VR-12 · P2 — Records regression test fails against the full export

`site/e2e/entity-links.spec.ts:74–75`

The test hardcodes the fixture's 68.75% bar width, although `playwright.qa.config.ts` also runs it against the full export.

**Evidence.** Running `scopedRows`, `recordsFromRows` and `barWidth` against both datasets produced:

| Dataset | APAC maximum | Global maximum | Correct width |
|---|---:|---:|---:|
| Committed fixture | 11 | 16 | 68.75% |
| Full export | 11 | 32 | 34.375% |

Both datasets identify match `152324662` as the APAC leader. The correct full-export rendering fails the new assertion.

**Smallest fix.** Derive the expected percentage from the selected dataset's unfiltered kills maximum and APAC maximum using `fixture()` from `journey-utils.ts`.

Reviewed exactly `git diff 139567b 66a50da`. Verification used source inspection, project helpers and bundled font measurements. Playwright was not run. No files were modified.
## Round 2 verdicts

- **Resolved — Percentile glossary.** `src/dlns/export/glossary.json:300` and `site/tests/fixtures/data/pages/glossary.json:209` correctly describe 10 games as the adjustable default. Regression coverage at `site/e2e/j8-compare.spec.ts:38–47`.
- **Resolved — Events exclusions.** `site/src/pages/events/index.astro:22` explicitly includes unavailable games, matching `site/src/lib/entity-tables.ts:381`. Both regression assertions were updated.

## New finding

### P2 — Leaderboard totals link to incorrect formulas

`site/src/components/LeaderboardsExplorer.svelte:222` binds the glossary link to `board.metric_id` regardless of ranking mode. Total rankings sum raw values, as defined in `site/src/lib/leaderboards-model.ts:35–41,150–170`.

**Evidence.** Reproduced against the built component and fixtures:

- `?metric=win_rate&mode=total` displays 4 wins but links to `#win_rate`, which defines 4/7 (57.1%).
- `?metric=souls_per_min&mode=total` displays 273,903 souls but links to `#souls_per_min`, whose formula yields 1,204.7 souls/min.

Damage and healing totals have the same defect.

**Smallest fix.** Extend the four relevant glossary entries to explain their total-mode calculations, refresh the fixture and add total-mode regression assertions.

**Verification:** All 489 site unit tests passed with dependency prebundling disabled for read-only execution. I did not rerun Playwright.
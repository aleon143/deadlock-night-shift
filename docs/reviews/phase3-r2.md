## Earlier findings

| ID | Severity | Verdict | Evidence |
|---|---|---|---|
| P3-1 | P1 | Resolved | `matches-list.ts:270–277` aligns scores with Amber/Sapphire and labels unknown sides. Three regression cases cover both orders and missing sides. |
| P3-2 | P1 | Resolved | `deploy.yml:38–52` fetches full history, compares the entire push, and conservatively syncs when the previous SHA is unavailable. |
| P3-3 | P1 | Resolved | `deploy.yml:77–79` uploads archived payloads after successful initialization even when ingestion fails. The original failure still blocks deployment. |
| P3-4 | P2 | Resolved | `PlayersExplorer.svelte:57–68` derives the displayed state from the current scope. The Playwright regression covers failed requests followed by reset. |
| P3-5 | P2 | Resolved | `astro.config.mjs:30–32` removes the destination before copying fixture data. The regression checks that a production-only payload returns 404. |

## New findings

**P2 — Deployment fixes lack committed regression tests**  
`.github/workflows/deploy.yml:49,78`

Both synchronization fixes lack repeatable repository tests, contrary to AGENTS.md’s regression-test requirement.

**Evidence.** `f80c3ab` adds tests for the three site fixes only. The review log records scratch-repository testing for P3-2, and no committed test exercises either workflow condition.

**Smallest fix.** Add regression tests covering a multi-commit push with an earlier registry change, unavailable previous SHA, and failed ingestion after successful archive initialization. Verify that archive upload runs while deployment remains blocked.

Review was read-only. I inspected the diff and regression code without executing the test suites.
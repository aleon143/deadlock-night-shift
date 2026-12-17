### P1 — Series scores can appear reversed in the matches table
`site/src/lib/matches-list.ts:283`

The table displays teams in Amber–Sapphire order but scores in registry team A–B order, without identifying which team owns each score.

**Evidence.** The full export contains 171 matches with reversed team order and unequal series scores. Match `143765824` displays Leviathan, Buff Enjoyers, `1–2`, although Leviathan won `2–1`.

**Smallest fix.** Align scores with the displayed sides when known. Otherwise label the scores with their team names. Add a regression test covering reversed sides.

### P1 — Multi-commit pushes can skip registry synchronization
`.github/workflows/deploy.yml:45`

The workflow checks only `HEAD~1..HEAD`. A push containing a registry change followed by a code-only commit selects `sync=none`, contrary to §10. Newly registered games can remain unfetched until the weekly run.

**Evidence.** With commits A → B → C, where B changes `data/nightshift/games.csv` and C changes documentation, the workflow compares B against C and misses the registry change.

**Smallest fix.** Fetch sufficient history and compare `github.event.before` against `github.sha`, handling an all-zero before SHA. Test a multi-commit push.

### P1 — A failed enrichment can discard newly fetched archive files
`.github/workflows/deploy.yml:64–66`

Archive upload happens after both ingest commands in a fail-fast shell step. If either command fails after writing payloads, the runner is discarded without uploading them.

**Evidence.** `src/dlns/ingest/sync.py:234–241` archives payloads before enrichment. An enrichment failure or nonzero `reenrich` exit prevents `tools/archive_release.sh push` from running.

**Smallest fix.** Move archive upload into a separate step that runs after a sync attempt even when enrichment fails, provided archive initialization succeeded. Preserve the original failure and prevent deployment. Test the failure path.

### P2 — Resetting player filters cannot recover from a failed facts request
`site/src/components/PlayersExplorer.svelte:64–81`

Returning to the default scope leaves the explorer in its previous loading or error state, even though the default rows are already available.

**Evidence.** Block `facts/player_match.json`, select an event, then reset filters. `ensureFacts()` returns immediately for the default scope, leaving `status` as `error`. The template continues rendering `ErrorState`.

**Smallest fix.** Render loading and error states only for nondefault scopes, and guard against stale requests updating the active view. Add a Playwright regression test for failure followed by reset.

### P2 — Fixture builds retain production-only JSON files
`site/astro.config.mjs:26–28`

The fixture integration recursively overlays `dist/data/` after Astro copies `public/`. Files absent from the fixture remain in the output, making fixture builds dependent on the local production export.

**Evidence.** This checkout has 535 production match payloads and 15 fixture matches. Recursive copying overwrites matching paths but leaves the other 520 production match payloads available in the fixture build.

**Smallest fix.** Replace the generated `dist/data/` directory before copying an alternate `DLNS_DATA_DIR`. Add a build regression test asserting that production-only payloads are absent.
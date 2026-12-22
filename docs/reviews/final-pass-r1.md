# Final quality pass, review round 1

Reviewer: an independent Claude agent (Codex was out of usage until 20:05; owner decision
2026-12-21). Range: `b72b96b..71db7e2`. Verdict: 2 findings at P2 or higher.

- **P2-1, matches table on phones shows only one team** (`site/src/lib/matches-list.ts`): hiding
  Event did not bring the Sapphire team on screen at any width from 320 to 430 px (375 px: the
  table ends at 359, Sapphire starts at 356). The test asserted only the Amber team.
- **P2-2, an opened "+N more" hero pool is one line thousands of pixels wide**
  (`site/src/components/DataTable.svelte`): the phone `nowrap` rule also matched the nested list
  (`/series/ns-week-01-eu-challenger/`, 375 px: table 1,206 px closed, 4,743 px open).
- **P3-1, `docs/performance.md` contradicts itself**: known gap 3 (heading order) is fixed by this
  change, and the load-time JS figure is out of date.
- **P3-2, `/events/` still goes from h1 to h3** (`site/src/pages/events/index.astro`).

Checked without a defect: Compare state paths, absolute preview URLs under the base path, folded
active filters (shown as a scope pill), sideways scroll on 432 page loads, other users of
`MATCH_COLUMNS`, Coverage's newest game, the tests skipped on a full export.

# Tidy review, round 1 (independent Claude agent, at the owner's request)

Commit 43d7c9b against `origin/main`. Compared the built HTML of 1,588 pages with the export.

## Findings

- **P2** `site/src/pages/match/[id].astro:141`: 144 matches of one-game series lost their series link
  and game number. The header left both to the series strip, which only renders for two or more games.
- **P2** `site/src/pages/index.astro:260`: runners-up in Top performers lost their sample size even
  where it differs from the leader's (Healing/min: 2 against 3 games).
- **P3** `site/src/pages/index.astro:487`, `site/tests/entity-tables.test.ts:38`: unused CSS rule, blank import line.
- **P3** `site/src/components/PageHeader.astro:67`: empty label paragraph on 5 series pages.
- **P3** `site/src/lib/entity-tables.ts` (`cardMeta`): cards of 8 regionless series no longer say "No region".

Findings: 2 at P2 or higher.

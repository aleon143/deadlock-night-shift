# Clearer Winners on Result Cards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make each winner obvious at a glance on the home "Latest results" cards, the series cards and the match page Series strip.

**Architecture:** A headless helper in `site/src/lib/entity-tables.ts` decides each team's outcome (won, lost or none), whether the result was awarded, and each game line's winner text. The three templates render one shared treatment from it:
- a `ResultTag` component (Win or Awarded);
- the loser dimmed;
- the winner's score number bright;
- an accent edge on the winner's side;
- game-line winner text in normal colour.

**Tech Stack:** Astro + Svelte 5, TypeScript, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-19-clearer-winners-design.md`

## Global Constraints

- Work only in `/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/winners` (branch `winners-clearer`). Never use bare `git stash`, `pkill` or `git clean`. Add files by path.
- Site-only change: no contract, export or Python change.
- Only §13 tokens (`site/src/styles/tokens.css`) and gallery components. Any new component goes in `/dev/components`.
- Tag copy is exactly `Win`, or `Awarded` when `result_source === 'awarded'`.
- No winner (tie, in progress, scheduled, unresolved, completed without a counted result, or `result_source === 'none'`): no tag, no dimming, no edge.
- Colour is never the only cue. The tag text and the dimming carry the meaning. The existing "X won" result text stays in the accessibility tree.
- The loser's dimmed name uses the muted text token and keeps ≥ 4.5:1 contrast on the card surface.
- After Playwright runs, revert `site/docs/gallery.png`.
- Checks: `cd site && npm run check && npm run lint && npm test && npm run test:e2e`.

## Review Focus

1. A series with a winner but `result_source === 'none'` must show no tag and no dimming, on both card types (the home card currently keys off `winner` alone). Test in Task 1 (`seriesOutcome`).
2. An awarded series with a 0–0 score must show the `Awarded` tag on the winner and dim the loser. Test in Task 1, plus a gallery example in Task 2.
3. A game line whose game has no team winner but a winning side (`eligible_no_sides`) keeps the "Amber won"/"Sapphire won" text in normal colour. Test in Task 1 (`gameLinks`).
4. The current game in the match page Series strip (not a link) gets the same winner treatment as linked games. Test in Task 2 (e2e).
5. At 375 px, long team names plus the tag must wrap without overflowing the card. Test in Task 2 (e2e `scrollWidth`).

---

### Task 1: Outcome helpers

**Files:**
- Modify: `site/src/lib/entity-tables.ts` (`seriesOutcome`, `SeriesView`, `GameLink`, `gameLinks`, `seriesView`)
- Test: `site/tests/entity-tables.test.ts`

**Interfaces:**
- Produces:
  - `export type Outcome = 'won' | 'lost' | 'none'`.
  - `export function seriesOutcome(series: Pick<SeriesSummary, 'team_a' | 'team_b' | 'winner' | 'result_source'>): { a: Outcome; b: Outcome; awarded: boolean }`. The result is `none`/`none` unless `winner` is set and `result_source !== 'none'`; `awarded` is `result_source === 'awarded'` and only true when there is a winner.
  - `SeriesView.teamA`/`teamB` gain `outcome: Outcome`. Keep `won`, equal to `outcome === 'won'`. `SeriesView` gains `awarded: boolean`.
  - `GameLink` gains `winner: string | null` (the "X won" or "Amber won" text, or null) and `rest: string` (the remaining detail parts joined by ` · `). `detail` stays unchanged for existing callers.

- [ ] **Step 1: Failing tests** in `site/tests/entity-tables.test.ts`:
  - `seriesOutcome` with winner = team_b and `result_source: 'played'` → `{a: 'lost', b: 'won', awarded: false}`.
  - The same with `result_source: 'awarded'` → `awarded: true`.
  - Winner set with `result_source: 'none'` → `{a: 'none', b: 'none', awarded: false}` (Review Focus 1).
  - No winner → all `none`.
  - Awarded 0–0 → `b: 'won'`, `awarded: true` (Review Focus 2).
  - `seriesView` exposes `teamA.outcome`, `teamB.outcome` and `awarded`.
  - `gameLinks`:
    - a team winner gives `winner: 'Leviathan won'` and `rest: '29:47'`;
    - an `eligible_no_sides` game with `winning_side: 'amber'` gives `winner: 'Amber won'` (Review Focus 3);
    - a forfeit game gives `winner: null` and `rest` containing its status text.
  - Check the actual `result_source` enum values in `site/src/lib/contracts.gen.ts` and use them.
- [ ] **Step 2:** `cd site && npx vitest run tests/entity-tables.test.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement per the Interfaces above.
- [ ] **Step 4:** Run the same command. Expected: PASS. Then `npm run check`.
- [ ] **Step 5:** Commit.

### Task 2: The winner treatment on the three surfaces

**Files:**
- Create: `site/src/components/ResultTag.astro` (props `awarded: boolean`; renders `Win` or `Awarded`, styled like the existing `SideBadge` "Won" tag)
- Modify:
  - `site/src/components/SeriesList.astro`;
  - `site/src/pages/index.astro` (home "Latest results": use `seriesOutcome`; replace the ✓ with `ResultTag`);
  - `site/src/pages/match/[id].astro` (Series strip game lines);
  - `site/src/pages/dev/components.astro` (gallery: a won card, an awarded 0–0 card and a no-result card).
- Test: a new `site/e2e/winners.spec.ts`; update existing specs that assert the ✓ or the old classes.

**Interfaces:**
- Consumes: `seriesOutcome`, `SeriesView.teamX.outcome`, `SeriesView.awarded`, `GameLink.winner`/`rest` (Task 1).
- Produces: CSS hooks used by the tests:
  - on each team element, `data-outcome="won|lost|none"`;
  - on each score number, `data-outcome`;
  - on the card, `data-winner-side="a|b"` when there is a winner.

Treatment:
- Winner name: `--text`, bold, followed by `ResultTag`.
- Loser name and loser score number: `--text-muted`.
- Winner score number: `--text`, bold.
- Card edge: a 3px accent bar (`--accent`) on the winner's side (left for team A, right for team B).
- Game lines: the `winner` text in `--text`, the `rest` muted.
- The visible "X won" result line may stay as it is. The tag must not replace it for screen readers.

- [ ] **Step 1: Failing e2e** in `site/e2e/winners.spec.ts`, on fixture pages:
  - On the home page, each "Latest results" card with a winner has exactly one element with text `Win` (or `Awarded`), next to the `data-outcome="won"` team. The other team has `data-outcome="lost"`, and its computed colour equals the muted token's.
  - On an event page with a completed series (pick one from the fixture), the series card has the same structure, and the winner's score number has `data-outcome="won"`.
  - On a match page in a multi-game series, every strip game with a winner shows the winner text not muted, including the current game, which is not a link (Review Focus 4).
  - At a 375 px viewport, the home page and that event page have no horizontal overflow: `document.documentElement.scrollWidth <= innerWidth` (Review Focus 5).
  - The gallery shows an `Awarded` tag on the awarded example and no tag on the no-result example.
- [ ] **Step 2:** `cd site && npx playwright test e2e/winners.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement the component, the three surfaces and the gallery entries.
- [ ] **Step 4:** All site checks pass (`npm run check && npm run lint && npm test && npm run test:e2e`); revert `site/docs/gallery.png`.
- [ ] **Step 5:** Commit.

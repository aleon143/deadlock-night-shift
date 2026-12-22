# Navigation and clarity, round 1 (independent Claude agent)

**Round 1**, commit d577721 against `origin/main`. All 1,588 pages compared before and after, 17 page
types at 12 widths, keyboard focus in both directions, every section link forwards, back and by deep
link: no content lost, no overflow, no focus hidden behind the sticky bars.

- **P3** `SectionNav.astro`: on phones the underline did not line up with its label.
- **P3** `FilterBar.svelte`: the empty "Scope" live region was `display: none`, so its first text may
  not be announced.
- **P3** `DataTable.svelte`: from 1280 px a main list was still a tab stop called "scrollable".
- **P3** `entity-tables.ts`: unused `MetricNames`.
- **P3** `disclosure.test.ts`: stale test name.
- **P3** plan §13: the bar left out the match page's Series strip, and the test could not notice.

No medium-or-higher priority issues found.

All six are fixed after the round. The section-bar test now covers headings without an id and a match
of a longer series; the list test covers the tab stop.

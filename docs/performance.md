# Performance

Budgets from the plan (§16 phase 6, "Performance"): on three templates (home, a match page and
a player page), with Lighthouse's mobile emulation,

| Budget | Lighthouse assertion | Limit |
|---|---|---|
| JS transferred per page, gzipped | `resource-summary:script:size` | ≤ 100 KB (102,400 bytes) |
| Largest Contentful Paint | `largest-contentful-paint` | ≤ 2,500 ms |
| Accessibility category | `categories:accessibility` | ≥ 0.95 |

## How it is checked

- **Lighthouse CI** ([`site/lighthouserc.cjs`](../site/lighthouserc.cjs)). `npm run lhci` in
  `site/` builds the site from the committed fixture (`DLNS_DATA_DIR=tests/fixtures/data`),
  serves `dist/` with LHCI's static server (gzip on, like GitHub Pages), and audits `/`, the
  fixture's largest match page and its largest player page, three runs each. Assertions use each
  metric's median over the runs (the mean of the two middle runs for an even count), the same
  number `npm run lhci:summary` prints (`scripts/lhci-median.mjs`). Settings are Lighthouse's mobile defaults: Moto G Power viewport, simulated slow
  4G (150 ms RTT, 1.6 Mbps), 4x CPU slowdown. Reports land in `site/.lighthouseci/`
  (git-ignored); `npm run lhci:summary` prints the median table below.
- **CI**: the `lighthouse` job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs
  `npm run lhci` on pull requests, writes the table to the job summary and uploads the reports
  as the `lighthouse-reports` artifact. It is not a required check (branch protection is the
  owner's call).
- **Playwright guard** ([`site/e2e/perf-budget.spec.ts`](../site/e2e/perf-budget.spec.ts), in
  the required suite): on the same three templates at a 412 px viewport, the gzipped JS loaded
  before any scrolling is ≤ 100 KB and does not include the Observable Plot chunk.
- **Other builds**: `LHCI_DIST`, `LHCI_URLS` (comma-separated paths) and `LHCI_RUNS` point the
  same config at another build, e.g. a full export built with
  `DLNS_DATA_DIR=<export> npx astro build --outDir <dir>`, then
  `LHCI_DIST=<dir> LHCI_URLS=/,/matches/ npx lhci collect --config=lighthouserc.cjs` and
  `npm run lhci:summary`.

## Results (2026-12-17)

JS and total are transfer sizes (gzipped). LCP and scores are medians. Lighthouse's simulated
LCP moves by a few hundred ms between runs on a busy machine, so treat values within ±300 ms
of the limit as borderline.

### Fixture build (what CI audits), 3 runs per page

| Page | JS (KB gz) | Total (KB) | LCP (ms) | Perf | A11y |
|---|---:|---:|---:|---:|---:|
| `/` | 30.9 | 148.7 | 1,956 | 0.99 | 1.00 |
| `/match/152324662/` | 30.9 | 177.8 | 1,806 | 0.94 | 1.00 |
| `/player/409056238/` | 30.9 | 151.5 | 1,955 | 0.99 | 1.00 |

All three budgets are met on all three templates.

### Full-data build (548 matches, 1,491 pages), 5 runs per page

The match and player pages are the largest of their kind in the export (115 KB and 414 KB of
HTML).

| Page | JS (KB gz) | Total (KB) | LCP (ms) | Perf | A11y |
|---|---:|---:|---:|---:|---:|
| `/` | 30.9 | 148.9 | 1,562 | 1.00 | 1.00 |
| `/match/116137293/` | 30.9 | 177.9 | 1,851 | 1.00 | 1.00 |
| `/player/298305257/` | 30.9 | 192.9 | 1,953 | 0.99 | 1.00 |
| `/players/` | 48.9 | 228.8 | 2,414 | 0.98 | 0.99 |
| `/matches/` | 48.2 | 246.5 | 2,410 | 0.97 | 1.00 |
| `/leaderboards/` | 50.6 | 186.8 | 2,407 | 0.98 | 1.00 |
| `/compare/` | 54.5 | 409.6 | 2,299 | 0.96 | 1.00 |
| `/heroes/` | 48.7 | 174.4 | 2,260 | 0.99 | 0.99 |

The three budgeted templates meet every budget with full data too. `/matches/` and `/players/`
were at 2.70 s and 2.52 s before they stopped embedding every row (owner decision 2026-12-18):
they now put only their first 100 rows in the HTML (matches 60 → 35 KB gzipped) and fetch the
full `pages/*.json` after load (`src/lib/initial-rows.ts`). Measured with 3 and 5 runs.

### JS after scrolling (full data)

Lighthouse does not scroll, so `client:visible` islands below the fold are not in its numbers.
Loading each page at 412 px and scrolling to the bottom (Playwright, gzip level 6):

| Page | Initial JS (KB gz) | After scrolling (KB gz) | Loaded late |
|---|---:|---:|---|
| `/`, `/event/…`, `/series/…`, `/ratings/` | 27–32 | 32 | tables |
| `/players/`, `/matches/`, `/leaderboards/`, `/compare/`, `/heroes/` | 40–46 | same | nothing |
| `/match/…` | 27 | 126 | soul-lead chart and Plot |
| `/player/…` | 27 | 131 | form chart and Plot |
| `/team/…` | 27 | 129 | rating chart and Plot |
| `/hero/…` | 27 | 125 | form chart and Plot |

## Where the bytes go

- Every page: Astro's island runtime and Svelte (`client.*.js`, about 19 KB gzipped), the
  global search island and the search index loader.
- Explorer pages (players, matches, leaderboards, heroes, compare) hydrate on load and embed
  their rows as island props. With full data that made the matches HTML 956 KB raw (60 KB
  gzipped) and its simulated LCP about 2.7 s; matches and players now embed only their first
  100 rows (335 KB raw, 35 KB gzipped for matches) and fetch the rest.
- Charts (`SoulLeadChart`, `FormChart`, `RatingChart`) are `client:visible` and import Plot
  lazily through `src/lib/plot.ts`. The Plot chunk is about 90 KB gzipped even with named
  imports, because `Plot.plot()` pulls in scales, legends and projections.

## Known gaps

1. **Charts take a page past 100 KB once they scroll into view** (125–131 KB on match, player,
   team and hero pages). The budget as Lighthouse measures it, at load, is met with a wide
   margin (31 KB). The owner accepted this on 2026-12-18: Observable Plot stays, lazy-loaded;
   getting the scrolled total under 100 KB would mean replacing it (plan §7, "Charts").
2. **The list pages' first rows are final only in the default view.** Until the full list
   arrives, any other filter or sort scope shows a loading state (an error if the request
   fails); sorting a column before it arrives sorts the first 100 rows.
3. `/players/` and `/heroes/` lose 0.01 accessibility for `heading-order` (the table caption is
   an `h3` directly under the page's `h1`). Not a serious or critical axe finding.

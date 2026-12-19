## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| VR-1 · P1 | Resolved | `entity-tables.ts:336–352` removes duplicate aliases. `DataTable.svelte:705–730` caps sticky content at 45vw and stacks aliases. |
| VR-2 · P2 | Resolved | `PageHeader.astro:210–213` gives the title column a 24rem minimum, allowing metadata to wrap below. |
| VR-3 · P2 | Resolved | `latest-event.ts:28–29,48–53` collects every rank-one team. A modified fixture returned both joint leaders and their records. |
| VR-4 · P2 | Resolved | `latest-event.ts:38–43` suppresses awarded scores. Both 0–0 and trailing-winner cases returned `awarded: true` and `score: null`. |
| VR-5 · P2 | Resolved | `HeroesExplorer.svelte:61,112` supplies unfiltered maxima. The fixture's Amber pick-rate leader now draws at 66.67% against the original 80% maximum. |
| VR-6 · P2 | Resolved | `roster-cards.ts:56` sorts by displayed games. A returning-player case produced `3, 1, 1, 0`, preserving tie order. |
| VR-7 · P2 | Resolved | `LatestEventPanel.astro:110–132` maintains the full scrim below 1024px and constrains desktop content to its 64% text zone. |
| VR-8 · P2 | Resolved | `LatestEventPanel.astro:158–162` restores a 2px `CanvasText` outline in forced-colors mode. |

## New findings

### VR-9 · P2 — Records bars rescale after filtering

`site/src/components/LeaderboardsExplorer.svelte:157`

The newly enabled Records bar receives filtered rows without `barMax` at lines 245–252, violating the settled pre-filter scaling rule.

**Evidence.** Running the committed helpers against the fixture gives an unfiltered kills maximum of 16. At `/leaderboards/?region=APAC`, Decay's 11 kills in match 152324662 produce a 100% bar instead of 68.75%.

**Smallest fix.** Pass the maximum from the matching `defaultRecords` entry as `barMax.value`. Add a regression test using the APAC filter.

### VR-10 · P2 — Mobile truncation hides patch labels

`site/src/components/DataTable.svelte:711–715`

The new ellipsis rule applies to plain first-column text across every table, including noninteractive patch labels. These cells have no link, title or expansion control to reveal the complete label.

**Evidence.** The committed AUSKR fixture produces `Minor Update - 11-30-2026` in its By patch table. The bundled Inter 500 font measures approximately 182px for that label, exceeding the 168.75px cap at 375px. The date is truncated.

**Smallest fix.** Allow noninteractive first-column labels to wrap within the width cap. Add a phone regression test covering the full patch label.

### VR-11 · P2 — Phone regression test rejects legitimate full-export truncation

`site/e2e/visual-refresh-layout.spec.ts:36–40`

The test asserts that every team name except the synthetic first row fits without truncation. Full-export QA also contains the real `WORK IN PROGRESS` row farther down the table.

**Evidence.** At 375px, the available name width is `375 × 0.45 − 24 − 8 = 136.75px`. The bundled Inter 500 font measures approximately 140px for that name. Its intentional ellipsis therefore violates the assertion.

**Smallest fix.** Assert absence of truncation only for names whose intrinsic width fits the available space. Retain the sticky-width and Games-column accessibility assertions.

Reviewed exactly `git diff 84ac871 139567b`. Helper reproductions used committed sources and fixtures. Layout findings were checked through CSS and font measurements without running Playwright. No files were modified.
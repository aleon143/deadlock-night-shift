# match-charts review, round 1

## Findings

### F1. P2: Standing objectives are incorrectly attributed as losses

`site/src/pages/match/[id].astro:77`

Renaming Owner to Lost by implies that a team lost an objective even when it remained standing. The owner cell is populated unconditionally.

**Evidence:** Match 40948993 shows the left walker Tier2Lane1 as Still standing, Lost by Abrahams Sapphire, and Not destroyed. This affects 187 of 546 objective rows across the 21 fixtures.

**Smallest fix:** Keep the Owner heading, or leave Lost by empty for standing objectives. Add a regression assertion for a standing objective.

### F2. P2: The objectives test cannot detect attribution assigned to the wrong row

`site/e2e/match-objectives.spec.ts:40`

Sorting the actual and expected Taken by values independently verifies only the totals. It discards the association between each objective and the team that took it.

**Evidence:** For fixture 40948993, assigning the destruction-order values to the lane-sorted rows produces 12 incorrect cells out of 26, yet the sorted arrays still compare equal.

**Smallest fix:** Compare each rendered row against its fixture objective using the objective name and owning side, or compare complete row tuples including those identifiers.

### F3. P2: Taken by team names lack the required entity links

`site/src/pages/match/[id].astro:92`

The new team cells supply text and side but omit href, contrary to the entity-link requirement in plan §13 and the owner’s table-link decision.

**Evidence:** All 359 destroyed objectives in the fixture set have known teams. None of their rendered Taken by cells contains a link. DataTable supports href on these cells.

**Smallest fix:** Set href to the corresponding team page when the side has a team, retaining plain text for unknown sides and standing objectives.

**Verification:** Reviewed all eight changed paths at the pinned commit and checked 42 fixture series covering 5,110 segments and 54 side changes. The curves passed snapshot, monotonicity, range and baseline checks, and an Observable Plot SVG confirmed the stroke transitions. Inspected tooltip inputs and compared all 546 rendered objective rows with fixture data. Full Playwright and Vitest suites were not run in the read-only sandbox.

Reviewed commit: `395343357601e7d43e5444f580ee05aeea2b9edc` against `origin/main` (merge base `d909dc1a428427fe6362959ddd33d91c16345029`)

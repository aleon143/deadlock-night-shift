# data-refresh-w69 review, round 1

## Findings

### F1. P2: The committed site fixture no longer matches its registry events

`data/nightshift/games.csv:578`

The refresh adds three games to events included in the site's CI fixture without regenerating it. The next fixture regeneration will break existing assertions and the current fixture omits the new qualifier and challenger.

**Evidence:** The fixture builder selects 24 counted games from the reviewed registry, while the committed fixture contains 21. The missing IDs are 150631450, 150654016 and 152306952. site/tests/matches-list.test.ts:95–112 expects 21 games and two APAC games. tools/make_site_fixture.py:13–14 explicitly requires regeneration when these registry rows change.

**Smallest fix:** Regenerate the site fixture and update the affected count, filter and event-date assertions to cover the new games.

### F2. P2: Published source credits and verification claims exclude the new SLMN.GG tournament data

`docs/operations.md:117`

The refresh introduces SLMN.GG as a source of tournament records, but the public documentation still attributes tournament metadata exclusively to dlns-stats and claims every counted match was checked against it.

**Evidence:** The new review-log entry identifies 34 games sourced from SLMN.GG. The in-memory build contains 582 matches, whereas docs/research/cross-check-full.md documents 548 checked matches. README.md:157–158 and 207–208 still claim full coverage, and site/src/pages/data/index.astro:121–122 credits SLMN.GG only for drafts.

**Smallest fix:** Credit SLMN.GG for the supplemental tournament metadata wherever sources are listed and scope the full cross-check claim to the 548-match historical dataset.

**Verification:** Four registry tests passed. An offline in-memory build validated 582 matches and 6,984 player rows, and archive checks confirmed the affected event dates, series outcomes and all 33 available new drafts. Live SLMN.GG verification of stages, formats and the missing draft for 150631450 was blocked by network restrictions and a failed approval request.

Reviewed commit: `e06e3d0a454ca579e640c3bbd757a5c291390044` against `origin/main` (merge base `dc7dfd5e5f971fa74d345fc3c2cb1fd38220c3a6`)

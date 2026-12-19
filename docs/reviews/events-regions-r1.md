## P1 — Week 61 EU final is missing from standings

**`data/nightshift/series.csv:259`**

The newly confirmed `bo3` still has status `unresolved`, despite Buff Enjoyers winning 2–1 against Leviathan.

- The [pinned bracket](https://github.com/Jonesyboy07/dlns-stats-site/blob/bf667cf2e7cf6c75684f602ae98a99ccbb04b42d/data/brackets.json) contains exactly three games, matching IDs `121880956`, `121917141` and `121952072`.
- `data/nightshift/games.csv:492` retains an unavailable Game 4 placeholder. Registry validation now emits `game-number-over-format`.
- The exported EU standings give Buff Enjoyers zero series wins. Changing the status to `completed` in memory correctly produces `winner='buff-enjoyers'`.

**Smallest fix:** Mark the series `completed`, reconcile the spurious fourth-game placeholder, and add a regression test covering the result and rediscovery of that placeholder.

## P2 — The merged column obscures overlapping counts

**`site/src/lib/entity-tables.ts:396,430–431`**

Open 1 displays **63 counted games** alongside **48 without sides · 1 pending** under **Not counted**. Those 48 games are already included in the 63. The event has 64 registered games overall.

The tooltip explains the overlap, but sighted touchscreen users cannot reliably access a native `title` tooltip.

**Smallest fix:** Preserve the agreed merged column and add a visible table note explaining that games without sides are included in counted games for player and hero statistics only. Test the explanation on the Events page.

## Verification

- All 33 inferred regions are supported by the opponent graph. No team has labelled series in multiple regions.
- All 18 bracket match IDs across nine series agree on region, stage and format.
- Replaying 77 week-page-shaped candidates produced zero changes or conflicts. A deliberately contradictory region produced the expected conflict.
- Numeric sorting, missing-value ordering and coverage links are correct.
- **91 targeted tests passed.** Playwright and axe were reviewed statically, not rerun.

The review was read-only and limited to `main...HEAD`.
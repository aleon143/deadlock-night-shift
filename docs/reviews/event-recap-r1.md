# Event recap, rounds 1 and 2 (independent Claude agent)

**Round 1**, commit 27317de against `origin/main`. The numbers are correct on the full data: the
deciding series of every event, each MVP's games, team and K/D/A, ties and thresholds.

- **P2** `src/dlns/export/recap.py`: no test covers which matches an event's biggest comeback comes
  from; using the league's for every event left the suite green.
- **P3** `docs/schema.md:274`: still names 1.9.0 as the current version.
- **P3** `site/src/components/EventRecap.astro`: the K/D/A tooltip says "over the event", but it
  covers the team's series games (Night Shift Open 1 also has games without a series).

Findings: 1 at P2 or higher.

**Round 2**, commit 69b9309: all three resolved; both ways of breaking the comeback now fail a test.

No medium-or-higher priority issues found.

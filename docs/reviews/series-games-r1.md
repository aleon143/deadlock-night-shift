# Series page review, round 1 (independent Claude agent)

Commit b977860 against `origin/main`. All 312 rendered series pages (539 games) compared with the
export: kills, souls, heroes, team order, winner, MVP and links are right on every game with a match
page; card wins add up to the header score. Forfeit, pending and unavailable games are plain cards.

## Findings

- **P3** `site/src/components/SeriesGameCards.astro:42`: `title` on the portraits cannot appear under
  the stretched link.
- **P3** `site/src/pages/series/[id].astro:210`: the scope line sits above Rosters, and mentions a form
  section that is not there, on series whose teams have no earlier series.

Both fixed afterwards.

No medium-or-higher priority issues found.

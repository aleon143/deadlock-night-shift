# dlns-stats fixtures

`matches_excerpt.json` is a small excerpt of `data/matches.json` from
[Jonesyboy07/dlns-stats-site](https://github.com/Jonesyboy07/dlns-stats-site), copied on
2026-12-15. It keeps the upstream structure and values; only the series not listed below
were removed.

Upstream licence: MIT. Copyright (c) Jonesyboy07 and the dlns-stats contributors. The MIT
licence text applies to this excerpt: permission is granted, free of charge, to use, copy,
modify, merge, publish, distribute, sublicense and/or sell copies, provided the copyright
notice and permission notice are included; the software is provided "as is", without
warranty of any kind.

| Case | Where in the excerpt | Upstream path (`matches.json#...`) |
|---|---|---|
| Normal nested weekly series (Hydra Nation vs PKP, games 1-2) | Night Shift, week 1 | `/series/0/weeks/0/games/0` |
| Forfeits: negative ids flagged `forfeit` | Night Shift, week 40 | `/series/0/weeks/39/games/3` |
| Placeholders with no flag (two negative ids) | Night Shift, week 46 | `/series/0/weeks/45/games/3` |
| One played game, one flagged `unavailable` | Night Shift, week 57 | `/series/0/weeks/56/games/3` |
| Flat ungrouped record, match 85619599 | Open 1, week 1 | `/series/1/weeks/0/games/0` |
| Match 85822371 in both shapes (flat and nested) | Open 1, week 1 | `/series/1/weeks/0/games/46` and `/games/51` |
| "On Stream" Lowkey W vs Floormen with only Game 3 (85835174) | Open 1, week 1 | `/series/1/weeks/0/games/52` |

`registry/` holds hand-written registry CSVs describing these cases the way the phase 2
import adapter is expected to write them. The registry tests check that the structural
validator accepts them and that they agree with the excerpt. Event dates are the UTC dates
of the matches' start times in deadlock-api; the Cloud9 rename date (week 64,
2026-11-12) is extrapolated from week 57 and is illustrative.

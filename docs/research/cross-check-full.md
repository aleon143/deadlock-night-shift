# Full cross-check against dlns-stats match pages (2026-12-18)

All 548 matches compared with `https://dlns-stats.co.uk/matches/{id}` (reusing `tools/cross_check.py`'s parser).

| Value | Agree / compared |
|---|---:|
| duration_s | 548 / 548 |
| players | 548 / 548 |
| account_id | 6576 / 6576 |
| hero_id | 6576 / 6576 |
| kills | 6576 / 6576 |
| deaths | 6576 / 6576 |
| assists | 6576 / 6576 |
| net_worth | 6576 / 6576 |
| damage | 6576 / 6576 |
| won | 6576 / 6576 |
| team | 969 / 1000 |
| winning_team | 486 / 500 |

Every player and match number agrees. The only differences are team/side names on 17 matches. In each, the six accounts on every side play for the team **our** registry names in games within ±21 days, so dlns-stats has the sides reversed or the wrong team (roster evidence in the review log, 2026-12-18).

Owner decision (2026-12-18): keep our sides; each of these match pages gets a note that dlns-stats differs, and the coverage page lists them. Done in phase 5: `data/nightshift/source_notes.csv` (14 "sides reversed", 3 "names another team": 57604636 and 57615842 Lowkey W for Leviathan, 85800473 Bird with Clock for Leviathan, per the hand corrections in `games.csv`), exported as `pages/source_notes.json`.

Matches: [39943414](https://dlns-stats.co.uk/matches/39943414), [40948993](https://dlns-stats.co.uk/matches/40948993), [43837373](https://dlns-stats.co.uk/matches/43837373), [48759374](https://dlns-stats.co.uk/matches/48759374), [57586402](https://dlns-stats.co.uk/matches/57586402), [57604636](https://dlns-stats.co.uk/matches/57604636), [57615842](https://dlns-stats.co.uk/matches/57615842), [85800473](https://dlns-stats.co.uk/matches/85800473), [85847276](https://dlns-stats.co.uk/matches/85847276), [85864001](https://dlns-stats.co.uk/matches/85864001), [86025639](https://dlns-stats.co.uk/matches/86025639), [86066035](https://dlns-stats.co.uk/matches/86066035), [111485877](https://dlns-stats.co.uk/matches/111485877), [111532711](https://dlns-stats.co.uk/matches/111532711), [111701120](https://dlns-stats.co.uk/matches/111701120), [112575268](https://dlns-stats.co.uk/matches/112575268), [112633589](https://dlns-stats.co.uk/matches/112633589)

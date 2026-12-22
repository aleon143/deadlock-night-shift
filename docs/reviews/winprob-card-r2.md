## Round 1 verdicts

- **WPC-1 — Resolved.** `docs/winprob.md:28–31` now states the ten-second convention and acknowledges that actual claim times are unknown. I reproduced all 4,262 snapshots without input mismatches under that convention, including the six snapshots exactly ten seconds after a kill.
- **WPC-2 — Resolved.** `docs/winprob.md:39–45` now distinguishes disjoint matches from exposure to later game versions. I verified the 55 and 94 overlap counts, the 1,715 ranked matches on patch `2026-10-30-6826`, and the absence of shared match IDs.

## New finding

### P2 — The chronological evaluation omits its series exclusion rule

**`docs/winprob.md:43–45`**

The card describes the evaluation as covering the 43 Night Shift matches after the cutoff. There are actually 44 matches starting at or after the cutoff. The reported score excludes one because its series straddles the boundary.

**Evidence:** Research `scripts/ml_report.py:545–558` selects complete series by their earliest start time. Match `131432548` started at 00:44 UTC on November 5, but its series began November 4. I reproduced both results using the chronological refit.

| Selection | Matches | Snapshots | Log loss |
|---|---:|---:|---:|
| All matches starting at or after the cutoff | 44 | 351 | 0.498 |
| Series starting at or after the cutoff | 43 | 342 | 0.501 |

The published interval of 0.402–0.619 reproduces for the second selection.

**Smallest fix:** Replace “on the 43 Night Shift matches after that date” with “on the 43 Night Shift matches in series starting on or after 2026-11-05 00:00 UTC.”
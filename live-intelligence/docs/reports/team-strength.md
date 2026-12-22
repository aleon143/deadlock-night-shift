# Team strength, tested on more matches

## 1. Plan, written before any result (2026-12-22)

**Why again.** Team strength (Elo) was removed by a rule set in advance (D32): its gain on 105
validation matches was -0.015 log loss, with an interval that included 0. The test was too small
to tell. Two things are new: a walk-forward test can use most professional matches as held-out
matches instead of 105, and 34 matches have been played or added since the models were built.
D32's standard is kept: the gain must be statistically significant at tiers 1 and 2.

**Data.** All DLNS matches in the archive with the registry of `origin/main` on 2026-12-22 (read
only), built as `dlns_f4`. dlns-stats community data.

**Walk-forward.** Series are put in order of first kickoff and cut into 10 blocks of equal size.
Blocks 1-2 are only learned from. For each block 3-10, everything is fitted on matches that ended
before the block's first kickoff:

- *without*: v5's tier model with its Platt slope refitted (v5's recipe);
- *with*: the same tier model with v5-elo's head: slope and two Elo weights (L2 strength C = 10, as
  chosen before), Elo's K and half-life chosen on those same past results.

A match's ratings use only results that ended before its kickoff. A team without results has
rating 0. The tier models come from ranked games and are the same in both arms.

**Measure.** Log loss *with* minus *without*, over all snapshots of blocks 3-10, paired; 95%
interval from 10,000 resamples of whole **series** (games of one series share the teams, so this is
stricter than resampling matches).

**Rule.** Team strength becomes a candidate for shipping only if

1. the interval is entirely below 0 at tier 1 **and** at tier 2, and
2. on the matches that no earlier comparison reported (blocks 3-10 without the old validation and
   test matches), the difference is below 0 at both tiers.

**Honest limits, known now.** The old validation and test matches are part of the pool and both
are known to favour Elo, so the pooled test is not a fresh one; condition 2 is there for that. Tiers'
training games (ranked, autumn 2026) are later than many of these matches, in both arms alike.

**Also reported, decides nothing:** tier 3; the 34 new matches alone, for both arms and for v6 as
shipped; by game minute; calibration; matches where a team has no history.


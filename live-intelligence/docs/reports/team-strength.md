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

## 2. Result of the planned test

**Both conditions of the rule are met, narrowly.** 474 held-out matches in 248 series.

| Tier 2 (tier 1 is the same to 0.0003) | Matches | Log loss without -> with | Difference [95%] |
|---|---|---|---|
| All held out | 474 | 0.5018 -> 0.4818 | -0.0200 [-0.0391, -0.0021] |
| Not reported before | 267 | 0.5099 -> 0.4890 | -0.0209 [-0.0499, +0.0040] |
| New matches | 34 | 0.5208 -> 0.4899 | -0.0309 [-0.0795, +0.0081] |
| Minutes 0-5 | 474 | 0.6630 -> 0.6221 | -0.0409 [-0.0713, -0.0136] |
| Minutes 5-10 | 474 | 0.6051 -> 0.5764 | -0.0288 [-0.0544, -0.0051] |
| Minutes 10-16 / 16-26 / 26+ | | | -0.015 / -0.009 / -0.014, all include 0 |

AUC 0.831 -> 0.848 over all snapshots, 0.639 -> 0.719 in the first five minutes.

## 3. Independent check, and what it changes

A second reviewer (Claude Fable 5.2) rebuilt the test with its own code: same numbers, no leak found,
and shuffled or coin-flip ratings give no gain (p below 0.01), so the signal is real
([report](../reviews/live-intelligence-team-strength-check.md)). It also found why the pass is weaker
than it looks. Repeated here with `scripts/team_strength.py --variants` (tier 2, all held out;
chosen after the result, so they decide nothing):

| Variant | Difference [95%] |
|---|---|
| As planned: ratings know every earlier game, also of the same evening | -0.0200 [-0.0391, -0.0021] |
| Ratings from before the series | -0.0168 [-0.0369, +0.0027] |
| Ratings one to two months old, as in a saved model | -0.0069 [-0.0289, +0.0155] |
| Learning from 3 / 4 blocks first instead of 2 | -0.0148 [-0.0355, +0.0038] / -0.0151 [-0.0338, +0.0022] |
| Without Cloud9's 140 matches | -0.0100 [-0.0318, +0.0105] |
| Rating gap at most 300 points | -0.0204 [-0.0391, -0.0030] |

- The analyzer reads ratings stored in the model. It does not add the evening's results, so the
  planned test measured something the live system does not do.
- Favourites above 85% at the first snapshot: shown 90%, won 77% (22 matches). Above 80%: 85% and
  83% (48). With the cap: 88% and 81% (16).
- The old validation and test results were known to favour Elo; the reviewer puts the chance of a
  false pass at about 7% instead of 2.5%.

## 4. Conclusion

Team strength carries real information, worth roughly 0.015-0.02 log loss, mostly before minute 10.
Under the conditions of the live system the gain is not established, so **the shipped model stays v6
without it** (D56). What would change that: ratings that follow every finished game, a capped gap,
and new matches scored with settings fixed beforehand. About 35 rated matches are played a month.

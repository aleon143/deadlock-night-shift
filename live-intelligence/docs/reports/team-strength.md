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

## 5. In the background, from 2026-12-22 (D57)

`ml/team_shadow.py` computes a second probability beside the live one. **It is shown nowhere**: not in
the overlay, the state or the graph. All settings were fixed in `ml/team_shadow.json` on 2026-12-22 at
16:33 PST, before any match it will be judged on, and are not changed afterwards.

| | |
|---|---|
| Model | v6's tier score with a rating head; fitted on all 582 matches known on that day |
| Ratings | Elo, K 64, no decay (chosen on the same matches); gap at most 300 points, in fitting too |
| Follows results | every archived game, plus games the analyzer itself saw end the same evening |
| Silent | a team or the kickoff is unknown, the sides are disputed, or the kill count is incomplete (v6 then uses another model, which has no rating version) |

### Rule, written before any new match was scored

Counted are matches that **start after the freeze**, with both teams known, from archived match data.
Looked at after the first **70, 200 and 400** of them, never in between: the scorer shows only the
number of matches until then. At about 35 a month that is two months, six months and a year.

- **Main measure:** log loss, background minus live, over the first ten minutes, tiers 1 and 2, resampled by
  series.
- **Better** (propose it to the owner): at 200 or 400, both 97.5% intervals entirely below 0, and the
  difference over the whole game below 0 at both tiers.
- **Worse** (drop it): at any look, one interval entirely above 0 (95% at 70, 97.5% later).
- Otherwise go on; after 400 it is dropped as not shown to be better.

**Why the first ten minutes.** That is where the gain was. With these settings on the old matches it is
-0.039 there (standard error 0.014 on 426 matches) against -0.021 over the whole game, so a true gain of that size
needs about 410 matches there and about 740 over the whole game for an 80% chance to show at one 95%
test. With the two looks the chance is roughly 40% at 200 and 70% at 400. **It can therefore stay
undecided although it works**, and it is more likely if the old gain was partly luck.

Each look is written once to `docs/reports/team-strength-looks.json` (to be committed) and never repeated.
A match archived late counts at the next look. This and the check of the live model's calibration were added
after a review ([round 6](../reviews/live-intelligence-claude-r6.md)), before any match was scored.

Also reported, decides nothing: the ratings alone (same slope refit in both arms), without Cloud9, favourites above
80% and 85%, and how far the
probabilities recorded live were from those with every result known.

```sh
# needs the current registry (DLNS_REGISTRY_DIR) and archive
uv run python -m dlns_live.ml.team_shadow score --db data/live.sqlite
```

### Checked

- A stored three-game broadcast (`dzTBAt8Ec7c`) replayed with and without it: 6,013 states and 5,991
  live probabilities identical.
- The same broadcast treated as played tonight (its results removed from the history): game 1's result
  moved the gap in game 2 from 147 to 57 points. Game 2's own result was not used in game 3: its
  scoreboard shows the teams the wrong way round and is marked uncertain, as it should be.
- Recorded on 727 and 718 frames of games 1 and 3 and on none of game 2, because the kill count or the
  souls were incomplete elsewhere. Ratings would need a version for incomplete kill counts before
  they could be shipped.
- Not run on a real live game yet.

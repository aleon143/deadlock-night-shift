# Independent review: walk-forward test of team strength (Elo)

**Verdict in one line:** the figures reproduce exactly and I found no leakage, but the pass is marginal and depends on ratings being refreshed after every game, which the static bundle does not do. Don't ship on this evidence as it stands.

## 1. Reproduction

I rebuilt the experiment from the plan with my own Elo, fold logic, head fit and bootstrap. The only `dlns_live` use was the v6 tier raw scores. My Elo differences match the stored ones exactly (max deviation 0.0), and probabilities agree to 3e-4. Fold sizes, chosen K and half-life, and head weights match in all 8 folds.

| Subset | Tier | Reported | Mine |
|---|---|---|---|
| All held-out (474 matches, 248 series) | 1 | -0.0200 [-0.0392, -0.0022] | -0.0200 [-0.0392, -0.0022] |
| | 2 | -0.0200 [-0.0391, -0.0021] | -0.0200 [-0.0391, -0.0021] |
| Not reported before (267 matches, 132 series) | 1 | -0.0212 [-0.0502, +0.0038] | -0.0212 [-0.0502, +0.0038] |
| | 2 | -0.0209 [-0.0499, +0.0040] | -0.0209 [-0.0499, +0.0040] |
| New 34 only (20 series) | 2 | -0.0309 [-0.0795, +0.0081] | -0.0309 [-0.0795, +0.0081] |

Both conditions of the rule are met as written. The post-commit script change is not a design change: the committed lines would have crashed on a duplicate `duration_s` column before producing any result, and `with_end_times` computes the same start + duration.

## 2. Findings by severity

### High

**H1. The gain depends on ratings updated after every game; the bundle's ratings are static (reproduced).**
The walk-forward refreshes ratings game by game, including game 1 of a series feeding game 2 the same evening. `inference.py` reads ratings from the history stored in the bundle, so they are frozen at build time.

| Ratings refreshed (tier 2) | All held-out | Not reported before |
|---|---|---|
| After every game (as tested) | -0.0200 [-0.0392, -0.0021] | -0.0209 |
| Before each series | -0.0168 [-0.0367, +0.0027] | -0.0153 |
| 12 h before the series | -0.0160 [-0.0361, +0.0035] | -0.0142 |
| Only at block start (29 to 70 days stale) | -0.0070 [-0.0298, +0.0158] | -0.0020 |

Tier 1 is the same to within 0.0003. Under any refresh schedule short of per-game, condition 1 fails. With a bundle rebuilt every month or two, most of the gain is gone.

**H2. The pass is marginal and not robust to equally reasonable design choices (reproduced).**
The upper bound is -0.002, a one-sided bootstrap p of about 0.015. Tier 1 and tier 2 are not two independent confirmations: the differences are nearly identical because the scores are almost the same.

| Variant | Tier 2 result |
|---|---|
| Burn-in 3 blocks | -0.0148 [-0.0359, +0.0034] |
| Burn-in 4 blocks | -0.0151 [-0.0338, +0.0021] |
| Burn-in 5 blocks | -0.0175 [-0.0391, +0.0009] |
| 8 blocks | -0.0193 [-0.0399, +0.0001] |
| 15 blocks | -0.0178 [-0.0377, +0.0009] |
| 5, 20, 30 or 40 blocks | passes |
| Fixed K 64, 90 days (the D28 setting) | -0.0170 [-0.0354, -0.0001] |
| Fixed K 16 or 32, any half-life | interval includes 0; not-reported subset down to +0.004 |
| L2 strength C from 1 to 1e6 | no effect |
| Unconstrained sign, or one Elo weight | no effect |

The first held block (50 old-training matches) contributes -0.066 [-0.099, -0.034], the strongest of the eight; the last block is +0.020. That is why a longer burn-in loses significance.

**H3. Half of the gain rests on one team (reproduced).**
Cloud9 is in 140 of the 474 held-out matches. Without those matches the difference is -0.0100 [-0.0313, +0.0108] at tier 2. Dropping any one of buff-enjoyers, bird-with-clock, poppers-pupils or new-legacy also puts the upper bound at or above 0.

- **Two-way team resampling:** a pigeonhole bootstrap over teams gives [-0.0455, +0.0091] for all held-out matches and [-0.0526, +0.0128] for the not-reported subset. This method is conservative.
- **Dyadic-robust standard error:** z = -2.3, so still significant.
- **Other units:** resampling by match, day, event or team pair keeps the interval below 0.

So the result holds under series resampling but not clearly under team-level dependence.

### Medium

**M1. Condition 2 is weak, and the "not reported before" subset is not untouched (reproduced and inferred).**
- **Composition:** the subset is 233 old training matches plus the 34 new ones. The old training matches are the ones on which C = 10, the two-weight head and the Elo grid were chosen by cross-validation (D28, D32). They are properly held out here, but not unseen.
- **Significance:** condition 2 only asks for a negative point estimate. The subset's own interval includes 0, and so does the old-training part alone: -0.0194 [-0.0538, +0.0091].
- **Fresh data:** only the 34 new matches are truly fresh, and 33 of them have ratings. Their interval includes 0, and widens to [-0.093, +0.018] when resampled by event.
- **False-pass rate:** holding the old validation and test results fixed as observed, and assuming zero true effect in the unreported part, the rule passes about 6.7% of the time. The rate is about 2.5% if nothing were known.

**M2. The gain is concentrated (reproduced).**
The 16 most favourable of 248 series carry the whole net gain; the 10 best carry 72%. 156 series improve and 92 get worse. By game time (tier 2):

| Minutes | Difference |
|---|---|
| 0 to 5 | -0.041 [-0.072, -0.014] |
| 5 to 10 | -0.029 [-0.055, -0.005] |
| 10 to 16 | -0.015 (includes 0) |
| 16 to 26 | -0.009 (includes 0) |
| 26+ | -0.014 (includes 0) |

**M3. A favourite can be shown implausibly high early on (reproduced, small n).**
At equal souls with the last fold's weights:

| Rating gap | Share of held-out matches | Probability at kickoff |
|---|---|---|
| Median (86 points) | 50% | 0.60 |
| 271 points | top 10% | 0.78 |
| 432 points | top 1% | 0.88 |
| Largest (482 points) | n/a | 0.90 |

At the 3-minute snapshot the with-arm showed up to 0.96.

| With-arm at 3 min | Matches | Mean shown | Favourite won |
|---|---|---|---|
| Above 0.80 | 46 | 0.85 | 0.83 |
| Above 0.85 | 21 | 0.90 | 0.76 |
| Above 0.90 | 10 | 0.92 | 0.80 |

For the 8 matches with a gap over 400 points, the model showed 0.92, the favourite won 0.75, and log loss was worse by 0.078. Up to about 0.8 the push is well calibrated; above that it looks overconfident, but the counts are too small to prove it. The largest single losses are upsets of favourites with gaps of 240 to 460 points.

**M4. No benefit where teams are new (reproduced).**

| Fewest known games of the two teams | Matches | Difference (tier 2) |
|---|---|---|
| 0 | 27 | +0.001 |
| 1 to 4 | 63 | -0.004 |
| 5 to 14 | 103 | -0.062 |
| 15 to 39 | 127 | +0.009 (includes 0) |
| 40+ | 106 | -0.037 |
| No teams (48 ungrouped) | 48 | 0.000 |

No measurable harm for new teams, but no gain either, and the pattern across history is not monotone.

### Low

- **One giant "series":** the 48 ungrouped Open 1 matches share the blank group and all sit in block 5. They carry no ratings, so the effect on the interval is negligible, but "248 series" is really 247 plus one bucket.
- **Hand-corrected teams:** five games have team identity corrected by hand with notes that mention results ("this six won the week 14 challenger"). The evidence used is roster identity; too few to matter.
- **Tier models:** they are trained on autumn 2026 ranked games, later than most of these matches. This is the same in both arms and the plan acknowledges it.

## 3. Checked and found sound

- **Result timing:** a rating uses only results that ended before kickoff; my independent Elo matches exactly. No team plays overlapping games.
- **Block boundaries:** no earlier-block match starts or ends after a block's cutoff; series never straddle blocks.
- **Labels:** all 582 come from the API, are constant within a match, and agree with the final-snapshot score sign in 95.2%. The two reported winners in the registry agree.
- **Side attribution:** sides are inferred from rosters of earlier games only, never from the outcome. Amber wins 48% of the 135 inferred or swapped games and 53% of the rest; the model has no side term.
- **Duplicates and remakes:** no duplicate match ids, all 548 old matches are present in the new set, one game under 12 minutes. The 34 new matches are distinct games, mostly APAC events from November and December plus week 69.
- **Placebos (tier 2, whole pipeline refitted):**
  - Sign of the rating difference flipped per series: null mean +0.002, sd 0.003; observed -0.020; p = 0.0025 (400 draws).
  - Ratings from coin-flip results: null mean +0.0005, minimum -0.007; p = 0.007 (150 draws).
  - Team pairs shuffled across games: null mean +0.001, minimum -0.003; p = 0.007 (150 draws).
  - Inverted results: weights hit the 0 bound and the gain is exactly 0.
- **Elo alone:** the Elo favourite wins 65% of 425 held-out matches with ratings (61% to 66% in every part). Pre-game Elo alone scores 0.635 log loss on those, against 0.693 for a coin.

Team strength clearly carries real information. What is uncertain is the size of the gain and whether it survives deployment conditions.

## 4. Not checked

- **Roster changes:** I did not open player data. Days since a team last played shows no harm, but only 7 matches have a gap over 30 days.
- **Timestamps and payloads:** I did not verify the API start times and durations against an outside source, or re-derive features from the archive.
- **Tier 1 significance in placebos:** run at tier 2 only; tier 1 differences are within 0.0003 everywhere else.
- **Selection history:** I cannot tell whether other walk-forward configurations were tried before the commit. The repository shows only one committed plan.

## 5. Verdict

**Is "team strength lowers log loss at tiers 1 and 2 on held-out pro matches" supported?** Yes in direction, and the existence of signal is strongly supported (placebo p below 0.01, consistent sign across old training, validation, test and new matches). The evidence is weaker than "passes the rule" suggests:

- The pre-registered rule passes only narrowly.
- It passes with roughly 2.7 times the nominal false-pass rate, because the validation and test results were already known.
- It fails under several equally defensible block and burn-in choices.
- It fails without one team, and under team-level resampling.
- It fails when ratings are refreshed any less often than after every game.

A fair summary is a gain of about 0.015 to 0.02 log loss, mostly in the first 10 minutes, with an interval that touches 0 under realistic conditions.

**Should it ship?** Not as tested. Conditions I would attach:

1. **Rating refresh:** either the live system updates ratings after every finished game, or the test is re-run with the refresh schedule that will really be used and judged on that. With a bundle rebuilt weekly, the honest figure is the before-series row: -0.017, not significant.
2. **Cap the pre-game push:** limit the rating gap to about 300 points, or the kickoff probability to about 0.80, until there are enough large-gap matches to check calibration above that.
3. **Prospective check:** fix the model now and score the next 60 or more matches with ratings, untouched, before calling it established. The 34 new matches lean the right way but cannot carry it.
4. **Report alongside:** the result without Cloud9, and the team-clustered interval.

Files are in /private/tmp/claude-501/s/648846633317/scratchpad/elo_check/:
- lib.py — my Elo, folds, head and bootstrap
- repro.py — reproduction against the reported figures
- s1.py — resampling units, concentration, leave-one-team-out
- s2.py — rating freshness and sensitivity
- s3.py — placebos
- s4.py — conditional pass rate, calibration, practical value
- s5.py — data integrity and leakage checks
- mine2.parquet — my held-out predictions

The repository was not modified.

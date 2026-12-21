# Kill sensitivity: does the win probability need every kill? (2026-12-20)

Question: does a live win probability need one-to-one kill detection, or does the model
tolerate a few kills of error? This report measures how far the probability of model v5
(`v5+14d4c965-bfcb9e40`, no pre-game context) moves when the kill inputs are wrong by k
kills, and puts that next to the kill errors the vision engine actually makes. The simulated
perturbations, the per-snapshot engine check and the outcome metrics use API features and
API outcomes (`label_source = api`). The per-second check feeds the engine's own
video-read features (`weak`) and takes from the API only the kill values swapped in and the
match's end. DLNS match data originates from the dlns-stats community project.

Reproduce: `uv run python scripts/kill_sensitivity.py` (seed 7, a few minutes with the scan
replays). The output is `data/eval/kill_sensitivity.json` (not in Git).

**Revised 2026-12-21 (Codex late r1 #9, #10).** The first version removed kills that did not
exist (an *old* removal where every kill was recent left the total below the 180 s count,
in 966 of 4,262 rows for amber −3), measured the engine only at API snapshots, and set a
per-side target without measuring opposite errors on both sides. Removals are now simulated
only where the kills exist, with each scenario's sample size given; opposite errors up to 3
per side are run; and the engine's kill error is measured at every second of the scanned
games.

**Revised again (Codex late r2 #8, #9, #10).** Old kills were also added at the first
snapshot, where every kill is recent (an old addition there needs a kill before 0:00); those
cases are now left out. A target on the cumulative difference alone did not hold for errors
of mixed age (three old kills missing and six recent extra keep the cumulative error at +3
and move tier 3 by 4.7 points at the 90th percentile), so mixed-age errors are now measured
and the target names both differences. All numbers below are from the script on the current
branch (`data/eval/r10/kill_sensitivity.json`), engine replays included.

## What was measured

- **Data.** Every API stats snapshot of the DLNS dataset the model was built from
  (`dlns_f3`): 4,262 snapshots of 548 matches, all splits. Early game (under 10 min) has
  1,644 snapshots, mid game (10 to 20 min) 1,092, late game (20 min and later) 1,526. The
  median team kill count is 2, 10 and 20 in those three phases.
- **Perturbation.** One side's kill count goes up or down by k (k = 1, 2, 3, 5, 8); the four
  directions (amber or sapphire, plus or minus) are pooled. Two placements of the error:
  - *old*: the wrong kill is more than 180 s back, so only the cumulative count changes;
  - *recent*: it falls inside the last 180 s, so the 180 s count moves too.

  A change is simulated only on snapshots where it can happen: an *old* removal of k needs
  k kills older than 180 s, a *recent* one k kills in the last 180 s, and an *old* addition
  needs game time over 180 s (at the first snapshot, 548 of 4,262, every kill is recent).
  Recent additions always apply. Cases per k (old / recent): 13,992 / 15,189 for k = 1,
  13,423 / 13,578 for 2, 13,000 / 12,123 for 3, 12,210 / 10,020 for 5 and 11,239 / 8,739
  for 8, of 17,048 each.
  Alive counts are not changed, because the engine reads them from the respawn timers, not
  from the kill feed. Two-sided errors were also run: both sides off by 1, 2 or 3 in the same
  direction, and in opposite directions (one side +k, the other −k).
- **Tiers.** Tier 2 (souls, kills, alive) and tier 3 (plus objectives). Tier 1 uses souls and
  the clock only, so it does not move at all.

The DLNS training split is the model's calibration set, so most of these snapshots are not
held out. That does not matter for a sensitivity: it measures how the fitted function
responds, not how accurate it is. Outcome metrics below use the test split only.

## Result: k wrong kills on one side

Absolute change in p(amber), in probability units (0.01 = 1 point), median / 90th percentile
/ max.

| k | Tier 2, old | Tier 3, old | Tier 2, recent | Tier 3, recent |
|---|---|---|---|---|
| 1 | 0.001 / 0.002 / 0.003 | 0.002 / 0.004 / 0.004 | 0.003 / 0.003 / 0.003 | 0.006 / 0.008 / 0.014 |
| 2 | 0.002 / 0.004 / 0.005 | 0.004 / 0.008 / 0.009 | 0.005 / 0.006 / 0.007 | 0.012 / 0.017 / 0.029 |
| 3 | 0.003 / 0.007 / 0.007 | 0.006 / 0.011 / 0.013 | 0.007 / 0.009 / 0.010 | 0.018 / 0.025 / 0.043 |
| 5 | 0.005 / 0.011 / 0.013 | 0.009 / 0.019 / 0.022 | 0.012 / 0.015 / 0.017 | 0.029 / 0.042 / 0.071 |
| 8 | 0.008 / 0.018 / 0.020 | 0.013 / 0.031 / 0.036 | 0.020 / 0.024 / 0.027 | 0.046 / 0.066 / 0.114 |

Two-sided errors:

- **Both sides off the same way** (by 1, 2 or 3): no change at all at either tier (median,
  90th percentile and max 0). The model reads the kill difference, not the total. (The first
  version showed up to 0.005 here; that came from clamping kills that did not exist.)
- **Opposite ways** (+k on one side, −k on the other): the difference moves by 2k. Tier 3:

  | k per side | Cases, old / recent | Old | Recent |
  |---|---|---|---|
  | 1 | 6,564 / 6,665 | 0.004 / 0.007 / 0.009 | 0.012 / 0.017 / 0.029 |
  | 2 | 5,995 / 5,054 | 0.007 / 0.014 / 0.018 | 0.024 / 0.034 / 0.057 |
  | 3 | 5,572 / 3,599 | 0.009 / 0.021 / 0.027 | 0.035 / 0.050 / 0.085 |

By game phase (tier 3, *old*), the probability moves most early and least late:

| k | early | mid | late |
|---|---|---|---|
| 1 | 0.004 / 0.004 / 0.004 | 0.003 / 0.004 / 0.004 | 0.001 / 0.002 / 0.003 |
| 3 | 0.011 / 0.013 / 0.013 | 0.008 / 0.011 / 0.011 | 0.002 / 0.006 / 0.008 |
| 5 | 0.019 / 0.022 / 0.022 | 0.013 / 0.018 / 0.018 | 0.003 / 0.011 / 0.013 |

With the *recent* placement the late game has the largest tail instead (tier 3, k = 3: max
0.043 late against 0.022 early). That tail comes from the 180 s kill difference, which the
model weights only later in the game.

## Result: errors of mixed age

The model reads the kill difference and the 180 s kill difference as separate inputs, so an
error has two parts: the cumulative error c (how far the count is off) and the recent error
r (how far the last-180-s count is off; c − r is the old part). One side, both sides pooled,
eligible snapshots only. Tier 3, 90th percentile, in points (cases in brackets):

| c \ r | −6 | −3 | 0 | +3 | +6 |
|---|---|---|---|---|---|
| −6 | 4.6 (868) | 3.5 (2,824) | 1.9 (4,436) | 1.5 (3,502) | 4.1 (2,716) |
| −3 | 3.7 (868) | 2.5 (3,599) | 1.0 (5,572) | 1.7 (4,436) | 4.2 (3,502) |
| 0 | 3.0 (868) | 1.7 (3,561) | — | 2.1 (5,572) | 4.3 (4,436) |
| +3 | 2.2 (868) | 1.2 (3,561) | 1.2 (7,428) | 2.5 (8,524) | 4.7 (5,572) |
| +6 | 1.6 (868) | 1.7 (3,561) | 2.4 (7,428) | 3.4 (7,428) | 5.0 (8,524) |

The recent part matters most: a recent error of 6 gives 4 to 5 points at the 90th
percentile whatever the cumulative error, and the same cumulative +3 ranges from 1.2 points
(all old) to 4.7 (−3 old, +6 recent: max 8.5). With both |c| ≤ 3 and |r| ≤ 3, the worst cell
is 2.5 points at the 90th percentile (4.3 at most) at tier 3 and 0.9 points (1.0 at most) at
tier 2. These are one side's errors on the rows where that side's errors can happen.

**Both sides off at once (Codex late r3 #5).** The same differences can come from errors on
both sides, and which rows can carry them depends on both sides' kills, so the percentiles
change. `two_sided` in `data/eval/r11/kill_sensitivity.json` crosses each side's old and recent
errors over {−3, 0, +3} (80 cases) on the rows where all four can happen together. Of the 44
cases with the kill difference and the 180 s kill difference both within 3, the worst is
amber −3 old / +3 recent with sapphire −3 old (both differences +3): **2.7 points** at the
90th percentile at tier 3 (2,568 snapshots, 4.3 at most); tier 2 at most 0.9 points. Only
steps of 3 were tested; mixes of 1 and 2 kills are not covered by this grid.

The probability responds weakly to kills because the model takes most of its signal from
souls. The manifest shows why. Each advantage feature has three time weights (early, late,
mid-game bump), and the fitted coefficients give kills little weight:

- the kill difference counts early only (0.040 in tier 2, 0.066 in tier 3; 0 late and
  mid-game);
- the 180 s kill difference counts late only (0.017 in tier 2, 0.067 in tier 3);
- the kill total is not in the logistic design at all, which is why two-sided errors in the
  same direction change nothing.

Souls carry coefficients of 0.18 to 0.31 on every weight, and on the DLNS test split tier 2
scores no better than tier 1 (log loss 0.495 against 0.493). This is a property of this model. A
model that weighted kills more heavily would be more sensitive.

## The engine's actual kill errors

**Final counts (`data/eval/k11_late.jsonl`, current branch).** Over the ten scanned games, the per-side error
in the final count is 0 on 15 of 20 sides, 1 on 4 and 2 on 1. Per game, the net error is 0
to 2 kills.

**Per snapshot.** The engine replayed every scan, and at each API snapshot the API features
received the engine's four kill values (`*_kills`, `*_kills_180s`) and nothing else. This
isolates the kill error from every other reading error.

- 53 snapshots of 7 games had engine kill counts. In three games (112714806, 85225088,
  85234319) the engine marks kills incomplete, so the model runs at tier 1 there and kills
  play no part.
- Per-side kill error at those snapshots: 0 on 98 of 106, 1 on 5, 2 on 3. Every error is
  a kill too few, never one too many.
- Resulting change in probability, median / 90th percentile / max: tier 2 0.000 / 0.001 /
  0.003, tier 3 0.000 / 0.002 / 0.007. The largest change came from 100521177 at 9:00, with
one kill missing inside the 180 s window (0.495 -> 0.502). The two-kill undercounts came later
in that game, outside the window, and moved the probability by 0.003 or less.

**Per second (added 2026-12-21).** Snapshots are 3 minutes apart and miss most of the
moments a kill is wrong. At every clocked second before the API's end, the engine's own
features (replay with the minimap, as live) were scored as they are and with the four kill
values replaced by the API's at that second (counted from `death_details`). A tier is scored
on the seconds where every input it needs was read: 11,138 seconds of 7 games at tier 3
(kills unknown in the other three), 2,146 of them with a kill error. The features scored here
are the engine's own (`weak`); the API supplies only the replacement kill values.

- Tier 3: median 0.000, 90th percentile 0.0025, max **0.027**; more than 1 point on 2.1 % of
  seconds, more than 2 points on 0.16 %. The largest is 100521177 at 977 s (16:17): the
  engine had sapphire 17 kills, 5 recent, against the API's 20 and 8 (three kills missing
  inside the 180 s window), giving 0.487 against 0.460.
- Tier 2 (12,379 seconds): max 0.010, never over 1 point.
- By game, the tier-3 max is 0.007 to 0.016 except 100521177 (0.027).

So the 0.007 snapshot maximum above is a sample, not a bound: between snapshots the same
errors reach 2.7 points.
**Compared with the full reading error.** The earlier model-on-video comparison feeds the
model everything the engine read (souls, alive, kills) and allows the tier fallback. With
model v5, ten games, no minimap (`data/eval/tier3_d40.json`), the per-game median difference
was 0.005 to 0.064 and the largest 0.244 (100521177). At the same tier, the largest was
0.11. **At the snapshots the kill error accounts for at most 0.007 of that** (2.7 points at
the worst second). The remaining difference comes from souls reading and the fallback to a
lower tier.

**Souls error, for scale.** One side's souls off by 1,000, every snapshot, tier 3: 0.031 /
0.094 / 0.121. Off by 5 %: 0.079 / 0.141 / 0.194. A single 1,000-soul reading error moves
the probability more than eight wrong kills do (tier 3 *old*, 90th percentile 0.094 against
0.031).

## Outcome metrics (DLNS test split, 817 snapshots, 102 matches)

Log loss and Brier score with API kills, against perturbed kills. The difference uses a
95 % interval from a paired match-level bootstrap with 1,000 resamples.

| Perturbation | Tier 3 Δ log loss [95 % interval] | Tier 3 Δ Brier [95 % interval] |
|---|---|---|
| each side ±1 at random (639 snapshots) | +0.0004 [−0.0001, +0.0009] | +0.0002 [+0.00002, +0.0004] |
| each side ±3 at random (561) | +0.0001 [−0.0014, +0.0016] | +0.0001 [−0.0005, +0.0007] |
| each side ±5 at random (492) | −0.0015 [−0.0040, +0.0011] | −0.0004 [−0.0014, +0.0005] |
| each side ±8 at random (433) | +0.0023 [−0.0015, +0.0062] | +0.0005 [−0.0010, +0.0020] |
| engine-like undercount (739) | −0.0002 [−0.0007, +0.0003] | −0.0001 [−0.0003, +0.0001] |

Each case uses only the test snapshots where its changes can happen (101 or 102 matches),
so the snapshot sets differ between rows. The engine-like case draws each side's undercount per match from the 20 measured final
errors. It applies that undercount from the first snapshot on, which is pessimistic, because
real misses accumulate over the game. A slightly negative difference is noise from the draw
of which matches get an undercount. Tier 2 changes are smaller still. Every log-loss interval
includes 0. Two Brier intervals do not, both for ±1 at random: tier 3 0.00024 [0.000016,
0.00044] and tier 2 0.00013 [0.0000030, 0.00024] (decided before rounding, Codex late r3 #6;
`data/eval/r11/kill_sensitivity.json`), a real but tiny cost. Even the
widest log-loss interval, at ±8, is about a sixteenth the width of the model's own tier-3
test log-loss interval (0.44 to 0.56). At the errors the engine makes, the outcome metrics
cannot tell kill errors apart from no error.

## Limits

- **Few games for the real error.** It comes from 53 snapshots of 7 games, all on broadcasts
  the kill-feed readers were tuned on, except week 52, which was tuned during the r1–r3
  fixes. The week-52 clean test, before those fixes, had up to 8 misses per game. That is why
  k = 8 is in the table.
- **Engine version.** The replays ran on the current branch; the first-span souls gain fix
  (Codex late r1 #5) added tier-2 and tier-3 seconds to the per-second population (10,529 ->
  11,116 at tier 3) without changing the kill errors. The structure tracker kept across a
  provisional ID's confirmation (D45e) added 22 more (11,138: 85214988 7, 112691800 7,
  109111762 8), none with a kill error; p90 and max unchanged
  (`data/eval/r12/kill_sensitivity.json`, Codex late r6 #7). At snapshots the
  errors are not the same as the final ones: 109130915 and 100502891 are exact at the end
  but one kill short at one snapshot each.
- **Fitted measurements.** These describe model v5 on DLNS snapshots and are not a claim
  about other models or other leagues. The simulation uses API snapshots, 3 minutes apart;
  only the engine measurement is per second.
- **Eligible snapshots only.** Large removals apply to fewer snapshots (k = 8 recent: 8,739
  of 17,048 cases), mostly later in the game, so rows with different k are not on the same
  snapshots.
- **Not modelled.** Correlated errors, such as a missed kill that also leaves a wrong alive
  count, are not modelled. Neither is the kill score shown to viewers, which has its own
  accuracy requirement.

## Conclusion

One-to-one kill detection is not needed for an accurate live probability from this model.
With model v5, one side off by up to 3 kills moves the probability by at most 1.1 points at
the 90th percentile (tier 3, errors older than 180 s), or 2.5 points if they all fell inside
the last 180 s; with the kill difference and the 180 s kill difference each within 3, the
worst tested case is 2.7 points at the 90th percentile and 4.3 at most (one or both sides
off, steps of 3). Off by 5: 1.9 and 4.2 points at
the 90th percentile, 7.1 at most. The engine's current errors (0 to 2 per side at the end)
moved the probability by at most 0.7 points at the API snapshots and by at most 2.7 points at
any second of the scanned games (90th percentile 0.3). Reading errors in souls, and losing
kills altogether (tier 1 fallback), matter more than a few wrong kills.

A target supported by these numbers: **keep both the kill difference and the 180 s kill
difference within 3 of the API's**, which keeps the kill share of the probability error
under about 2.7 points at the 90th percentile (tier 3, every tested mix of old and recent
errors of 0 or 3 on one or both sides). A bound on the
cumulative difference alone is not enough: a recent error of 6 with the cumulative error at
3 gives 4.7 points at the 90th percentile. A per-side budget of 3 is weaker still: errors in
opposite directions put the difference off by 6, and that moves tier 3 by up to 5.0 points at
the 90th percentile (8.5 at most) when the errors are recent. Effort past that brings almost
nothing for the probability. It is better spent on souls accuracy and on keeping the kill
count trusted from the start of the game, so the model does not fall back to tier 1.

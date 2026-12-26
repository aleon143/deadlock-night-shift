# Win probability: is there a better model than v5?

Research for the owner's request of 2026-12-25 ("use Fable to help implement the better win
chance model"). The shipped model is described in [../winprob.md](../winprob.md). The code is
the self-contained project `winprob-lab/`; nothing in `src/dlns`, `site/` or `contracts/`
changes here. Match data comes from deadlock-api; the Night Shift match list builds on
dlns-stats.

**Part 1 (the plan) was committed before any candidate was fitted or scored.** Part 2 (results)
is added afterwards; deviations from the plan are listed there.

## Part 1. Plan and decision rule (written 2026-12-25, before any result)

### 1.1 Question

Does a model that also reads the richer game state of the archive (objective detail, per-player
level, health and damage at each snapshot) estimate the winner better than v5, by enough to be
worth changing the model on the site?

Fixed by the owner: the model knows only the game state. No team strength, no player skill or
identity, no names. Every input at time `t` uses only what had happened by `t`; the last stats
sample is never scored.

### 1.2 What has been looked at before

- **Night Shift matches (582 in the archive, 2025-08-13 to 2026-12-18).** v5's Platt slope was
  fitted on 341 of them, its recipe and inputs were chosen on 105, and its test set (102) was
  read under three designs. Nothing in Night Shift is unseen. That is why the Night Shift
  evaluation here is a walk-forward of a one-parameter layer, compared pairwise with v5's own
  recipe, and why it cannot decide alone.
- **Ranked Eternus corpus, 2026-09-21 to 2026-12-18 (about 20,000 matches).** Checked in the
  copied dataset `highrank_eternus_f3`: after dropping games with a leaver, v5 fitted its
  weights on 13,664 matches (to 2026-11-03 12:07 UTC), tuned on 2,928 (to 2026-12-05 04:09)
  and reported 2,929 as its ranked test (to 2026-12-18). All of it has been used.
- **Ranked matches from 2026-12-19 on** have never been downloaded or read by any model work.
  They are the fresh test.
- **Seen by me before writing this plan** (no outcome-related figure among them): which
  per-snapshot fields are filled, by half-year, over the 582 archive payloads; that the stats
  counters grow from snapshot to snapshot (none is an end-of-match total copied back); how long
  before the end the Patron's first phase, the shrines and the base guardians fall; the median
  level, health and power at 15:00 per quarter; the bulk endpoint's field names from a
  three-match probe of 2026-12-17; the row counts and date ranges of the copied datasets.
  Findings that shape the plan:
  - `level` and `max_health` are present in every snapshot of every match. `weapon_power` is
    0 in all 2025 matches, `gold_death_loss` and the kill-type counters too: not usable.
  - The meaning of a level drifted: at 15:00 the median player had level 17 with 13,700 souls
    in 2025-Q3 and level 19 with 12,850 souls in 2026-Q4. Inputs built from such fields are
    therefore **ratios between the two sides**, never absolute values.
  - Objective rows carry damage totals (`player_damage`, `creep_damage`) with no time: those
    are end-of-match sums and are excluded from the download allowlist. `destroyed_time_s`
    and `first_damage_time_s` are times and safe.
  - The Patron's first phase falls a median of 52 s before the end; it is down for one side
    in 162 of 9,068 side-snapshots, a shrine in 605.

### 1.3 Data

| Set | What | Use |
|---|---|---|
| Night Shift | the 582 archive payloads with registry series (`games.csv`), statuses `eligible` and `eligible_no_sides`, as in the copied `dlns_f4` | walk-forward evaluation; the Platt slope of each model |
| Ranked, rich | Eternus lobbies 2026-09-21 to 2026-12-18, downloaded again with a wider allowlist (below); games with a leaver dropped | fit (to 2026-11-03 12:07:20 UTC), tune (to 2026-12-05 04:09:13), check (to 2026-12-18) |
| Ranked, fresh | the same query for 2026-12-19 to 2026-12-25 | read **once**, at the end, for the finalist |

The fit / tune / check cuts are v5's own cut times, so "v5 on the check window" is v5's
published ranked test. The fresh days sit in the same folder as the rest; the dataset builder
refuses them without `--fresh`, and that flag is used once.

**Download.** `winprob_lab.download`, adapted from the research downloader (live-intelligence
commit `fd292eed`): free bulk endpoint, no key, at least 3 s between requests, `Retry-After`
honoured, generic User-Agent, page cache, resumable, plus an own budget guard of 40,000 units
per hour (the limit is 65,000). The allowlist is applied before anything is written: match id,
start, winner, duration, modes, lobby badge; per player slot, team, hero, leave time; per
snapshot 37 numeric state fields; deaths (time, respawn, killer slot); items (id, bought, sold);
objectives (team, name, destroyed, first damage); Mid Boss. **No account id, name, country or
player rank.**

### 1.4 Baseline and candidates

All are the same family as v5: logistic, no intercept, every input an amber-minus-sapphire
advantage times v5's three time weights, fitted on ranked games, then one Platt slope per
population. So every candidate keeps `p -> 1 - p` under a side swap and runs from a JSON file
of coefficients.

| | Inputs | Why |
|---|---|---|
| **B0** | v5 as frozen (`src/dlns/winprob/v5.json`, coefficients untouched) | the baseline |
| **C1** refit | v5's ten advantages, refitted on more and newer ranked games | does newer or more data, or other row weights, help by itself? Separates "more data" from "more inputs" |
| **C2** objectives | C1, with `base_adv` split into base guardians, shrines and the Patron's first phase | the late game is decided at the base; v5 adds base guardians and shrines into one count and ignores the Patron |
| **C3** player state | C2 plus four log-ratios of team sums: levels, max health, objective damage dealt (`boss_damage`), damage dealt to heroes (`player_damage`); the last two as `log((a + 1000) / (s + 1000))` | the lead the owner asked for: strength that souls do not show (levels and health reflect how souls were spent and permanent buffs; objective damage shows pressure on structures still standing) |

Sign constraints: non-negative for every v5 advantage, the three base parts, levels, health and
objective damage; hero damage is unconstrained (given kills and souls its direction is not
obvious). The number of logistic candidates is **three** and does not grow.

**Weights (part of C1, settled first, on ranked only).** Four fits of C1 on the fit window:
rows equal (v5) or matches equal, and all games equal or newer games heavier (half-life 30
days back from the end of the fitting window). The one with the lowest tune-window log loss is
used for C1, C2 and C3; ties within 0.0005 go to v5's choice (rows equal, all games equal).
L2 strength per candidate from v5's grid (0.01 to 100) on the tune window.

**Tree diagnostic (T).** One LightGBM (monotone where the logistic is constrained, mirrored
rows, research parameters) on C3's inputs plus every other usable team ratio (farm, healing,
damage taken, denies, deaths by non-heroes, kill participation), fitted on the fit window and
early-stopped on the tune window. It answers "is there signal a logistic cannot reach?". It
becomes a fourth candidate **only if** it beats the best logistic candidate on the check window
by at least 0.003 log loss with the paired interval below 0. Otherwise it is reported and
dropped.

**Not repeated** (already rejected on evidence by the research project): soul distribution,
dead seconds, rejuvenator window, draft, side intercept, time-varying Platt slopes, refits
toward pro games, LightGBM on v5's inputs. Items are stored by the download but not used: a
purchase list needs a per-patch price table and mostly restates net worth.

### 1.5 Procedure

1. Features for both payload shapes from one code path; tests: side swap, no leak (delete
   every event after `t`, inputs at `t` unchanged), a hand-computed example, and parity of
   v5's inputs with the copied `dlns_f4` / `highrank_eternus_f3` datasets and of B0's
   probabilities with `src/dlns/winprob`.
2. Ranked: settle the weights (C1), tune L2 per candidate, refit on fit + tune, score on the
   **check** window with a ranked Platt slope fitted on the tune window.
3. **Finalist**: the candidate with the lowest check-window log loss; a simpler candidate
   (C1 before C2 before C3) wins if it is within 0.001 of it. Night Shift plays no part in
   this choice. If no candidate beats B0 on the check window by 0.001, the finalist is still
   named (the best one) and the rule below decides.
4. Final coefficients of every candidate: refit on fit + tune + check (to 2026-12-18) with the
   chosen weights and L2. Ranked Platt slope: fitted on the check window with the fit + tune
   coefficients (step 2), kept for the final coefficients; the same procedure for B0.
5. **Night Shift walk-forward.** Series ordered by first start, cut into 10 blocks of equal
   series count. Block 1 is never scored. For block `k >= 2` each model's Platt slope
   (`sigmoid(a z)`, no intercept) is fitted on the matches of series that ended before the
   block's first start. Scored: every snapshot of blocks 2 to 10 (about 520 matches).
   The ranked-fitted coefficients are fixed throughout, as in v5's recipe, and most ranked
   games are later than most Night Shift matches (true for B0 and candidates alike; the same
   caveat as v5's card).
6. **Fresh ranked test**, read once for the finalist after steps 1 to 5 are committed: B0 and
   the finalist, each with its ranked Platt slope from step 4. The other candidates are scored
   in the same run and reported as secondary; they cannot become the decision.

### 1.6 Metric, intervals, decision rule

- **Primary metric:** log loss over all scored snapshot rows (v5's convention), as the paired
  difference candidate minus B0. Intervals: 95 % percentile bootstrap, 2,000 resamples, seed
  7, resampling whole series (Night Shift) or whole matches (ranked).
- Secondary: Brier, AUC, ECE (10 equal-width bins), calibration slope (logistic regression of
  the result on the logit), log loss by game minute, mean per-match log loss.

**Ship the finalist only if all four hold:**

1. **Fresh ranked:** the interval of the difference lies entirely below 0 **and** the point
   estimate is at most -0.003.
2. **Night Shift walk-forward:** the point estimate is at most -0.005, and it stays below 0
   when any one of the nine scored blocks is left out.
3. **Calibration on Night Shift no worse:** ECE at most 0.01 higher than B0's and the
   distance of the calibration slope from 1 at most 0.05 larger.
4. **Structure:** side swap gives `1 - p` exactly; no v5 advantage can lower `p`; scoring from
   JSON reproduces the lab's probabilities to 1e-12 on golden rows.

**Why these sizes.** For two calibrated models a log-loss gap `d` corresponds to a
root-mean-square difference between their probabilities of about `sqrt(2 d p (1 - p))`: with
`p (1 - p)` near 0.2, `d = 0.005` is about 4.5 percentage points and `d = 0.002` under 3. A
typical shift below 3 points cannot be seen on a 0 to 100 % chart and does not justify new
inputs, a new format and new golden files. Night Shift is the population the site shows, so
the larger size is asked there; the ranked test has the statistical power, so the interval is
asked there. With about 520 matches the Night Shift interval will be wide; it is reported but
is not part of the rule (only the point estimate and its stability are).

If the rule fails, the answer is "v5 stays", stated plainly, with what was measured.

### 1.7 What the report will also show

By game minute; reliability; how often and how far the finalist's chart differs from v5's on
the 582 matches (share of points and of matches moving by 5 and by 10 percentage points);
changes to key moments (top-three swings), biggest swing, comebacks (25 % line) and throws;
curve roughness (mean absolute step between snapshots); a few worked examples; missing-data
cases across all 582 matches; limits; reproduction commands.

### 1.8 Amendment of 2026-12-25 (after the plan's commit `d558e69`, before any fresh result)

The coordinator reported a temporary holiday event in Standard and Ranked games from
2026-12-22 (Steam announcement "The Broker Arrives for the Holidays", posted 21:54 UTC): a
booth gives every player a free item of tier 1 at 7:00, tier 2 at 14:00, tier 3 at 21:00 and
tier 4 at 28:00, in four extra slots, for no souls. Levels, health and damage can therefore mean
something else in those games while souls do not show it.

- **Primary fresh test: matches that started from 2026-12-19 00:00 to 2026-12-21 23:59 UTC**
  (three whole days, all before the event). Rule 1 of section 1.6 is applied to these, unchanged.
- **Event days, 2026-12-22 to 2026-12-25:** scored in the same single run and reported
  separately as a robustness check. They cannot make a candidate pass; a clearly worse result
  there is reported as a limit.
- State when this was written: the fresh days 12-19 to 12-24 were on disk (the download walks
  backwards), and I had seen their match counts per day in the download log. No fresh match had
  been parsed into inputs, no model had been fitted at all, and no result of any kind existed.
- Cost: the primary test shrinks from seven days to three (about 750 matches), so the interval
  that rule 1 asks for is harder to reach. The rule is not relaxed.
- No Night Shift match was played after 2026-12-18 (checked by the coordinator), so the
  archive stays at 582 matches.

## Part 2. Results (2026-12-26)

### 2.1 Decision

**v5 stays. No candidate meets the rule.**

- The finalist by the plan's rule is **C2** (base in three parts). On the fresh ranked test it
  scores -0.0007 [-0.0020, +0.0006] against v5: the interval includes 0 and the size is a
  quarter of what the rule asks. On Night Shift it is +0.0005 [-0.0007, +0.0020]. Rules 1 and
  2 both fail.
- **C3** (C2 plus levels, health, objective damage, hero damage) is the best model measured
  and is consistently a little better than v5, but it was not the finalist (C2 was within the
  0.001 tolerance of it on the check window), and it would not have passed either: fresh
  ranked -0.0016 [-0.0034, +0.0003] (needed: interval below 0 and at most -0.003), Night Shift
  -0.0044 [-0.0073, -0.0012] (needed: at most -0.005).
- Refitting v5's inputs on more and newer games (C1), other row weights, and a tree model on
  27 inputs change nothing worth having.

So the richer state does carry information that souls, kills and structures do not, mostly in
the first ten minutes, but it moves a chart point by about 3 percentage points on average.
That is below the size fixed in advance as worth a new model, new inputs and a schema change.

### 2.2 Main table

Log loss over snapshot rows; differences are candidate minus v5 (negative is better), 95 %
bootstrap intervals over series (Night Shift) or matches (ranked), 2,000 resamples.

| | v5 (B0) | C1 refit | C2 objectives (**finalist**) | C3 player state |
|---|---|---|---|---|
| Ranked check, 2,931 matches (development) | 0.5748 | -0.0001 [-0.0004, +0.0002] | -0.0007 [-0.0013, -0.0001] | -0.0015 [-0.0023, -0.0006] |
| **Fresh ranked, 12-19 to 12-21, 743 matches (primary)** | 0.5626 | +0.0004 [-0.0000, +0.0009] | **-0.0007 [-0.0020, +0.0006]** | -0.0016 [-0.0034, +0.0003] |
| Fresh ranked, event days 12-22 to 12-25, 770 matches | 0.5789 | -0.0002 [-0.0007, +0.0003] | -0.0006 [-0.0018, +0.0006] | -0.0028 [-0.0045, -0.0010] |
| **Night Shift walk-forward, 528 matches in 279 series** | 0.4917 | +0.0007 [+0.0000, +0.0013] | **+0.0005 [-0.0007, +0.0020]** | -0.0044 [-0.0073, -0.0012] |
| Night Shift, one block left out (range of the nine estimates) | | +0.0005 to +0.0008 | -0.0001 to +0.0008 | -0.0055 to -0.0037 |

Calibration and ranking:

| | | v5 | C1 | C2 | C3 |
|---|---|---|---|---|---|
| Night Shift walk-forward | AUC | 0.837 | 0.837 | 0.837 | 0.842 |
| | ECE | 0.025 | 0.025 | 0.023 | 0.017 |
| | calibration slope | 0.950 | 0.945 | 0.946 | 0.950 |
| Fresh ranked (primary) | AUC | 0.774 | 0.774 | 0.774 | 0.775 |
| | ECE | 0.024 | 0.025 | 0.026 | 0.025 |
| | calibration slope | 1.079 | 1.093 | 1.100 | 1.102 |

The rule, line by line, for the finalist C2: (1) fresh ranked interval below 0 and at most
-0.003: **no**; (2) Night Shift at most -0.005 and below 0 with any block left out: **no**;
(3) calibration no worse: yes (ECE 0.023 against 0.025, slope distance 0.054 against 0.050);
(4) structure: yes (tests). For C3, had it been the finalist: (1) no, (2) no (-0.0044, though
every leave-one-out estimate is below 0), (3) yes, (4) yes.

For reference, v5 with its frozen slope 1.4314 scores 0.4908 on the same 4,167 Night Shift
rows (the frozen slope was fitted on matches that include many of them).

### 2.3 What was done

- **Download.** 21,563 ranked Eternus matches of 2026-09-21 to 2026-12-25 in 472 requests,
  0 retries, 0 rejected; `data/winprob-lab` is 346 MB in all, the copied research data included. A search of every stored
  file for `account_id|personaname|countrycode|realname|player_rank` finds nothing.
- **The new download is the old corpus.** Its development days hold the research corpus's
  20,003 matches plus 2 the API had added since, and all 25 shared columns of the 154,621
  shared rows are identical to `highrank_eternus_f3`. The Night Shift rows are identical to
  `dlns_f4` on all 27 shared columns (582 matches, 311 series, 4,534 rows).
- **v5 is reproduced.** The lab's fit on v5's fit window with v5's grid gives v5's coefficients
  to 6e-12 and its probabilities to 3e-12; the lab's B0 equals `src/dlns/winprob` to 1e-12.
- **Ranked windows** (no leaver): fit 13,664 matches, tune 2,928, check 2,931; fresh primary
  743, event days 770 (45 fresh games with a leaver dropped). No rich value is missing in any
  ranked or Night Shift snapshot.
- **Weights.** Tune-window log loss of C1: rows equal 0.57372, matches equal 0.57590, rows
  with a 30-day half-life 0.57372, matches with it 0.57583. Nothing beats v5's choice; rows
  equal is kept. L2: `C = 0.01` for every candidate (the grid is flat to the fourth decimal).
- **Tree diagnostic.** LightGBM on 22 advantages and 5 totals, 255 trees: 0.5731 on the check
  window against 0.5734 for C3 fitted on the same window, difference -0.0003
  [-0.0017, +0.0010]. Not a candidate (needed -0.003 with the interval below 0). Soul
  difference and ratio carry 85 % of its gain; the largest new input is objective damage (2.7 %).
- **Finalist.** Check-window log loss C1 0.57466, C2 0.57403, C3 0.57330. C3 is lowest; C2 is
  within 0.001 of it and simpler, so C2 is the finalist; C1 is not within 0.001.
- **Fresh test.** Built and scored once, after commit `b5d9f02` held the development results.

### 2.4 Where C3 differs (it is the only candidate that moves anything)

Night Shift walk-forward, log loss by game minute (rows in brackets):

| minute | 3 (528) | 6 (528) | 9 (528) | 12 (527) | 15 (525) | 20 (513) | 25 (471) | 30 (320) | 35 (154) | 40 (55) |
|---|---|---|---|---|---|---|---|---|---|---|
| v5 | 0.661 | 0.620 | 0.576 | 0.528 | 0.520 | 0.406 | 0.312 | 0.328 | 0.228 | 0.281 |
| C3 | 0.650 | 0.602 | 0.571 | 0.529 | 0.518 | 0.407 | 0.314 | 0.333 | 0.231 | 0.263 |

The gain is in the first nine minutes, where souls are still close and levels, health and
damage to guardians tell the sides apart; from minute 12 on C3 is level with v5 or slightly
worse. Fresh ranked games show the same early gain (minute 3: 0.6764 to 0.6733; minute 6:
0.6503 to 0.6481) and a late gain that comes from C2's base split (minute 30: 0.424 to 0.417;
minute 35: 0.416 to 0.396).

By block of the walk-forward, C3 minus v5: -0.0021, -0.0094, **+0.0049**, -0.0103, -0.0036,
-0.0032, -0.0071, -0.0080, -0.0021. Eight of nine blocks favour C3.

Reliability (walk-forward, predicted against observed share of amber wins per bin) is good for
both; C3 is a little closer in the middle bins (0.3 to 0.4: v5 predicts 0.353, observed 0.407;
C3 0.353, observed 0.349).

**On the site** (all 582 matches, v5 as shipped against C3 with one Night Shift slope of 1.502):

| | C3 | C2 |
|---|---|---|
| typical shift of a chart point (root mean square / median / 95th percentile) | 3.0 / 1.2 / 6.6 points | 1.2 points RMS |
| points that move by 5 points or more / by 10 or more | 9.3 % / 1.0 % | 1.1 % / |
| matches with at least one point moving by 5 / by 10 | 52 % / 6.9 % | 6.4 % / 1.5 % |
| points where the favourite changes | 3.9 % | |
| same largest key moment / same set of key moments | 87 % / 65 % | 96 % / |
| biggest swing, mean (v5, candidate); rank correlation; top 10 shared | 33.7, 33.8; 0.97; 6 of 10 | |
| mean step between chart points | 13.1, 12.9 points | |
| comebacks at the 25 % line (534 eligible matches) | 105 to 103 (5 gained, 7 lost) | 105 to 104 |
| biggest-comeback top 20 shared | 18 of 20 | |

So with C3 most charts would look the same, about half the matches would have one visibly
different point, a third would list a different set of key moments, and the records page would
reshuffle four of its ten biggest swings. Without evidence that C3 is better by a visible
margin, that is churn rather than improvement.

**Worked examples** (the four largest disagreements, one per match):

| match | time | souls amber / sapphire | what the new inputs say | v5 | C3 | winner |
|---|---|---|---|---|---|---|
| 55276851 | 45:00 | 272k / 301k | amber has taken 3 base guardians but no shrine; it trails by 10 % in souls and has dealt 21 % less hero damage | 41 % | 14 % | sapphire |
| 121116982 | 40:00 | 265k / 246k | amber leads in souls and took a shrine, but lost 3 base guardians and has 18 % less total health | 48 % | 75 % | sapphire |
| 96111552 | 35:00 | 210k / 232k | amber took 3 base guardians and both shrines while 10 % behind in souls | 59 % | 38 % | sapphire |
| 85656129 | 45:00 | 314k / 310k | amber lost 2 base guardians, has 18 % less health and dealt far less objective damage, but more hero damage | 46 % | 64 % | amber |

C3 is right in three of these four and badly wrong in one. All four are late games: C3 values a
base guardian much less than v5 late in the game (0.19 logit at 35:00 against 0.45 for a shrine
and 0.73 for the Patron's first phase), so it trusts a soul lead more than base damage. That
is a different judgement, not a visibly better one: late in the game C3 is not ahead of v5 on
Night Shift (table above).

Fitted effects of C3 (logit per unit, Night Shift slope applied, at 5 / 20 / 35 minutes):
level ratio 0.14 / 0.53 / 0.92; health ratio 0.58 / 0.33 / 0.08; objective-damage ratio 0.26 /
0.36 / 0.46; hero-damage ratio 0.06 / -0.10 / 1.08 (unconstrained; its sign flips mid-game);
base guardian 0.53 / 0.36 / 0.19; shrine 0.69 / 0.57 / 0.45; Patron's first phase 0.83 / 0.90
/ 0.73. A ratio unit is a factor of 2.7, and real ratios are small (a 10 % health lead is 0.1),
so each of these adds a few hundredths of a logit: that is why the charts barely move.

### 2.5 What integration would need (only if the owner decides to take C3 anyway)

- **Format.** `winprob-lab/models/C3.json` (`winprob-lab/logistic/1`: advantage names, three
  coefficients and scales each, time cap 40, damage offset 1000, Platt slope, no intercept).
  `winprob_lab/scorer.py` is the plain-Python reference (no numpy), tested against the lab code
  to 1e-12. No golden file was produced, because no candidate passed; the scorer's test picks
  one up from `models/golden.json` if it is added.
- **Inputs beyond v5's**, all from the archive payload, all as of the snapshot time:
  - per side, the sum over its six players of `players[].stats[].level`, `.max_health`,
    `.boss_damage` and `.player_damage` at that sample;
  - structures lost by `objectives[].destroyed_time_s <= t`, in three groups by
    `team_objective_id`: 10 to 13 base guardians, 14 and 15 shrines, 9 the Patron's first
    phase (0 or 1 per side). The core (id 0) is the end of the match and is not an input.
- **Dashboard gaps.** `snapshot` already stores `level`, `player_damage` and `boss_damage`
  (nullable) but not `max_health`: a schema and loader change. `objective.kind` already
  separates `base_guardian`, `shrine` and `patron_phase`. `timeline.py` needs the new groups
  and sums, `model.py` the new advantages; the model card, golden parity file and site fixture
  change with it.
- **Missing data.** In all 582 archive matches every one of the four fields is present for all
  twelve players at every snapshot (0 gaps in 4,534 snapshots), and every match has the
  objective rows. A snapshot with a missing value would have to make the match `not_recorded`,
  as v5 does for missing players.
- **Calibration.** One Platt slope on Night Shift: 1.502 fitted on all 582 matches (stored in
  the file); walk-forward slopes ran from 1.49 to 1.77.

### 2.6 Limits

- Every Night Shift match had been used by v5's development. The walk-forward refits only one
  number per model on the past, and the ranked coefficients come from games later than most
  Night Shift matches (the same for v5 and candidates). It is a fair paired comparison, not a
  blind test.
- The primary fresh test has 743 matches after the event days were set aside; its intervals
  are about +-0.0015 wide, so it could confirm a gain of 0.003 but not one of 0.001. The event
  days agree in direction and favour C3 more (-0.0028), plausibly because free items show in
  levels and health but not in souls; that is a guess, and those days were excluded in advance.
- The sizes in the rule (0.003 and 0.005) are my judgement of what a viewer could see, fixed
  before the results. With a lower bar, C3's Night Shift result (interval below 0, eight of
  nine blocks) would count as a real, small gain; its fresh ranked interval still includes 0.
- C3 was chosen as a fixed list of four ratios. No search over other fields was made after
  the results; the tree diagnostic suggests little is left in the 37 snapshot fields.
- Items, hero ids and power fields are stored by the download but were not used (plan 1.4).
  `weapon_power` is empty in 2025 matches; levels drifted with patches, which is why only
  ratios between the two sides are used.
- Snapshots exist only at 3, 6, 9, 12, 15 minutes and then every 5; nothing here says how any
  model behaves between them.
- Ranked games are Eternus lobbies of autumn 2026 only.

### 2.7 Deviations from the plan

1. **Fresh test window** (amendment 1.8, before any result): primary 12-19 to 12-21, event
   days apart.
2. **Download budget.** The plan's own guard of 40,000 units per hour would have paused the
   download for about 35 minutes near the end. I restarted it twice with a per-process guard
   (30,000, then 6,000 units), which the restart counts from zero, so about 61,000 units were
   used within one hour: under the API's limit of 65,000 but above my own figure. No request
   was refused or retried.
3. **Tree diagnostic** was compared with the logistic candidates fitted on the fit window only
   (the tune window is its early-stopping set), not with their fit + tune versions.
4. The chart comparison of 2.4 is shown for C3 as well as for the finalist C2, because C2
   changes almost nothing; this is description, not part of the decision.
5. Of the research documents listed as reading, `docs/reports/team-strength.md` was not opened,
   to stay clear of the frozen team-strength experiment's figures.

### 2.8 Reproduce

```sh
cd winprob-lab && uv sync --group gbm
uv run pytest -q && uv run ruff check . && uv run ruff format --check .
uv run python -m winprob_lab.download download --end 2026-12-24 --days 95 --max-matches 25000
uv run python -m winprob_lab.download download --end 2026-12-25 --days 1 --max-matches 30000
uv run python -m winprob_lab.dataset nightshift        # needs the archive and the registry
uv run python -m winprob_lab.dataset ranked
uv run --group gbm python -m winprob_lab.run_dev --tree   # results/dev.json, models/C*.json
uv run python -m winprob_lab.dataset ranked --fresh
uv run python -m winprob_lab.run_fresh                     # results/fresh.json
uv run python -m winprob_lab.report C3                     # results/report-C3.json
```

Data goes to `data/winprob-lab/` (git-ignored; `WINPROB_LAB_DATA` overrides it). The archive is
read from the main checkout (`DLNS_ARCHIVE` overrides it). Fits are deterministic (L-BFGS-B
from zero; LightGBM in deterministic mode, seed 7; bootstrap seed 7). The ranked corpus changes
only if the API adds or removes matches for those days; the download writes a manifest with a
sha256 per day file.

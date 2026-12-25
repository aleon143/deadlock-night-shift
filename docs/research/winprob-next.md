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

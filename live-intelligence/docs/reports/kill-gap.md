# Win probability when the kill count is incomplete (2026-12-21)

After 12 s without trusted frames, or when the analyzer starts after 0:30 of game time, the
kill count is incomplete for the rest of the game. The model then has no kill inputs, and
because its tiers are nested it falls to tier 1 (clock and souls) until the end
([restart-test.md](restart-test.md)). This report asks whether something better can be used in
that state, decides by a rule written before any result, and measures the change.
DLNS match data originates from the dlns-stats community project.

## 1. Plan and decision rule (written before any result was computed)

**Simulation.** API features and outcomes only (`label_source = api`), from the matches of
`dlns_f3`, split chronologically as for v5 (train 341 matches, validation 105, test 102).
Rows are the API stats snapshots after the interruption.

- *Gap* of 15, 30, 60 or 180 s: per match 20 random gaps, start uniform between 0:30 and the
  end minus the gap (seed 7). Rows: snapshots at or after the gap's end.
- *Late start* at 5, 10, 15, 20 and 30 min: rows are the later snapshots.

What is known after the interruption follows the engine's rules, not an assumption:

| Input | After a gap | After a late start |
|---|---|---|
| souls, players alive, structures | known (read as current state) | known |
| cumulative kills | incomplete: the deaths of the gap are missing | incomplete: every earlier death is missing |
| kills in the last 180 s | complete again 180 s after the gap ends | complete 180 s after the start |
| souls gained per 180 s | known | known once the start is as old as the feature's span |
| Mid Boss claims | known for a gap under 30 s (credit icons, `CREDIT_GAP_S`), unknown after | known for a start by 5:00 (`FEED_KNOWN_FROM_S`), unknown after |

**Options.**

- **A, today:** tier 1.
- **B, incomplete count as if complete:** v5's tiers with the short kill count and the short
  180 s count; the tier is 3 when the Mid Boss count is known, else 2. **B+** also feeds the
  short Mid Boss count, so always tier 3. A second variant removes only the deaths that also
  respawned inside the gap, since the engine counts a player found dead after a gap.
- **C, refit without cumulative kills:** the v5 recipe (`highrank-dlnscal`, seed 7, same data,
  logistic only) on souls, players alive and structures (**C-min**); the same plus the 180 s
  kills where they are known (**C-k**); plus Mid Boss claims where they are known (**C-km**).
  C2 is the model without structures, for a broadcast whose minimap is not usable.
- **D, no refit:** v5's tier 3 with the unknown terms left out (their difference taken as 0):
  **D-min** leaves out cumulative kills, 180 s kills and Mid Boss; **D-k** and **D-km** use the
  180 s kills and Mid Boss claims where known. D2 is tier 2 without its kill terms.

Tiers 1-3 of v5 are not refitted in any option.

**Measures.** Log loss, Brier score and calibration error (10 bins), with 95 % intervals from
1000 match-level paired bootstrap resamples against A; and the distance to the probability v5
tier 3 gives on the complete features (median, 95th percentile, max, in points).

**Rule.** Decided on DLNS validation only. DLNS train is shown as a second sample (only the
Platt slopes were fitted on it); it does not decide.

1. *Outcome guard.* An option is eligible only if its log loss and its Brier score are not
   above A's (point estimates) in both pools: all gaps together, all late starts together.
2. *Purpose.* An eligible option must be closer than A to the complete tier-3 probability, in
   median and in 95th percentile, in both pools. Eligible options are ranked by the 95th
   percentile.
3. *Simplicity.* Preferred in this order: D before C (no new model); min before k before km
   (fewer cases). A simpler option is taken over the best-ranked one unless that one is better
   by more than 0.5 points of 95th-percentile distance, or by more than 0.002 of log loss, in
   either pool.
4. *B.* B and B+ use a count known to be short by an amount the engine cannot know. Either is
   chosen only if it is eligible and its 95th-percentile distance is the lowest in every single
   scenario (each gap length, each start time) by more than 0.5 points over the best C or D.
5. If no option passes 1 and 2, nothing is built.

The DLNS test split is read once, after the decision, for A, the chosen option and the
complete tier 3. It is exploratory and changes nothing.

An interval that includes 0 is reported as such: the outcome guard asks only that the option
is not worse on average, and the claim made for the change is consistency, not accuracy.

## 2. Result on DLNS validation (105 matches)

Reproduce: `uv run python scripts/kill_gap.py` (validation and train, about 3 minutes; output
`data/eval/kill_gap/kill_gap_val_train.json`, not in Git). Distances are in points of win
probability from v5 tier 3 on the complete features. "minus A" is the paired difference from
tier 1; an interval that includes 0 is not an established difference.

**All gaps (30,182 rows: 20 gaps of each length per match, snapshots after the gap).**

| Option | Log loss | minus A [95 %] | Brier | minus A [95 %] | ECE | minus A [95 %] | Distance: median / p95 / max |
|---|---|---|---|---|---|---|---|
| complete tier 3 (no interruption) | 0.3504 | -0.0191 [-0.0384, +0.0016] | 0.1111 | -0.0064 [-0.0137, +0.0008] | 0.057 | -0.009 [-0.024, +0.008] | 0.0 / 0.0 / 0.0 |
| A, tier 1 (today) | 0.3695 |  | 0.1174 |  | 0.065 |  | 2.1 / 16.3 / 47.7 |
| B | 0.3649 | -0.0046 [-0.0117, +0.0026] | 0.1159 | -0.0015 [-0.0040, +0.0011] | 0.059 | -0.006 [-0.016, +0.004] | 0.8 / 14.2 / 48.8 |
| B+ | 0.3504 | -0.0190 [-0.0383, +0.0016] | 0.1111 | -0.0064 [-0.0137, +0.0008] | 0.057 | -0.008 [-0.024, +0.008] | 0.0 / 0.8 / 6.9 |
| Bh | 0.3649 | -0.0046 [-0.0116, +0.0027] | 0.1159 | -0.0015 [-0.0040, +0.0011] | 0.059 | -0.006 [-0.016, +0.004] | 0.8 / 14.2 / 48.7 |
| C-min | 0.3508 | -0.0187 [-0.0360, -0.0002] | 0.1112 | -0.0063 [-0.0130, +0.0005] | 0.059 | -0.006 [-0.021, +0.008] | 0.6 / 3.1 / 6.4 |
| **C-k** | 0.3516 | -0.0179 [-0.0360, +0.0016] | 0.1114 | -0.0060 [-0.0130, +0.0008] | 0.057 | -0.008 [-0.023, +0.010] | 0.4 / 2.0 / 6.4 |
| C-km | 0.3514 | -0.0181 [-0.0362, +0.0016] | 0.1113 | -0.0061 [-0.0131, +0.0007] | 0.057 | -0.008 [-0.023, +0.010] | 0.4 / 2.0 / 6.4 |
| D-min | 0.3533 | -0.0162 [-0.0353, +0.0035] | 0.1120 | -0.0055 [-0.0128, +0.0018] | 0.058 | -0.008 [-0.020, +0.008] | 1.0 / 4.2 / 7.7 |
| D-k | 0.3530 | -0.0165 [-0.0352, +0.0037] | 0.1119 | -0.0056 [-0.0127, +0.0016] | 0.058 | -0.008 [-0.022, +0.009] | 0.6 / 2.9 / 7.7 |
| D-km | 0.3528 | -0.0167 [-0.0356, +0.0035] | 0.1118 | -0.0057 [-0.0129, +0.0015] | 0.057 | -0.008 [-0.022, +0.009] | 0.6 / 2.9 / 8.4 |
| C2 (no structures) | 0.3703 | +0.0008 [-0.0045, +0.0066] | 0.1176 | +0.0002 [-0.0018, +0.0022] | 0.065 | -0.000 [-0.010, +0.016] | 1.8 / 17.2 / 48.5 |
| D2 (no structures) | 0.3711 | +0.0016 [-0.0038, +0.0073] | 0.1179 | +0.0004 [-0.0015, +0.0024] | 0.066 | +0.000 [-0.008, +0.015] | 2.1 / 17.3 / 48.4 |

**All late starts (1,978 rows).**

| Option | Log loss | minus A [95 %] | Brier | minus A [95 %] | ECE | minus A [95 %] | Distance: median / p95 / max |
|---|---|---|---|---|---|---|---|
| complete tier 3 (no interruption) | 0.3765 | -0.0183 [-0.0399, +0.0042] | 0.1207 | -0.0065 [-0.0144, +0.0013] | 0.063 | -0.008 [-0.022, +0.015] | 0.0 / 0.0 / 0.0 |
| A, tier 1 (today) | 0.3948 |  | 0.1271 |  | 0.071 |  | 2.2 / 16.9 / 47.7 |
| B | 0.3923 | -0.0025 [-0.0100, +0.0050] | 0.1262 | -0.0010 [-0.0034, +0.0016] | 0.066 | -0.005 [-0.015, +0.007] | 0.8 / 15.7 / 48.7 |
| B+ | 0.3771 | -0.0177 [-0.0391, +0.0045] | 0.1208 | -0.0064 [-0.0144, +0.0014] | 0.064 | -0.007 [-0.020, +0.020] | 0.2 / 2.0 / 9.9 |
| C-min | 0.3765 | -0.0183 [-0.0374, +0.0020] | 0.1207 | -0.0065 [-0.0139, +0.0007] | 0.065 | -0.006 [-0.019, +0.014] | 0.6 / 3.1 / 6.4 |
| **C-k** | 0.3776 | -0.0172 [-0.0371, +0.0044] | 0.1210 | -0.0062 [-0.0137, +0.0015] | 0.063 | -0.008 [-0.020, +0.024] | 0.4 / 2.0 / 5.5 |
| C-km | 0.3773 | -0.0174 [-0.0376, +0.0043] | 0.1209 | -0.0063 [-0.0139, +0.0014] | 0.063 | -0.008 [-0.020, +0.023] | 0.4 / 2.0 / 5.5 |
| D-min | 0.3782 | -0.0166 [-0.0374, +0.0048] | 0.1213 | -0.0059 [-0.0139, +0.0021] | 0.064 | -0.007 [-0.019, +0.011] | 1.1 / 4.2 / 7.7 |
| D-k | 0.3784 | -0.0164 [-0.0372, +0.0054] | 0.1212 | -0.0059 [-0.0137, +0.0018] | 0.063 | -0.008 [-0.021, +0.015] | 0.6 / 2.7 / 5.9 |
| D-km | 0.3781 | -0.0167 [-0.0378, +0.0053] | 0.1211 | -0.0060 [-0.0138, +0.0018] | 0.063 | -0.008 [-0.021, +0.016] | 0.6 / 2.7 / 5.9 |
| C2 (no structures) | 0.3962 | +0.0014 [-0.0044, +0.0075] | 0.1274 | +0.0003 [-0.0017, +0.0024] | 0.069 | -0.003 [-0.010, +0.016] | 1.9 / 17.8 / 48.5 |
| D2 (no structures) | 0.3967 | +0.0019 [-0.0039, +0.0080] | 0.1276 | +0.0004 [-0.0016, +0.0026] | 0.068 | -0.003 [-0.009, +0.015] | 2.2 / 17.4 / 48.4 |

(Bh equals B for a late start.)

What the tables say:

- **The loss is the lockout, not the kills.** B+ (tier 3 on the short counts) is within 0.8
  points of the complete tier 3 in 95 % of the gap rows, and has the same log loss. The kill
  terms carry little weight in v5. What tier 1 lacks is players alive and structures.
- **Structures are what matters.** Without them (C2, D2) nothing is gained over tier 1 on
  validation. With them every C and D option is within about 3-4 points of the complete tier 3
  at the 95th percentile, against 16-17 for tier 1.
- **B as the code stands does not help beyond 30 s:** the Mid Boss count is unknown then, so B
  is tier 2, which has no structures (p95 distance 17 points for gaps of 30 s or more).
- **Outcome accuracy: better on average, not established.** C-k against tier 1 is -0.0179
  [-0.0360, +0.0016] in log loss over the gaps and -0.0172 [-0.0371, +0.0044] over the late
  starts. Both intervals include 0, as does the interval of the complete tier 3 itself
  (-0.0191 [-0.0384, +0.0016]). Calibration error is the same within noise.
- A gap of 15 s hides 0.45 kills on average (95th percentile 2), 60 s 1.8 (5), 180 s 5.6
  (11). Deaths that also respawn inside the gap, the only ones the engine cannot count
  afterwards, are 0.06, 1.1 and 4.8.

Per scenario, tier 1 against the chosen option:

| Scenario | Rows | A: distance median / p95 / max | C-k: distance | C-k log loss minus A [95 %] |
|---|---|---|---|---|
| gap 15 s | 7732 | 2.1 / 16.3 / 47.7 | 0.4 / 2.0 / 6.4 | -0.0175 [-0.0356, +0.0013] |
| gap 30 s | 7718 | 2.1 / 16.3 / 47.7 | 0.4 / 2.0 / 6.4 | -0.0181 [-0.0359, +0.0015] |
| gap 60 s | 7666 | 2.1 / 16.3 / 47.7 | 0.4 / 2.1 / 5.7 | -0.0176 [-0.0352, +0.0018] |
| gap 180 s | 7066 | 2.2 / 16.9 / 47.7 | 0.4 / 2.1 / 6.4 | -0.0184 [-0.0375, +0.0025] |
| start at 5 min | 768 | 1.9 / 12.4 / 47.7 | 0.5 / 1.9 / 5.5 | -0.0091 [-0.0216, +0.0042] |
| start at 10 min | 558 | 2.2 / 14.8 / 47.7 | 0.4 / 2.1 / 5.5 | -0.0127 [-0.0298, +0.0059] |
| start at 15 min | 348 | 2.7 / 17.9 / 47.7 | 0.3 / 2.0 / 5.5 | -0.0187 [-0.0442, +0.0090] |
| start at 20 min | 243 | 3.1 / 20.7 / 47.7 | 0.3 / 1.8 / 4.2 | -0.0228 [-0.0582, +0.0163] |
| start at 30 min (41 matches) | 61 | 7.0 / 38.1 / 47.7 | 0.2 / 1.4 / 2.0 | -0.1286 [-0.2024, -0.0544] |
| gaps, first 180 s after | 6022 | 1.7 / 10.5 / 47.7 | 0.6 / 3.0 / 6.4 | -0.0088 [-0.0178, +0.0005] |
| gaps, later | 24160 | 2.3 / 17.8 / 47.7 | 0.3 / 1.9 / 5.5 | -0.0202 [-0.0409, +0.0023] |

## 3. Decision

The rule, applied by `data/eval/kill_gap/apply_rule.py` to the validation file:

1. Eligible: B, B+, Bh and every C and D option with structures. **C2 and D2 are not** (log
   loss above tier 1's in both pools).
2. All eligible options are closer than tier 1 in median and 95th percentile in both pools.
   Ranked by 95th percentile among C and D: C-km and C-k (2.0 / 2.0), D-km (2.9 / 2.7), D-k
   (2.9 / 2.7), C-min (3.1 / 3.1), D-min (4.2 / 4.2).
3. D-min, D-k, D-km and C-min are behind the best by 2.2, 0.9, 0.8 and 1.1 points, more than
   the 0.5 allowed. C-k equals C-km to 0.01 points and is simpler: **C-k is chosen.** Mid Boss
   claims add nothing.
4. B+ is not the lowest by more than 0.5 points in every scenario (a start at 5 min: 1.6
   against 1.9; at 10 min it is worse, 3.1 against 2.1). B is worse from 30 s on. Not chosen.

**Chosen: C-k.** When the kill count is incomplete and structure state is known, the
probability comes from a model fitted by the v5 recipe on souls, players alive and structures,
with the kills of the last 180 s once that count is whole again (180 s after the gap). Without
structure state nothing changes: tier 1.

The two fitted models (weight per unit at an even game, as `early, late, mid-game bump`,
after the Platt slope; L2 strength 0.01 as for v5's tiers, Platt slopes 1.398 and 1.411):

| Feature | `structures` | `structures_k180` | v5 tier 3 |
|---|---|---|---|
| log soul ratio | 2.72, 6.30, 4.41 | 2.83, 5.88, 4.21 | 2.77, 6.02, 3.97 |
| soul difference (k) | 0.088, 0.018, 0.002 | 0.086, 0.018, 0.002 | 0.076, 0.019, 0.001 |
| kills (cumulative) | not used | not used | 0.021, 0, 0 |
| kills, last 180 s | not used | 0, 0.063, 0 | 0, 0.057, 0 |
| players alive | 0, 0.393, 0 | 0, 0.347, 0 | 0, 0.358, 0 |
| guardians | 0, 0.063, 0 | 0, 0.095, 0 | 0, 0.127, 0 |
| walkers | 0, 0.410, 0 | 0, 0.443, 0 | 0, 0.474, 0 |
| base structures | 0.424, 0.424, 0 | 0.430, 0.429, 0 | 0.446, 0.430, 0 |
| Mid Boss claims | not used | not used | 0.116, 0, 0 |

Refitting v5's own tier 3 feature set with this code and data gives v5's tier 3 back
(coefficients and Platt slope equal to 1e-9; the script and the bundle builder refuse to go on
otherwise), so the new models come from the same recipe and rows.

### Second sample: DLNS train (341 matches; the Platt slopes were fitted on it)

| Option | Gaps: log loss minus A [95 %] | Gaps: distance | Late starts: log loss minus A [95 %] | Late starts: distance |
|---|---|---|---|---|
| A, tier 1 | (0.4029) | 1.6 / 12.3 / 68.8 | (0.4404) | 1.7 / 12.7 / 68.8 |
| complete tier 3 | -0.0224 [-0.0375, -0.0099] | 0 | -0.0240 [-0.0418, -0.0093] | 0 |
| B+ | -0.0221 [-0.0372, -0.0095] | 0.0 / 0.8 / 7.7 | -0.0228 [-0.0410, -0.0083] | 0.2 / 2.1 / 8.5 |
| C-min | -0.0200 [-0.0349, -0.0080] | 0.4 / 2.7 / 7.4 | -0.0212 [-0.0384, -0.0069] | 0.5 / 2.7 / 7.4 |
| C-k | -0.0207 [-0.0359, -0.0083] | 0.3 / 1.9 / 7.4 | -0.0222 [-0.0400, -0.0078] | 0.3 / 1.8 / 4.8 |
| D-k | -0.0199 [-0.0359, -0.0069] | 0.6 / 2.5 / 8.3 | -0.0225 [-0.0412, -0.0074] | 0.6 / 2.4 / 4.9 |
| C2 (no structures) | -0.0056 [-0.0096, -0.0026] | 1.3 / 10.5 / 58.1 | -0.0060 [-0.0107, -0.0025] | 1.4 / 11.2 / 58.1 |

Train agrees with validation on C-k and here the intervals exclude 0. It disagrees on C2:
on train the model without structures is a little better than tier 1 (-0.0056), on validation
it is not (+0.0008). The rule decides on validation, so C2 is not built; see Limits.

### DLNS test (102 matches), read once after the decision: exploratory

| Pool | Option | Log loss | minus A [95 %] | Brier | minus A [95 %] | ECE | Distance: median / p95 / max |
|---|---|---|---|---|---|---|---|
| gaps (27,869 rows) | complete tier 3 | 0.3790 | -0.0062 [-0.0273, +0.0169] | 0.1199 | -0.0033 [-0.0100, +0.0039] | 0.034 | 0 |
| | A, tier 1 | 0.3852 | | 0.1232 | | 0.051 | 1.9 / 14.7 / 35.5 |
| | C-k | 0.3773 | -0.0079 [-0.0279, +0.0146] | 0.1195 | -0.0037 [-0.0100, +0.0033] | 0.041 | 0.3 / 1.9 / 6.2 |
| late starts (1,793 rows) | complete tier 3 | 0.4110 | -0.0032 [-0.0274, +0.0234] | 0.1321 | -0.0026 [-0.0104, +0.0056] | 0.030 | 0 |
| | A, tier 1 | 0.4142 | | 0.1347 | | 0.042 | 2.0 / 15.1 / 35.5 |
| | C-k | 0.4088 | -0.0054 [-0.0280, +0.0201] | 0.1316 | -0.0031 [-0.0104, +0.0048] | 0.037 | 0.3 / 1.9 / 4.8 |

`uv run python scripts/kill_gap.py --split test --options A,C-k`. Same picture: much closer to
the complete tier 3, no established difference in accuracy.

## 4. What was built

- **`models/v6`** (`v6+14d4c965-bfcb9e40`): v5's manifest with a `kills_unknown` section holding
  the two models. Tiers 1-3, prior and calibration are copied, not refitted. Built by
  `uv run python -m dlns_live.ml.kills_unknown --base v5 --name v6`, which refuses to
  overwrite a directory or to run on other data than the base's. `models/current` was pointed
  at v6 after review; `models/` is not in Git.
- **`ml/kills_unknown.py`**: the models, their fit and the bundle builder. **`ml/model.py`**:
  the bundle loads and saves the optional section. The manifest schema is unchanged: v5 and
  older load as before, and older code loads v6 and ignores the section.
- **`ml/inference.py`**: when neither side's cumulative kills are given and a kills-unknown
  model has all its inputs, it gives the probability. `Prediction.variant` names it
  (`structures_k180` or `structures`); `tier` stays 1 and `missing` still lists the kill keys.
  A given kill count is never set aside, and `max_tier` (evaluation) switches the models off.
- **`pipeline.py`**: `win_probability.variant` in the published state, only when one was used.
  **Overlay**: "Model tier 1 + structures, no kill count"; the debug page shows the variant.
- **The engine is not changed.** `kills_complete`, the kill counts, the features and the
  events are what they were: the count is still marked incomplete, the kill features are
  still `None`, and no kill, claim or structure is filled in. The models simply do not ask
  for the count.

## 5. Uninterrupted games are unchanged

Every tick of the seven 1080p scans (`kSoLtekXbKk`, `kSoLtekXbKk_g2`, `qp0mpcj7qYs`,
`dzTBAt8Ec7c`, `N1SiFHm7XiA`, `XvxxODx2enQ`, `mALd-gdHnHQ_d46`) through
`cv_eval.run_engine` with the minimap, with and without the registry `Store`: 81,438 ticks,
44,712 with a prediction. Dumped (state, features, events, clock decision, prediction) from
the code at HEAD (`a1fbde7`) and from the new code, and compared line by line
(`data/eval/kill_gap/tick_dump.py`, `tick_compare.py`).

| Compared with HEAD + v5 | Ticks that differ | Where |
|---|---|---|
| new code, v5 | 0 of 81,438 | |
| new code, v6 | 11,196 (5,598 per registry setting), in the prediction only | every one has `kills_complete` false at HEAD; all were tier 1 |

State, features, events and clock are identical on every tick in both comparisons, and so is
every prediction made with a complete kill count. Of the 11,334 predictions made with an
incomplete count, 138 are unchanged (players alive or structures not known on that tick).
The differences, per game (registry on; the same without):

| Scan, match | Why the count is incomplete | Ticks | Change in probability: median / p95 / max |
|---|---|---|---|
| `kSoLtekXbKk_g2`, 112714806 | first seen at 1:31 of game time (after 0:30) | 1,546 | 0.7 / 5.4 / 13.3 points |
| `dzTBAt8Ec7c`, 85225088 | first seen at 1:13 | 2,039 | 1.5 / 5.6 / 12.3 |
| `dzTBAt8Ec7c`, 85234319 | first seen at 0:41 | 1,994 | 2.0 / 9.9 / 16.6 |
| `XvxxODx2enQ`, 104761941 | a forward clock jump at 37:23, 21 s before the end | 19 | 8.5 / 8.8 / 8.8 |

The restart replay (§6) confirms it on the stored OBS run: with v6 the uninterrupted run has
the same tier and probability as with v5 at all 1,726 predictions.

**Tests.** `tests/test_kill_gap.py` (engine and pipeline on synthetic frames, a hand-written
bundle): an uninterrupted game is predicted exactly as by the same bundle without the section;
after a 20 s gap and after a start at 10:00 the state stays `kills_complete: false`, no kill
feature is offered, the variant is used and reacts to a dead player; without structure state
it is tier 1. On the code at HEAD the three new-behaviour tests fail and the four
unchanged-behaviour tests pass (`data/eval/kill_gap/tests_on_head.txt`).
`tests/ml/test_kills_unknown.py`: complete kills give the same prediction with and without
the models, side swap, monotone advantages, old bundles, malformed sections refused, and the
gap simulation itself. Suite: 1,004 pass (978 before); `tests/test_misread_guard_traps.py`
included. Clock and match-ID code are not touched.

## 6. End to end: the restart replay (one game, an illustration)

The stored frames of the real OBS run of week 57 (match 107374334) replayed with a restart at
five game times, as in [restart-test.md](restart-test.md), once with v5 (before,
`data/eval/restart/sim.txt`) and once with v6 (`data/eval/kill_gap/restart_sim.py`, output
`restart_sim_v6.txt`). Distance to the uninterrupted run's probability from the restart to
the end, median / p95 / max in points. With v6 the uninterrupted run itself is identical to
v5's at all 1,726 predictions.

| Restart at game second | Case | v5 (tier 1) | v6 | Predictions with v6: tier 1 / `structures` / `structures_k180` |
|---|---|---|---|---|
| 10 | resumed, 30 s lost | 2.1 / 9.9 / 26.3 | 0.3 / 2.4 / 10.1 | 2 / 179 / 1499 |
| 300 | new session, 10 s lost | 2.8 / 10.6 / 30.9 | 0.4 / 2.5 / 30.9 | 10 / 171 / 1235 |
| 300 | resumed, 15 s lost | 2.8 / 10.6 / 26.3 | 0.4 / 2.5 / 10.1 | 2 / 178 / 1233 |
| 300 | resumed, 60 s lost | 2.9 / 10.6 / 26.3 | 0.4 / 2.5 / 10.1 | 2 / 178 / 1185 |
| 900 | new session, 10 s lost | 4.1 / 13.4 / 26.3 | 0.3 / 6.7 / 19.9 | 78 / 94 / 669 |
| 900 | resumed, 15 s lost | 4.2 / 13.4 / 26.3 | 0.3 / 4.8 / 10.5 | 2 / 167 / 669 |
| 900 | resumed, 60 s lost | 3.7 / 14.4 / 26.3 | 0.3 / 6.2 / 10.5 | 3 / 148 / 640 |
| 1200 | new session, 10 s lost | 2.2 / 10.6 / 19.9 | 0.3 / 8.8 / 19.9 | 90 / 90 / 391 |
| 1200 | resumed, 15 s lost | 2.2 / 10.3 / 12.1 | 0.2 / 3.1 / 7.0 | 2 / 177 / 390 |
| 1200 | resumed, 60 s lost | 2.1 / 10.6 / 12.1 | 0.2 / 5.3 / 7.7 | 2 / 176 / 343 |
| 1500 | new session, 10 s lost | 1.7 / 6.4 / 41.6 | 0.1 / 6.4 / 41.6 | 77 / 100 / 97 |
| 1500 | resumed, 15 s lost | 1.7 / 5.4 / 8.2 | 0.0 / 0.3 / 8.2 | 3 / 173 / 95 |
| 1500 | resumed, 60 s lost | 1.6 / 2.1 / 2.3 | 0.1 / 0.3 / 0.5 | 2 / 172 / 50 |

(Tier 1 includes the one or two predictions at tier 0. All 30 runs are in the output file;
the 13 runs that kept a complete count are identical to before.)

- The median distance falls from 1.6-4.2 points to 0.0-0.4 in every interrupted run.
- Kill counts, `kills_complete` (false), Mid Boss events, the winner and the match are the
  same as before in all 30 runs: the change is in the prediction only.
- **A new session started late is still on tier 1 for 75-90 s** (restarts at 900, 1200 and
  1500), until the minimap tracker has decided which structures were already gone
  (`lost_before_join`). The 95th percentile (6.4-8.8) and the maximum (19.9, 41.6) of those
  runs come from that stretch. A resumed session keeps its structure state and has no such
  stretch.

## 7. Limits and what is not solved

- **Accuracy is not established.** On validation and on test the log-loss gain over tier 1
  has an interval that includes 0 (it excludes 0 only on train, where the Platt slopes were
  fitted). The claim is consistency with the uninterrupted probability, measured against v5's
  own tier 3, which is itself not shown to beat tier 1 on outcomes.
- **Simulated on API features.** Players alive and structures are taken as known right after
  the interruption. Live, players alive need three readings, structures at a late join 75-90 s
  (above), and both carry reading errors the simulation does not have. The end-to-end check
  is one game.
- **No structure state, no gain.** On a broadcast whose minimap cannot be read (D37), an
  incomplete count still means tier 1. A model on souls and players alive alone was not better
  than tier 1 on validation (+0.0008 [-0.0045, +0.0066]) but was on train (-0.0056 [-0.0096,
  -0.0026]); the rule decided on validation. It could be looked at again with more matches.
- **The kill count itself stays incomplete** for the rest of the game, and the overlay's
  kill numbers are as short as before. Tier 3 on the short count (B+) would be closer still
  after a short gap (p95 0.4-1.4 points against 2.0), but the engine cannot bound how many
  kills it missed, and after a late start at 10 min B+ was worse; a rule by gap length was
  not built.
- **Mid Boss claims are not used** after an interruption (no gain on validation), so a claim
  moves the probability only through souls and structures. The engine's own rule stands: a
  claim count is unknown after 30 s without the credit boxes or a start after 5:00.
- The probability steps a little when the model changes: at the interruption (tier 3 to
  `structures`, median 0.6 points in the simulation) and 180 s later (to `structures_k180`).
- Snapshot times only (3, 6, 9, ... minutes), as for every model here; 20 random gaps per
  match and length, one seed.
- `tier` is 1 for these predictions by choice (so nothing that reads `tier` takes them for a
  complete count); the `predictions` table stores `tier` only, the variant is in the stored
  state (`win_probability.variant`).

Scripts and raw output: `scripts/kill_gap.py`, `src/dlns_live/ml/kills_unknown.py`, and
`data/eval/kill_gap/` (git-ignored: result files, `apply_rule.py`, `tables.py`,
`tick_dump.py`, `tick_compare.py`, `restart_sim.py`).

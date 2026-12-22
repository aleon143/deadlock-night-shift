# Win probability (F18)

Each match page shows, for every stats snapshot, the chance that each side goes on to win, given
what had happened so far. It also lists the match's **key moments**: the largest swings in that
chance. The records page ranks matches by their **biggest swing**. All three come from a frozen
copy of the research model v5. The pipeline computes them in `src/dlns/winprob/`, the export writes
them to `page-match` and `page-leaderboards` (contract 1.6.0, [schema.md](schema.md)), and the site only
draws them.

It is an estimate of what usually happens from a given game state, not a prediction or a
rating. It knows nothing about the teams or the players, so it does not rate them (owner decision:
player skill stays out; Elo stays hidden).

## Model card

| | |
|---|---|
| Model | `v5`, `model_version` `v5+14d4c965-bfcb9e40` (recipe `highrank-dlnscal`, seed 7, trained 2026-12-19, research commit `18d71e74`) |
| File | `src/dlns/winprob/v5.json`, format `dlns/winprob-frozen/1`, made by `tools/freeze_winprob.py` from the research branch's `models/v5/manifest.json` |
| Type | Logistic regression on side advantages (amber minus sapphire), tier 3 (all features), no intercept, non-negative weights, Platt scaling `sigmoid(a·z)` with `a = 1.4314`, `b = 0` |
| Training data | Weights fitted on 13,664 ranked public matches (Eternus lobbies, 2026-09-21 to 2026-11-03, deadlock-api), tuned on 2,928 later ones (to 2026-12-05); the Platt slope fitted on the 341 matches of the Night Shift training split. The Night Shift validation (105) and test (102) matches were not used for fitting; validation was used to choose the recipe and the inputs. The site also charts matches added since; most charts are still of matches the slope saw (one number, not per-match fitting) |
| Evaluation (Night Shift test, 102 matches, 817 snapshots; **exploratory**, see [below](#how-far-to-trust-the-evaluation)) | log loss 0.494 (0.439–0.556), Brier 0.164 (0.144–0.188), ECE 0.035 (0.030–0.096), AUC 0.839 (0.791–0.882); 95 % intervals, resampling whole matches |
| Evaluation (high-rank test, 2,929 matches) | log loss 0.596, AUC 0.755 |
| Credit | Match timelines and results come from deadlock-api; the Night Shift match list builds on dlns-stats |

### How far to trust the evaluation

An audit on 2026-12-21 found no match or series shared between the splits, and refitting
reproduces v5 exactly. Removing every later event from the 548 Night Shift matches archived at
the time left all inputs unchanged, under the rule that a Mid Boss claim counts 10 s after the
kill. The API gives no claim time, so the real delay is unknown. Three limits remain:

- **The test set is small.** Snapshots of one match are strongly correlated, so 817 snapshots
  say far less than 817 independent ones would. The calibration slope is about 1.0 (1.0 is
  ideal), with a 95 % interval of roughly 0.7 to 1.4: the test is consistent with good
  calibration, but cannot rule out probabilities that are moderately over- or underconfident.
- **The test results are exploratory, not a blind estimate.** No test match was used to fit,
  tune or calibrate, but the design was revised three times after test scores had been seen.
- **The ranked games are not all earlier than the test matches.** The test matches run from
  2026-09-17 to 2026-12-11. 55 of the 102 started before the ranked games used for fitting
  end, and 94 before those used for tuning end. No match is shared, so no test result was
  reused, but the fitted model has seen later game versions than many test matches were played
  on: this is not a strictly forward-in-time test. The same recipe, fitted and recalibrated only
  on games before 2026-11-05 00:00 UTC, scores log loss 0.501 (0.402–0.619) on the 43 Night
  Shift matches in series that started at or after that time. The matches behind v5's Platt
  slope are all earlier than the test matches.

### Inputs at each snapshot

Every stats sample except the last (`0 < t < duration`; the last one already shows the result).
For each side:

- souls, and souls gained in the last 180 s (rate scaled to 180 s from the previous sample);
- kills: the other side's deaths, in total and within `(t − 180, t]`;
- players alive: distinct players not inside a death's respawn window at `t`;
- structures lost: guardians, walkers and base (base guardians and shrines; patron phases are
  left out);
- Mid Boss claims, counted 10 s after the kill.

Each advantage is multiplied by three time weights (`v = min(minutes, 40) / 40`: `1 − v`, `v`,
`4v(1 − v)`), so a souls lead can count for more late in the game than early. Swapping the sides
gives exactly `1 − p`: there is no side bias. The first point is the prior, 50 % at 0:00.

A match gets no win probability (`not_recorded`) if a side does not have six players, a
snapshot is missing players, a death has no respawn time, or there is no usable snapshot. It also has none when the match has no objective rows (structure losses unknown). All
582 counted matches in the current archive have one.

### Key moments

A swing is the change in amber's chance between two consecutive points. Key moments are the
three largest swings of at least 10 percentage points, largest first; ties go to the earlier
stretch. Each lists the kills, destroyed structures and Mid Boss claims in the stretch
`(start, end]`: kills by players (not by non-hero units), and Mid Boss claims at the time they
count (kill + 10 s). It lists what happened, not what caused the swing.

**Top players** of a moment (`dlns/winprob/credit.py`) are the three players of the favoured side
with the most takedowns (kills + assists) in the stretch, ties by kills, then souls gained. A
stretch runs from one snapshot to the next, so assists and souls are exact differences between
two samples. Kills come from the death log, by the same rule as the team kills beside them; the
snapshot kill counter differs from the log by one or two in about 5 % of player stretches.
Because assists come from the counter, a player's takedowns can exceed the team's logged kills
(25 of 1,600 moments). Objective damage is not credited: the per-player counter adds up to
between 60 % and 100 % of the team's objective damage (121 % in one of 1,164 team games), so it
could name the wrong player.

**Biggest swing** is a match's largest swing, rounded to whole points. A match without a win
probability is left out of the record and counted as unrecorded, never ranked as 0.

### Comebacks and throws

A comeback and a throw are one match seen from its two sides: when the winner's chance fell to
5 %, the loser's had reached 95 %. Chances are each side's own, in whole percent, with the match
page's rounding (amber's exported 4-decimal value rounded once, sapphire `100 - amber`), over the series including the 0:00
prior, so a side's lowest chance is at most 50 and its highest at least 50
(`src/dlns/export/comebacks.py`).

- **Biggest comeback** (records): every eligible match with a win probability, ranked by the
  losing team's highest chance; the page shows the winner's lowest ("won from 5 %") and names
  the team that came back and the team that threw. One record, not two: a separate "biggest
  throw" list would rank the same matches in the same order.
- **Team pages**: a comeback is a win after the team's chance fell to 25 % or less, a throw a
  loss after it rose to 75 % or more (`COMEBACK_MAX_CHANCE`, `THROW_MIN_CHANCE`, a starting
  choice). The biggest comeback is the win with the lowest chance, the biggest throw the loss
  with the highest; ties go to the earlier match.
- The pages say "came back", "threw", "comeback" and "throw" only past those lines; other
  results get neutral words (`site/src/lib/comebacks.ts`).
- Only `eligible` games count (sides and teams known): 534 of the 582 counted matches. The
  existing **Comeback wins** objective habit is a different, soul-based measure (won after
  trailing by 10 % of combined souls).

Like the swing, these depend on the model; swapping it (below) changes them on the next export.

## Checks

- `tests/winprob/test_model.py`: a hand-computed score, side-swap symmetry, monotone in souls,
  and the loader's rejections (wrong format, negative weights, a side prior).
- `tests/build/test_winprob_parity.py`: on the fixture database, inputs equal and probabilities
  within 1e-12 of the research code's (`tests/fixtures/winprob/golden.json`).
- Checked once by hand on the 548 matches archived at the time against the research code: 0
  input mismatches, largest difference in probability 2.2e-16.

## Updating the model

The research branch keeps improving the model. To ship a new version:

1. Freeze it: `uv run python tools/freeze_winprob.py <research>/models/<name>/manifest.json src/dlns/winprob/<name>.json`
   (it refuses models that do not fit the frozen format).
2. Point `DEFAULT_MODEL` in `src/dlns/winprob/model.py` at the new file.
3. Regenerate the golden file in the research environment with `tools/winprob_golden.py`, and
   run the parity test.
4. Rebuild and export; the site fixture (`tools/make_site_fixture.py`) and the contract
   examples change with the new numbers. Update the model card above.

A new model with different inputs or a different model type (not a logistic model on these
advantages) needs code changes in `src/dlns/winprob/`, not just a new file. Keep the Night
Shift test matches out of any tuning, including tuning by looking at their charts.

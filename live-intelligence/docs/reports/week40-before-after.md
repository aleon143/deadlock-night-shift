# Week 40 work: before and after (2026-12-19)

Did the week-40 work (D34 countdown gate, D35 compact kill feed, D36 countdown death route)
improve anything, and did it break anything on the finals games? Three code states were run
end to end with the same pipeline: re-read the scans with that code (`tools.enrich
--portraits --killfeed`), run the engine, score against the API (`label_source = api`).

| State | Commit | What it has |
|---|---|---|
| S0 | `697de6d` | kill-feed witness (D33) as first committed, before any week-40 work |
| S1 | `45457a1` | + feed-reliability guard, + countdown digit gate (D34) |
| S2 | `6e7b6cb` | + compact kill-feed reader (D35), + countdown death route (D36) |

- **Games:** week 40 (`dzTBAt8Ec7c`, matches 85214988, 85225088 and 85234319) and the four
  finals games (112691800, 112714806, 109111762, 109130915).
- **Model:** v5 in every state.
- **Pairing:** deaths are paired one-to-one with API deaths of the same side within 4 s
  (`scripts/kills_one_to_one.py`).
- **Win probability:** `eval.model_on_video` compares the model fed video values against the
  model fed API values at the API snapshots.
- **Fitting:** week 40 was used to fit D34, D35 and D36, so its numbers are not a clean
  test; the finals numbers are a regression check, not an accuracy claim.

## Deaths and kill counts

| | S0 | S1 | S2 |
|---|---|---|---|
| Week 40: deaths one-to-one (of 172) | 0 | 151 | **167** |
| Week 40: extra counted deaths | 0 | 19 | **1** |
| Week 40: missed deaths | 172 | 21 | **5** |
| Week 40: net kill-count error (both sides) | 172 | 20 | **4** |
| Finals: deaths one-to-one (of 219) | 218 | 218 | 218 |
| Finals: extra / missed / net error | 0 / 1 / 1 | 0 / 1 / 1 | 0 / 1 / 1 |

Per week-40 match, S1 → S2:

| Match | One-to-one | Net error |
|---|---|---|
| 85214988 | 47/54 → 54/54 | 7 → 0 |
| 85225088 | 53/60 → 57/60 | 9 → 2 |
| 85234319 | 51/58 → 56/58 | 4 → 2 |

What each state got wrong on week 40:
- **S0:** counted nothing. The full-panel feed reader read 1 kill line in three games, and
  D33 held every death for a witness that never came.
- **S1:** the guard fell back to portraits alone. The extras were mostly revives and
  late-game portrait noise.
- **S2:**
  - The compact reader confirms kills (kill lines precision 1.00, recall 0.98 in each game).
  - A countdown ticking with the clock catches the dead portraits the classifier was unsure
    of, which were 10 of S1's misses.

The finals are identical in all three states.

## Readers on week 40

| | Before | After |
|---|---|---|
| Kill-feed kill lines found | 1 in three games | precision 1.00, recall 0.98 per game (D35) |
| Respawn countdown read on dead portraits | none (old digit gate) | 0.768 (1,439 / 1,874) and 0.775 (1,483 / 1,913); finals 0.966 (6,055 / 6,269) |
| Revives found (engine) | 0 | 10 |

Countdown coverage is `label_source = api`: dead portraits are the HUD slots whose player
the API has dead with more than 1 s left at the frame's game clock
(`tools.eval_portraits`, respawn block). 85225088 is left out: its HUD slots could not be
mapped to players. An earlier draft gave 0.81 and 0.994 over portraits the classifier
called dead (a weak label); those figures are withdrawn (Codex week-40 r1 #7).

## Win probability (model v5, video against API inputs)

Median / largest absolute difference in p(amber) at the API snapshots:

| Match | Tier on video | S0 | S1 | S2 |
|---|---|---|---|---|
| 85214988 | 2 | 0.028 / 0.084 | 0.028 / 0.085 | **0.020 / 0.083** |
| 85225088 | 1 | 0.009 / 0.056 | 0.009 / 0.056 | 0.009 / 0.056 |
| 85234319 | 1 | 0.024 / 0.125 | 0.024 / 0.125 | 0.024 / 0.125 |
| Finals (4 games) | 1–2 | 0.005–0.023 / ≤ 0.073 | same | same |

**The kill-count gain barely reaches the win probability on these games:**
- **Two of the three week-40 matches never use kills.** The broadcast picks them up at 1:13
  and 0:41 of game time, so the engine cannot rule out an unseen early death. It marks their
  kill counts incomplete and the model runs at tier 1 (souls and clock) all game. That is
  the designed behaviour. In fact the first API deaths came at 5:02 and 3:16, so nothing was
  missed, but the video alone cannot show that.
- **Where kills are used (85214988), the change is small:**
  - The median difference drops from 2.8 to 2.0 points; the largest is unchanged at about
    8 points.
  - Even S0, which fed the model 0 kills for both sides all game, was only 2.8 points off
    at the median.
  - Once souls are known, v5 moves little with the kill count.
- **Eight or nine snapshots per match measure agreement, not accuracy.** On 85214988 alone
  (8 snapshots) log loss is 0.474 with API inputs and 0.470 / 0.469 / 0.463 with video
  inputs in S0 / S1 / S2. Pooled over the three matches (26 snapshots) it is 0.418 with API
  inputs and 0.429 / 0.429 / 0.427 with video inputs: the direction flips, and either way
  the sample is too small to read anything into.

## Verdict

- **Computer vision:** a clear improvement on week 40. Net kill-count error is 20 → 4
  against the guard-only state, and 172 → 4 against the state before the week-40 work. The
  finals games did not get worse on any measure.
- **Win probability:** no measurable improvement on these three games. Two never use the
  kill count, and the third moved by under a point at the median.
- **Where the gain would show:** in games joined from the start, and in the overlay's kill
  and revive display, which shows the counts directly.
- **Caveat:** all three week-40 fixes were fitted on week 40. A broadcast used for none of
  them is needed for a clean estimate.

Reproduce: for each state, extract that commit's `src/`, run `tools.enrich --portraits
--killfeed` on copies of the scans, then `scripts/kills_one_to_one.py` and
`eval.model_on_video --model models/v5`. Set `DLNS_ARCHIVE_DIR` when running outside the
worktree.

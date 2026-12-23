# Alive accuracy: how well the engine counts living players, and what errors cost (2026-12-20)

Question: model v5 weights the alive difference more heavily as the game goes on (per player,
tier 3, at an even game: about 0 points at 0 min, 4.5 at 20 min, 9 at 40 min). This is how it
picks up late team wipes. The engine reads the alive count from the HUD portraits (the
dead/alive classifier and the respawn countdown, `Engine._alive`). The kill sensitivity report
left the alive count unchanged. This report measures how accurate the engine's alive count is
against the API, and how far its errors move the probability of model v5
(`v5+14d4c965-bfcb9e40`, no pre-game context).

Truth is `label_source = api`: alive counts come from the match payload's `death_details`.
Engine values are read from video by replaying the saved scans. DLNS match data originates
from the dlns-stats community project.

Reproduce: `uv run python scripts/alive_accuracy.py` (seed 7, about 10 s, deterministic). The
output is `data/eval/alive_accuracy.json` (not in Git).

**Revised 2026-12-21 (Codex late r1 #8).** The first version also scored the seconds after
the match's recorded end (`duration_s`), where the HUD still shows a clock but the API has
no alive count: its respawn arithmetic ran on past the end. Those seconds (72 game seconds,
144 side-seconds) are now left out of every comparison and counted apart. All numbers below
are from the revised script on the current branch (rerun after the Codex late r1 and r2
fixes: identical); the earlier figures are in
the Git history of this file. Every status-badge miss counted earlier fell in those seconds
(see the badge section). A second revision (Codex late r2 #6) keeps the ±1 s tolerance and the
fight windows before the end too; on the ten games and week 55 this changed no number (it
mattered only for a death within a second of the end, tested on a synthetic match).

## What was measured

- **Games.** The ten scanned games: the Shift #58 EU and #59 NA finals (`qp0mpcj7qYs`
  109130915 and 109111762, `kSoLtekXbKk` 112691800, `kSoLtekXbKk_g2` 112714806), week 40
  (`dzTBAt8Ec7c` 85214988, 85225088, 85234319) and week 52 (`N1SiFHm7XiA` 100502891,
  100512229, 100521177).
- **Engine value.** Each scan is replayed (`cv_eval.run_engine`). Only in-game ticks of the
  match count, with a clock and usable features, before the API's end (`duration_s`);
  replays, pauses, unclocked ticks and seconds after the end are left out. When the clock
  repeats a second, the last tick wins (391 repeated seconds across the ten games, the same
  rule as `eval.model_on_video`). The value is the tick feature
  `{side}_alive`, or None when the engine reports it unknown.
- **API value at any second t.** 6 minus the distinct players of the side inside a death
  interval `[death, death + death_duration)`. This is the formula `ml.features.state_at` uses at
  the snapshots.
- **Scale.** 17,918 game seconds, or 35,836 side-seconds (72 seconds after the API's end
  left out).

## Result 1: per-second accuracy

| Broadcast | Side-seconds | Unknown | Exact | Within ±1 | Matches API 0–3 s earlier |
|---|---|---|---|---|---|
| Finals (4 games) | 12,774 | 0.19 % | 94.3 % | 99.70 % | 99.4 % |
| Week 40 (3 games) | 11,918 | 0.26 % | 93.6 % | 99.56 % | 98.6 % |
| Week 52 (3 games) | 11,144 | 0.05 % | 91.7 % | 99.57 % | 97.9 % |
| **All** | **35,836** | **0.17 %** | **93.3 %** | **99.61 %** | **98.7 %** |

The share columns are taken over side-seconds with a known engine value. Per game, the exact
share ranges from 91.4 % (100502891) to 95.3 % (112691800), and the unknown share is at most
0.5 %.

Distribution of the error (engine minus API) over the 35,775 known side-seconds:

| −3 or less | −2 | −1 | 0 | +1 | +2 | +3 or more |
|---|---|---|---|---|---|---|
| 0 | 37 | 1,188 | 33,359 | 1,090 | 76 | 25 |

By game phase, the exact share is 95.2 % at 0–10 min, 92.3 % at 10–20, 92.7 % at 20–30 and
92.0 % from 30 min on. The share within ±1 falls from 99.96 % to 98.1 %.

**Most errors are reading lag.** In 98.7 % of known side-seconds the engine's value equals
the API's value from 0 to 3 s earlier. The engine confirms a portrait change over several
frames, so the count drops a little after the death and rises a little after the respawn.

### Lag around deaths and respawns

Each API alive change is paired with the nearest engine change of the same sign on the same
side, within −10 to +20 s. API changes the engine could not watch are left out of the pairing
(5 drops or rises over all games).

| | API events paired | API unpaired | Engine unpaired | Lag median | 10th–90th percentile | Within 2 s | Within 5 s |
|---|---|---|---|---|---|---|---|
| Drop (death) | 537 | 12 | 63 | +2 s | +1 to +3.4 s | 77 % | 98 % |
| Rise (respawn) | 490 | 16 | 71 | +3 s | +2 to +3 s | 49 % | 97 % |

By broadcast, the median drop lag is +1 s in the finals and +2 s in weeks 40 and 52. The
90th percentile is +2, +3 and +4 s. An "engine unpaired" event is a change with no API change
nearby, which is a short false dip or rise. There are 63 such drops and 71 such rises.

### Multi-death fights and team wipes

A fight is a chain of deaths on one side, each within 15 s of the previous one, with at least 3
deaths inside some 15 s window. Each fight is scored from its first death to 5 s after its
last.

- 42 fights (23 in the finals, 11 in week 40, 8 in week 52), covering 970 seconds. The engine
  value was known on 966 of them.
- Exact share inside fights: 68.0 % (finals 71.8 %, week 40 70.3 %, week 52 55.2 %). This is
  well below the 93 % overall, because a fight packs several 1 to 3 s lags into a few seconds.
- **Depth of the fight** (lowest alive count reached): the engine got it exactly in 34 of 42
  fights. In 4 it went one lower than the API (one extra player read dead), in 3 one higher,
  and in 1 two higher (109111762, see below).
- **Team wipes** (the API count reaches 0): 3 of them, in 85214988, 85225088 and 100521177. The
  engine reached 0 in two, 2 and 3 s after the API. The third is the last fight of 100521177:
  the API reaches 0 at 2279 s, 4 s before the match's recorded end (2283 s), and up to then
  the engine showed 1 alive (it reached 0 only after the end, which is no longer scored).
- Lag until the engine first shows the fight's lowest count: median 1 s, 90th percentile 3 s.
  In 4 of the 42 fights it never showed it before the API's end.

### Larger errors

There are 60 runs of 2 or more players off (short gaps joined), covering 138 side-seconds,
or 0.4 % of side-seconds. In 35 of them the engine shows too many players alive. Most last 1
to 5 s. Three runs last 10 s or more, all after 20 minutes:

- **109111762 (finals), sapphire, 29:06 to 29:17, 11 s, up to +5** (the match ends at
  29:18 by the API; the run went on 8 s past it on the HUD and is no longer scored there). During a late fight the
  engine read 5 to 6 alive while the API had 1 to 3. It missed the depth of that fight (3
  instead of 1).
- **85234319 (week 40), sapphire, 32:21 to 32:43, 23 s, up to +4**, and **85225088 (week 40),
  sapphire, 32:43 to 32:57, 14 s, up to +4.** The engine read players alive 8 to 23 s before
  the API's respawn time, with respawn timers of about 72 s, and several portraits flipped
  together. The cause is not established: it could be a portrait misread, or the API's
  `death_duration_s` not matching the actual respawn. The API is the truth here by contract.

### The three late runs, checked by eye (added 2026-12-20)

**Most of the error is in the API truth, not the engine.** When a side loses its titan, the
broadcast cuts the respawn countdowns of all its dead players in the same second. The API's
`death_duration_s` keeps the timer as it was at death, so its respawn times are late.

- In all three runs the dead side (sapphire) had just lost its titan: 109111762 at 1735 s,
  85225088 at 1950 s, 85234319 at 1929 s (objective 9 in the payload).
- On the 109111762 strip, the countdowns of the three dead sapphire players read 26, 27 and
  20 at video 2749 and 9, 9 and 9 at video 2750. The two week-40 games show the same cut
  (1950 to 1952 s, 1928 to 1930 s). At video 9057 (85234319) all six sapphire portraits are
  alive while the API still has four dead.
- On-screen respawn against API respawn over 525 paired deaths (scratch script, not kept):
  the median gap is 0 s. Fourteen deaths have the API respawn 9 to 20 s after the screen.
  All 14 died after 26 min, with timers of 59 to 73 s, and in all 14 the player's side lost its
  titan while they were dead.

**A badge over dead portraits, after the match's end.** Two sapphire deaths (API 1742 and
1746 s) are covered by a yellow status badge drawn across their portraits (video 2762 to
2774; the countdowns 62, 59, 56 and 54 show through it). The classifier and the countdown
reader lose them, so the engine shows 2 too many from 1761 s. That is after the match's
recorded end (1758 s), where the API has no alive count, so it is not an error against the
API; the first version of this report counted it as one (Codex late r1 #8).

**Corrected truth.** The script now also scores with the API truth left out for a side, from
its titan's fall until the last API respawn of the players dead at that moment
(`titan_uncertain`, `engine_vs_api_titan_cut` in the output). This removes 304 of 35,836
side-seconds:

| | Exact | Within ±1 | Runs of 2+ off | Their side-seconds | Longest |
|---|---|---|---|---|---|
| API truth as is | 93.3 % | 99.6 % | 60 | 138 | 23 s |
| Titan-cut window left out | 93.7 % | 99.8 % | 50 | 74 | 4 s |

The 4 s run left is the last wipe of 100521177 (sapphire, 2278 to 2281 s, 2 too many; see
the team wipes above), not a badge.

The model's training features take alive counts from the same `death_details`, so they
carry the same late bias: a side that just lost its titan counts players dead up to 20 s
longer than on screen. This touches only the seconds after a titan falls, which is late in
the game and usually decided by then. It is logged as a follow-up, not fixed.

### Alive known while kills are unknown

In 5,426 of the 17,918 game seconds (30 %), the engine reports alive counts while it marks
kills incomplete. Almost all of them fall in three games: 112714806 (1,482 s), 85225088
(1,950 s) and 85234319 (1,992 s). Week 52 has 2 such seconds. In those games the model falls
back to tier 1, which has no kill input (see the kill sensitivity report), so it does not use
the alive count at all.

## Result 2: what the errors cost

Absolute change in p(amber), in probability units (0.01 = 1 point), shown as median / 90th
percentile / max.

### The engine's own alive values, all else from the API

**At API snapshots.** This is the frame rule of `eval.model_on_video`: the engine frame sits 0
to 2 s before the snapshot. 78 snapshots had an engine alive count, and none lacked one. The
per-side error was 0 on 145 of 156 sides, −1 on 5 and +1 on 6. 11 snapshots had any error.

| | All 78 snapshots | The 11 with an alive error |
|---|---|---|
| Tier 2 | 0.000 / 0.008 / 0.024 | 0.010 / 0.023 / 0.024 |
| Tier 3 | 0.000 / 0.012 / 0.033 | 0.013 / 0.032 / 0.033 |

**At every second.** Snapshots are 180 s apart and seldom fall inside a fight. So each clocked
second with a known engine count gets the features of the last API snapshot at or before it.
The clock, kills, 180 s kills and alive counts are recomputed from `death_details` at that
second; souls stay at the snapshot's values. Each second is run once with the API's alive
counts and once with the engine's. This covers 16,492 seconds; seconds before a game's first
snapshot and after its end are not included.

| Tier 3 | Seconds | Median / p90 / max | Share > 0.05 |
|---|---|---|---|
| All | 16,492 | 0.000 / 0.012 / 0.110 | 0.70 % |
| Seconds with any alive error | 2,300 | 0.019 / 0.039 / 0.110 | |
| Inside fights | 966 | 0.000 / 0.026 / 0.093 | 2.5 % |
| 0–10 min | 4,042 | 0.000 / 0.010 / 0.040 | 0 % |
| 10–20 min | 5,671 | 0.000 / 0.022 / 0.078 | 0.42 % |
| 20–30 min | 5,420 | 0.000 / 0.008 / 0.110 | 1.29 % |
| 30 min and later | 1,359 | 0.000 / 0.003 / 0.093 | 1.62 % |
| Finals | 5,827 | 0.000 / 0.001 / 0.061 | |
| Week 40 | 5,545 | 0.000 / 0.011 / 0.093 | |
| Week 52 | 5,120 | 0.000 / 0.020 / 0.110 | |

Tier 3: 6.6 % of seconds move more than 0.02, 0.70 % more than 0.05 and 0.04 % more than 0.10.
Tier 2 moves less: 0.000 / 0.009 / 0.118, with 0.26 % of seconds over 0.05.

### Simulated: one side's alive count off by k

Every API snapshot of the DLNS dataset (`dlns_f3`, all splits) is used: 4,262 snapshots of 548
matches. One side's count is raised or lowered by k, clamped to 0..6, and the four directions
are pooled. Only cases where the clamp leaves a real change count: 10,818 per k, because most
sides are at 6 and cannot go higher.

| Tier 3, k | All | 0–10 min | 10–20 min | 20–30 min | 30 min and later |
|---|---|---|---|---|---|
| 1 | 0.014 / 0.039 / 0.089 | 0.012 / 0.019 / 0.020 | 0.022 / 0.032 / 0.034 | 0.021 / 0.045 / 0.056 | 0.013 / 0.064 / 0.089 |
| 2 | 0.027 / 0.070 / 0.177 | 0.021 / 0.038 / 0.040 | 0.039 / 0.063 / 0.067 | 0.035 / 0.088 / 0.111 | 0.023 / 0.125 / 0.177 |
| 3 | 0.038 / 0.100 / 0.262 | 0.031 / 0.056 / 0.060 | 0.057 / 0.093 / 0.100 | 0.044 / 0.131 / 0.166 | 0.031 / 0.180 / 0.262 |

Tier 2 moves about 70 % as much: k = 1 gives 0.011 / 0.028 / 0.062, k = 2 gives
0.019 / 0.051 / 0.125, and k = 3 gives 0.028 / 0.072 / 0.186. The tail grows with game time.
The median does not rise after 30 min, because many late snapshots are already near 0 or 1,
where the probability cannot move much.

**A missed fight.** This case takes a side with 2 or fewer alive and reads it as 6 alive: 153
cases, none before 10 min. Tier 3 gives 0.025 / 0.189 / 0.436 overall: 0.029 / 0.152 / 0.219
at 20–30 min and 0.025 / 0.240 / 0.436 from 30 min on. This is what a reader that missed late
wipes would cost.

### Outcome metrics (DLNS test split, 817 snapshots, 102 matches)

Each side and snapshot gets an alive error drawn from the engine's measured per-second error
distribution above. Log loss and Brier are compared with API alive using a paired match-level
bootstrap (1,000 resamples, 95 % interval).

| Perturbation | Tier 3 Δ log loss [95 % interval] | Tier 3 Δ Brier |
|---|---|---|
| Engine-like error draw | −0.0002 [−0.0016, +0.0011] | −0.0002 |
| Each side ±1 at random | +0.0017 [−0.0028, +0.0063] | +0.0006 |

Tier 2: −0.0001 [−0.0011, +0.0008] and +0.0016 [−0.0016, +0.0049]. Both intervals include 0.
The draw is independent per snapshot. Real errors cluster just after deaths and respawns,
so the per-second measurement above is the better guide.

## Limits

- **Ten games, three broadcasts.** The portrait classifier was trained on 112691800, and week
  52 was tuned during the r1–r4 fixes, so only part of this is held out. Week 52 has the lowest
  exact share (91.7 %) and the most false short changes.
- **The API is the truth, by contract, with one known fault.** After a titan falls, the API's
  respawn times are up to 20 s late (see the by-eye check above). The headline numbers use
  the API as it is; the titan-cut table shows the effect of leaving those seconds out.
- **Per-second cost is partly synthetic.** Souls stay at the last snapshot's value for up to
  180 s. Only alive differs between the two runs, so the result is the probability change
  from the alive error at a realistic, slightly stale state, not a full replay.
- **Identity-free.** Events are paired by count and side, not by player, so a wrong player
  read dead while another is missed shows up as an exact count.
- **Concurrent edits.** Another agent added opt-in Mid Boss features to `src/dlns_live/ml`
  during this run. They are not used by v5, and its predictions do not depend on them. The
  engine replay ran on the working tree, so a later engine may give different counts.
- **Fitted measurements.** The results are for model v5 on DLNS snapshots, not for other models
  or leagues.

## Conclusion

Exact per-second agreement is not reached (93.3 %), and the numbers show it is not needed.
Almost every error is one player off for the 1 to 3 s it takes the engine to confirm a death
or a respawn (99.6 % within ±1; 98.7 % equal to the API 0 to 3 s earlier). Swapping the
engine's alive count into otherwise-API features moves tier 3 by more than 5 points in 0.7 %
of seconds (2.5 % inside fights), and by at most 11 points. On the test split, the
engine-like error has no measurable effect on log loss. The reader saw 2 of the 3 team wipes
reach 0, 2 and 3 s late (the third fell 4 s before the match ended and the engine still showed
1 alive by then), and got the depth of 34 of 42 multi-death fights exactly.

The risk is sustained gross errors late in the game, not lag. By simulation, a count off by 2
after 30 min moves tier 3 by 12.5 points at the 90th percentile, and a missed late fight by 24
points (max 44). The three runs of 14 to 23 s with 4 or 5 players off, all after 20 minutes,
looked like that kind, but by eye they are mostly API respawn times that ignore the titan
cut. With those seconds left out, the longest run of 2 or more off is 4 s (the last wipe of
100521177). The status badge hiding dead portraits, first counted as the one real late error,
shows its effect only after the match's recorded end (badge section).

A target supported by these numbers: **within ±1 on at least 99 % of seconds (now 99.6 %),
deaths and respawns shown within 5 s (now 98 % and 97 %), and no error of 2 or more lasting
over 5 s after 20 minutes (3 runs against the API as is; none with the titan-cut window left
out).** The first two are met. The third is met once the API's titan fault is allowed for.

## The status badge over portraits (added 2026-12-20, revised 2026-12-21)

`scripts/badge_misses.py` finds the badge in every in-game second of the ten games: a portrait
whose box is at least 8 % badge yellow (badged portraits measure 15 to 16 %, clean ones 0 %).
A second counts as a **badge miss** when the engine shows more players alive than the API did
at any time in the last 3 s, the second is outside the titan-loss window, and a badged
portrait of that side is read alive. The comparison is by count, not by player.

**Revision (Codex late r1 #8).** The first count compared the engine with API alive counts
past the match's recorded end (`duration_s`), where the API has none. All 20 side-seconds
of badge misses were there. The script now scores only seconds before the end and
describes the seconds after it from the HUD alone (`after_api_end`, label_source `weak`:
no truth, only what the pipeline itself read). Engine: the current branch; "before D43" is
the same engine with the badge hold switched off.

**Within the API timeline** (ten games):

| | Before D43 | After D43 |
|---|---|---|
| Side-seconds checked | 35,684 | 35,684 |
| Side-seconds with a badge on a portrait | 45 | 45 |
| Badged portrait-seconds read alive / dead | 61 / 4 | 55 / 10 |
| Over-count side-seconds (beyond 3 s lag, outside titan window) | 185 | 185 |
| **Badge misses** | **0** | **0** |

Most badged seconds here are over living players (49 portrait-seconds in 109111762).

**After the API's end** (label_source weak, 144 side-seconds; the broadcast shows the clock
for up to 10 s more). These are descriptive counts of badged portraits the engine read alive,
not errors: nothing here says whether the badged player was dead.

| | Before D43 | After D43 |
|---|---|---|
| Badged portrait-seconds read alive / dead | 56 / 41 | 25 / 72 |
| Side-seconds with a badged portrait read alive | 37 | 16 |

The five runs found first fall after the end. Each was checked by eye at the frame below,
and there the badged portraits named were dead (their countdown shows through):

| Game | API end | Game time of the run | Video |
|---|---|---|---|
| 109111762 | 1758 s | 1762-1765 s | 2776 |
| 112714806 | 1703 s | 1709-1712 s | 5470 |
| 85214988 | 2046 s | 2048-2053 s | 2988 |
| 85225088 | 2181 s | 2184-2187 s | 6307 |
| 85234319 | 2109 s | 2115-2116 s | 9226 |

So against the API the badge cost nothing measurable, and D43 gains nothing measurable
there. After the end, the side-seconds with a badged portrait read alive drop from 37 to 16.
That is a count, not a measured error: the 37 are not all dead players. Codex (late r2 #7)
found badged portraits that are visibly alive among the remaining 16 (109130915, game
1688-1693 s, video 5981: two badged sapphire portraits alive, six of the 16 side-seconds)
and in the counted seconds of 85214988 (video 2991: two badged amber portraits alive). No
by-eye check of all 37 was made, so how many of the 21 removed side-seconds were real
errors is not known. Week 55 (unseen): 5 badged portrait-seconds before the end and 10
after, all read dead; no misses.

### Fix (D43)

In every run the engine had read the badged portrait dead, then lost it when the classifier's
reading under the bar dropped (in 109111762 the dead probability swings 0.1 to 0.8 under the
badge and the countdown is unread). The portrait reader now flags the badge
(`PortraitState.badge`), and the engine keeps a portrait it holds dead from turning alive
while the badge covers it: for at most `BADGE_HOLD_MAX_S` = 30 s, and not past the end of a
countdown in evidence. A badged portrait can still turn dead. The saved scans got the flag
with `tools.enrich --badges-only`, which leaves every other reading as it was.

| Ten games, before the API's end | Before | After |
|---|---|---|
| Badge misses (side-seconds) | 0 | 0 |
| Over-count side-seconds (beyond lag, outside titan window) | 185 | 185 |
| Exact, API as is | 93.25 % | 93.25 % |
| Exact / within ±1, titan window left out | 93.68 % / 99.79 % | 93.68 % / 99.79 % |
| Runs of 2+ off, titan window left out (runs / side-seconds) | 50 / 74 | 50 / 74 |
| Engine one too low (side-seconds) | 1,188 | 1,188 |
| Engine three or more too high (side-seconds) | 26 | 25 |
| Kills one-to-one: finals / week 40 / week 52 | 218/219, 169/172, 175/178 | unchanged |

The first version of this table (20 -> 0 misses, 211 -> 191 over-count seconds) counted
seconds after the API's end. The rule was found on these ten games, so nothing here is held
out.

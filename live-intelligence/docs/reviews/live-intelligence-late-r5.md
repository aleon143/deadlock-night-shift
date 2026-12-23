# Late decisions (D40d-D45) — Round 5 review

**Branch** `research/live-intelligence`  
**Fix reviewed** `ea7693e..4195725`  
**Broader review** `47eba21..4195725`

All paths are relative to `live-intelligence/`. No files were modified.

## Round-4 verdict

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P2 | **Resolved** for the original reproduction | Reran the 320-observation failed-commit scenario against both revisions through production `process_frame()`, with synthetic HUD readings and SQLite's authorizer rejecting the first `COMMIT`. The restored snapshot now reaches the bus. Further failure cases are documented below. |

| State after failure | `ea7693e` | `4195725` |
|---|---:|---:|
| Finished marker | True | True |
| Stored observations | 320 | 320 |
| Stored deaths | 1 | 1 |
| Pipeline phase | finished | finished |
| Pipeline sapphire kills | 1 | 1 |
| Bus phase | in_game | finished |
| Bus health | live | idle |
| Bus sapphire kills | 0 | 1 |

I also made the initial publication raise `ValueError` and the recovery publication raise `RuntimeError`. The original `ValueError` survived, as intended by `quiet=True`.

## New findings

### 1. P1 — Confirming a provisional match ID double-counts destroyed structures

`src/dlns_live/engine/structures.py:82–85,98–115`  
`src/dlns_live/engine/engine.py:495–500`

The engine attaches a confirmed ID to the existing match and changes its key. `StructureFeed` interprets that key change as a new match, discarding the tracker's knowledge of previously counted losses. The existing `MatchState.structures_lost` survives. The new tracker subsequently adds the same structures again as losses before joining.

**Failing scenario — real broadcast**

Replay the saved `dzTBAt8Ec7c` observations and minimap crops starting at video second 2281, with the default replay registry and `StructureTracker(fps=1)`. Match 85214988 receives its confirmed ID at video second 2320. At video second 2688, game second 1748, structure state becomes available.

| Loss count | API | Tracker | Published state and features |
|---|---:|---:|---:|
| Amber guardians | 3 | 3 | 3 |
| Amber walkers | 1 | 1 | **2** |
| Sapphire guardians | 3 | 3 | 3 |
| Sapphire walkers | 3 | 3 | **4** |

The map has only three walkers per side. Preserving the tracker across the provisional-key rename produced the correct counts on the same frames.

A synthetic full-coverage replay also confirmed that this reaches tier 3. Delaying identity confirmation changed one guardian loss into two and moved v5's amber probability from `0.27543` to `0.27282`.

**Smallest fix:** Reset the feed when the match object changes. Preserve the tracker, late-loss set and mismatch state when the same match acquires its permanent key. Add a late-identification regression covering both previously observed destructions and losses before joining.

### 2. P1 — A confirmed result can resume live play and acquire additional kills

`src/dlns_live/engine/engine.py:930–934,1235–1243,1296–1299,1397–1399`

An accepted scoreboard sets the winner and final clock, but the engine continues accepting HUD readings for that match. The new `after_result` check only rejects deaths dated beyond the final clock. A returning HUD showing the final second or an earlier second can therefore produce additional confirmed kills after the result.

**Failing scenario — synthetic, production pipeline**

1. Run `game(1000, 1779, 20)` at 1 fps.
2. Supply three non-game frames at video seconds 1020–1022. The production scoreboard schedule reads two agreeing amber results at game second 1800.
3. Return to the same match's HUD at game seconds 1799 and 1800, with left slot 2 dead on both frames.
4. Run with v5 and a real `StateBus`.

I reproduced the following state.

| Evidence | Observed |
|---|---|
| Confirmed `match_end.engine_kills.sapphire` | 0 |
| Subsequent death | Confirmed at 1799 |
| Death `after_result` | False |
| Published sapphire kills | **1** |
| Published phase and health | **in_game / live** |
| Winner | Amber |
| Published amber probability | **0.1572** |

A separate run with both returning frames at 1800 retained the contradictory kill total through `finish()`.

**Smallest fix:** Once a result is accepted, reject subsequent gameplay updates for that match while continuing identity detection for the next game. Preserve the existing behaviour for voided results. Test returning HUD frames at, before and after the final clock.

### 3. P2 — A rolled-back continuation still contaminates probability history

`src/dlns_live/pipeline.py:218–221,298–300,481–487,498–505`  
`src/dlns_live/serve/bus.py:195–200,203–224`

D45d repairs the latest snapshot. The initial publication has already appended its probability to the bus history and offered the live frame to subscribers. Republishing a finished snapshot cannot undo that history change.

**Failing scenario**

Repeat round-4 finding 1 with `models/v5` enabled and the additional frame advancing the game clock to 320. Start with a bus containing the finished snapshot and an empty history.

After SQLite rejects the first commit:

- SQLite contains 320 observations and one settled death.
- `bus.latest()` correctly reports `finished`, `idle` and one sapphire kill.
- **`bus.history()` contains `[(320.0, 0.2733)]`.**
- A subscribed consumer receives the rejected live snapshot followed by the restored snapshot.

That probability remains available through `/history`. With 319 stored observations, I also reproduced the rejected frame replacing `debug_frame()` because the continuation crossed the annotation interval.

**Smallest fix:** Stage the first continuation snapshot and debug image until its transaction succeeds. Validate the snapshot before committing and publish it only after successful persistence. Add a regression with v5 asserting that a rejected commit leaves history and debug output unchanged.

### 4. P2 — A second commit failure prevents recovery publication altogether

`src/dlns_live/pipeline.py:166–167,179–187,498–505`

`_restore_finished()` calls `resume()` before publishing. That rebuild performs another database commit. If the underlying write failure persists through that commit, execution never reaches the new publication block. `quiet=True` covers publication exceptions only.

**Failing scenario**

Use the original round-4 production reproduction, changing the SQLite authorizer to reject the first **two** `COMMIT` operations and permit subsequent ones.

| State after exception | `4195725` |
|---|---:|
| Finished marker | True |
| Stored observations | 320 |
| Stored deaths | 1 |
| Pipeline phase | finished |
| Pipeline sapphire kills | 1 |
| Bus phase | **in_game** |
| Bus health | **live** |
| Bus sapphire kills | **0** |

The subscriber received only the rolled-back frame. Rejecting every commit reproduces the same stale publication and also leaves the connection in a transaction.

This is a remaining limitation of the recovery design. The new `quiet` handling did not independently introduce it.

**Smallest fix:** Make recovery publication independent of a successful second write transaction, or prevent provisional publication as in finding 3. Ensure a failed recovery commit is rolled back and cannot mask the original failure. Add a repeated-commit-failure regression.

### 5. P2 — An already-decided revive survives beyond the accepted final clock

`src/dlns_live/engine/engine.py:1633–1649,1690–1715`

`_uncount_after()` considers only counted kills. An already-emitted Rejuvenator revive is a death event with `counted_as_kill=False`, so it never receives `after_result=True`. The published-event filter consequently retains it.

**Failing scenario**

```python
stream = revive_stream([(2, 300)], n=302)
for o in stream:
    o.killfeed = None

engine, ticks = run([
    *stream,
    postgame(1302, 299),
    postgame(1303, 299),
])
```

Both the result tick and `finish_tick()` publish an amber revive at **300** despite the accepted final clock of **299**. Its stored evidence says `after_result=False`.

With feed watching enabled, the same pending revive is settled later, receives `after_result=True` and disappears correctly. I also reproduced the incorrect publication with feed watching enabled by allowing the revive to settle before the scoreboard.

**Smallest fix:** Reconcile all non-voided death events beyond the accepted final clock. Decrement totals only for previously counted kills. Mark excluded revives as `after_result` and persist their amended evidence too.

### 6. P2 — A backward clock step exposes future structure losses to tier 3

`src/dlns_live/engine/engine.py:1164–1178,1604–1610,1656–1666,1684–1686`

The late fixes filter future kills and recent events against the current clock. Structure features and published structure counts still use the unconditional cumulative totals. A destruction can therefore affect a prediction at a game time before its confirmation.

**Failing scenario — synthetic**

Use a fully covered 1 fps game starting at clock zero. Provide all structure keys as standing, except `amber:guardian:left`, which becomes absent from second 191. Supply clock readings `199, 200, 199, 200` across the confirmation boundary.

| Tick | Amber guardians lost | Objective in recent events | v5 tier-3 p(amber) |
|---|---:|---|---:|
| Original 199 | 0 | No | 0.28954 |
| 200, destruction confirmed | 1 | No | 0.28712 |
| Corrected 199 | **1** | No | **0.28737** |

The objective event is dated 200. At the corrected 199 tick, the published event filter excludes it but both the feature and the displayed loss count retain it. This violates the as-of-time requirement in `docs/contracts.md` §2.

**Smallest fix:** Calculate structure totals for the tick's clock, excluding confirmed destruction events dated later than the tick while preserving separately established late-join losses. Share that calculation between state and features.

## Numerical and provenance verification

The regenerated perturbation, mixed-age, two-sided, souls-context and outcome sections matched `data/eval/r11/kill_sensitivity.json` exactly. The regenerated per-second kill section matched the `r10` artifact exactly.

| Measurement | Reproduced |
|---|---:|
| Model | `v5+14d4c965-bfcb9e40` |
| DLNS dataset | 4,262 snapshots / 548 matches |
| Tier-3 eligible replay seconds | 11,116 |
| Tier-3 kill sensitivity p90 / maximum | 0.0025 / 0.0266 |
| Worst second, 100521177 at 977 | 0.48691 → 0.46027 |
| Finals kills matched | 218/219 |
| Week 40 kills matched | 169/172 |
| Week 52 kills matched | 175/178 |
| Week 55 kills matched | 47/51 |
| Ten-game exact alive | 33,359/35,775 |
| Titan-cut exact / within one | 93.68% / 99.79% |
| Fight depth exact | 34/42 |
| Week 55 fight depth exact | 3/3 |
| Souls gain coverage | 156/156 |
| Early souls difference median error | 148 |
| Late souls gain difference median error | 319.8 |

I found no new API outcome or per-match API state entering live feature computation. The postgame badge observations are correctly distinguished as `weak` from API comparisons. The structure defects above concern live state attribution and timing.

## Tests

The requested offline `uv run pytest -q tests -p no:cacheprovider` failed to acquire the uv cache lock under the read-only sandbox. I used the existing virtual environment with bytecode generation and pytest file capture disabled.

- **Focused regression suite:** 137 passed, 7 filesystem-dependent cases deselected.
- **Full offline suite:** 762 passed, 31 failed, 125 errors under sandbox restrictions.

A clean unrestricted full-suite result remains unverified.

**Verdict: do not sign off**
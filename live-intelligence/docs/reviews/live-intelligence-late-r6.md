# Late decisions (D40d-D45) — Round 6 review

**Range reviewed** `4195725..4add55f` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory.

The six original reproductions now pass their principal assertions. Additional cases exposed two P1 and five P2 findings. No files were modified.

## Round-5 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | **Resolved** | Replayed `dzTBAt8Ec7c` from video second 2281. The tracker survives ID confirmation at 2320. At 2688, game second 1748, tracker, state, features and API agree on amber guardians/walkers 3/1 and sapphire 3/3. |
| 2 | P1 | **Partly** | The returning HUD at 1799/1800, 1800/1800 and 1801/1802 produces zero additional deaths, zero sapphire kills and no probability. The winner survives `finish()`. Health still returns to `live`, and the guard suppresses subsequent games in findings 1–2. |
| 3 | P2 | **Resolved** | With v5, a real `StateBus`, an active subscriber and SQLite rejecting the first commit, history stays empty, the subscriber receives nothing and the debug JPEG remains unchanged. Verified at both 319 and 320 stored observations. |
| 4 | P2 | **Resolved** | Rejecting the first commit, first two commits or every commit preserves the finished marker, 320 observations, one settled death, one sapphire kill and `finished/idle` on the bus. The connection leaves its transaction and the original exception survives. |
| 5 | P2 | **Resolved** | The revive at 300 with final clock 299 is amended to `after_result=True`, remains uncounted and disappears from recent events through finish and rebuild. Verified with feed watching disabled, pending settlement and prior settlement. |
| 6 | P2 | **Resolved** | The full `199, 200, 199, 200` structure replay produces guardian counts `0, 1, 0, 1` and v5 tier-3 amber probabilities `0.28954, 0.28712, 0.28954, 0.28712`. A separate lane-order problem remains in finding 4. |

## New findings

### 1. P1 — A provisional match's result can suppress a different confirmed game

`src/dlns_live/engine/engine.py:495–501,1190–1195,1235–1237,1324–1328`

A scoreboard can be accepted while the current match has no confirmed ID. When a different ID subsequently becomes readable, `_identify()` attaches it to the ended match. The new winner guard then rejects gameplay for that ID.

**Reproduction** (`label_source=synthetic`)

- Run `game(1000, 1779, 20, static=False)`.
- Supply three non-game frames at 1020–1022, with the production scoreboard schedule reading an amber result for 112691800 at 1800.
- Supply `game(1100, 1801, 15, match_id=112714806)`.

| Result | `4195725` | HEAD |
|---|---|---|
| Final phase | `in_game` | `post_game` |
| Predictions during the 15 frames | 15 | 0 |
| Winner attributed to 112714806 | Amber | Amber |

The stored `match_end` has key `src#112714806` but scoreboard evidence naming **112691800**. The incorrect attribution predates this diff. Complete suppression of the newly identified game is the regression. `resume()` reproduces it.

**Smallest fix** — Retain the accepted scoreboard's match ID and start a separate match when a subsequently confirmed HUD ID differs. Never rename that result onto another game.

### 2. P1 — A returning HUD can prevent the next unidentified match from starting

`src/dlns_live/engine/engine.py:1286–1318,1324–1328`

The guard continues updating identity evidence while freezing `_last_live`. Consequently a match-ID reading from an already-ended game's returning HUD can incorrectly establish that a later clock reset belongs to a rerun of that game.

**Reproduction** (`label_source=synthetic`)

After the identified 1779–1798 game and accepted result above, append:

```python
game(1023, 1799, 2) + game(1030, 0, 170, match_id=None)
```

At video second 1180, the new clock has run for 150 seconds. `docs/architecture.md:93` specifies a new unidentified match.

| Revision | Phase at 1180 | Match | Hold |
|---|---|---|---|
| `4195725` | `in_game` | New provisional match | None |
| HEAD | `replay` | 112691800 | `replay` |

HEAD still holds the finished game at 1199. Removing the two returning HUD frames restores the expected behavior.

**Smallest fix** — Require evidence of the old ID on the restarted clock track before treating it as a rerun. A reading preceding that track cannot establish its identity.

### 3. P2 — Correcting a provisional ID reinstates a voided result and blocks live play

`src/dlns_live/engine/engine.py:670–677,1216–1217,1235–1237,1324–1328`

The result's event identifier changes when a correction supplies the match ID earlier. The existing `void_event` no longer applies. The new guard then suppresses gameplay that the operator explicitly restored.

**Reproduction** (`label_source=synthetic`)

Use the provisional opening from finding 1, followed by ten returning HUD frames beginning at 1799 with left slot 2 dead. Rebuild after each correction.

| Corrections | Result ID | Status | Sapphire kills | Phase |
|---|---|---|---:|---|
| None | `e819c1616de98c24` | confirmed | 0 | post_game |
| Void that event | `e819c1616de98c24` | voided | 1 | in_game |
| Also set match ID 112691800 over 1000–1019 | `74907458cc8aca0f` | confirmed | 0 | post_game |

The last rebuild also creates a broadcast outcome for amber. The unstable result ID predates this change. The loss of subsequent gameplay is new.

**Smallest fix** — Give the result an identity stable across late identification and corrections, preserving existing void references. Use that same identity for the pre-settlement void check and event emission.

### 4. P2 — Clock correction bypasses the structure lane-order guard

`src/dlns_live/engine/structures.py:107–113`  
`src/dlns_live/engine/engine.py:1609–1617,1638–1657,1719–1721`

D37 checks lane order against cumulative losses. The new as-of-time calculation subsequently removes future losses without checking whether the remaining counts still satisfy that order.

**Reproduction** (`label_source=synthetic`)

Run a fully covered 1 fps game from zero with `killfeed=[]`. Keep all structures standing except `amber:walker:left` from 490 and `amber:guardian:left` from 491. Supply clocks `499, 500, 499, 500`.

| Tick | Guardians lost | Walkers lost | Tier | p(amber) |
|---|---:|---:|---:|---:|
| Original 499 | withheld | withheld | 2 | 0.24582 |
| 500 | 1 | 1 | 3 | 0.20877 |
| Corrected 499 | **0** | **1** | **3** | **0.21335** |
| Returning 500 | 1 | 1 | 3 | 0.20877 |

The corrected tick publishes the precise combination D37 requires withholding.

**Smallest fix** — Apply `out_of_order()` to both factions' clock-filtered counts and use the resulting eligibility consistently for state and features.

### 5. P2 — Postgame HUD frames advertise live play and then signal loss

`src/dlns_live/engine/engine.py:1324–1328`  
`src/dlns_live/pipeline.py:416–433`  
`overlay/overlay.js:97–101,376–384,401`

The engine returns `post_game` with no trusted clock, but `_health()` handles the underlying in-game observation as a pending clock reading.

**Reproduction** (`label_source=synthetic`)

Extend the original returning-HUD stream through video second 1029 and inspect `served_state(bus.view(), 5)`.

| Video second | Phase | Served status | Reason |
|---|---|---|---|
| 1022 | post_game | idle | no game HUD on screen |
| 1023–1024 | post_game | **live** | clock reading pending |
| 1025–1029 | post_game | **stale** | no trusted game clock |

The overlay consequently displays `Live`, then `Signal lost`, despite a known result. Probability correctly remains null.

**Smallest fix** — Classify accepted postgame ticks as idle before the missing-clock branch. Add a production-pipeline regression checking served health as well as phase.

### 6. P2 — A transient error-path commit failure discards already-published observations

`src/dlns_live/pipeline.py:528–539`  
`src/dlns_live/run.py:273–280`

The new error handler rolls back an ordinary processing batch when its cleanup commit fails. Those frames have already reached the bus, and the caller's subsequent commit can no longer preserve them.

**Reproduction** (`label_source=synthetic`, real SQLite and StateBus)

Process `game(1000, 0, 10)` with v5, then raise `ValueError` from the source. Permit the initial periodic commit, reject only the second SQLite `COMMIT` through `set_authorizer()`, and permit the caller's final commit.

| After caller commit | `4195725` | HEAD |
|---|---:|---:|
| Stored observations | 10 | **1** |
| Stored predictions | 8 | **0** |
| Bus history points | 6 | 6 |

HEAD correctly preserves the original `ValueError`, but loses nine observations while the bus still shows game second 9.

**Smallest fix** — Separate rejected-continuation rollback from ordinary batch cleanup. Preserve a retryable transaction for the caller or retry its commit before rollback, while retaining the original processing exception.

### 7. P2 — D45e's unchanged-replay claim does not reproduce

`docs/decisions.md:61`  
`PROGRESS.md:59`  
`docs/reports/kill-sensitivity.md:164,223`

I regenerated the ten-game per-second measurement with `scripts.kill_sensitivity.per_second_kills()`, v5 and minimap replay. The tracker fix increases tier-3 eligibility.

| Measurement | Saved / reported | HEAD |
|---|---:|---:|
| Tier-3 eligible seconds | 11,116 | **11,138** |
| Tier-3 p90 | 0.0025 | 0.0025 |
| Tier-3 maximum | 0.0266 | 0.0266 |

Comparing both revisions on the same saved observations and crops accounts for all 22 additional seconds.

| Match | Additional eligible seconds |
|---|---:|
| 85214988 | 7 |
| 112691800 | 7 |
| 109111762 | 8 |

None of those additional seconds has a kill error. The worst case remains 100521177 at 977 seconds, `0.48691 → 0.46027`.

**Smallest fix** — Regenerate the per-second artifact and update the population and unchanged-replay claims. The published maximum remains supported.

## Numerical and provenance verification

The regenerated perturbation, mixed-age, two-sided, souls-context and outcome sections matched `data/eval/r11/kill_sensitivity.json` exactly. The model was `v5+14d4c965-bfcb9e40`, with 4,262 snapshots from 548 matches.

The broadcast measurements use video-derived features (`label_source=weak`) and archived comparison values (`label_source=api`). The constructed streams above are synthetic. I found no new API truth entering live feature computation.

## Tests

The requested offline `uv run pytest -q tests -p no:cacheprovider` could not acquire its cache lock under the read-only sandbox. I ran pytest from the existing virtual environment with bytecode generation and file capture disabled.

- Both changed test files — **34 passed**.
- Broader focused suite — **83 passed**, one filesystem-dependent case deselected.
- Full offline suite — **776 passed, 31 failed, 125 errors** under sandbox restrictions.

A clean unrestricted full-suite result remains unverified.

**Verdict — do not sign off**
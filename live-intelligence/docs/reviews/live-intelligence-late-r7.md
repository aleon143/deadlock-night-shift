# Late decisions (D40d-D45) — Round 7 review

**Range reviewed** `4add55f..55d49a4` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory.

Four round-6 findings are fully resolved and three are partly resolved. I found three regressions in the fixes. No files were modified.

## Round-6 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | **Partly** | The provisional result stays on `src#u1`. The following 112714806 game produces 11 predictions in 15 frames, has no winner and survives `resume()`. The outgoing scoreboard ID is missing from `finished_ids`, however. See finding 2. |
| 2 | P1 | **Partly** | The original stream starts an unidentified match at 1180. With eight returning HUD frames starting at 1790 instead, the old ID read at 1030 still holds the unidentified game as a replay at 1181. The opposite error is newly introduced in finding 1. |
| 3 | P2 | **Partly** | A newly created void retains ID `74907458cc8aca0f` through `set_match_id`, with one sapphire kill and no winner or outcome. A void stored by `4add55f` stops applying on upgrade. See finding 3. |
| 4 | P2 | **Resolved** | Full structure replay at clocks `499, 500, 499, 500` gives tiers `2, 3, 2, 3` and p(amber) `0.24582, 0.20877, 0.24582, 0.20877`. The same withholding works for sapphire. |
| 5 | P2 | **Resolved** | Production pipeline and `served_state(bus.view(), 5)` report `idle` throughout 1023–1029, with null probability. The base revision reports `live`, then `stale`. |
| 6 | P2 | **Resolved** | Rejecting the second SQLite `COMMIT` preserves the original source exception and leaves the transaction retryable. The caller's commit retains all 10 observations and eight predictions. The base revision retains one observation and zero predictions. |
| 7 | P2 | **Resolved** | Regenerated `r12` measurements match. Tier 3 has 11,138 eligible seconds, 2,146 with a kill error, p90 0.0025 and maximum 0.0266. All 22 additional seconds have correct kill inputs. |

## New findings

### 1. P1 — A genuine rerun becomes live when its ID is readable only at the start of the restarted clock

`src/dlns_live/engine/engine.py:1318–1325,1341–1351`

The first two backward clock readings are `pending` while the clock tracker establishes its replay candidate. Both pass through the post-result guard and advance `_post_result_v`. This discards identity evidence belonging to the restarted track itself.

**Failing scenario** (`label_source=synthetic`, production pipeline, 1 fps, v5)

1. Run match 112691800 from video second 1000, game clock 1779, for 20 frames.
2. Accept its amber result at 1022.
3. Show the returning HUD at clock 1800 through 1029.
4. Restart at clock zero at 1030. The original ID is readable on that frame only. Continue for 170 frames.

| Measurement | `4add55f` | HEAD |
|---|---|---|
| Phase at 1180 | replay | in_game |
| Match key | `src#112691800` | `src#u2` |
| Predictions from 1180 onward | 0 | **18** |
| Probability at 1199 | null | **published** |

At HEAD, `_last_read_v` is 1030 and `_post_result_v` becomes 1031. The reset therefore starts a new match. `resume()` reproduces the spurious match and predictions.

**Smallest fix.** Associate identity evidence with the clock candidate's first frame, including its pending readings. Reset that evidence when the candidate changes. This also addresses the remaining round-6 #2 case where a preceding highlight supplies the ID for a different restarted track.

### 2. P1 — Repeated scoreboard evidence can overwrite an earlier match's stored result

`src/dlns_live/engine/engine.py:346–347,501–509,692–696,1204–1211,1233`  
`src/dlns_live/db/store.py:248–252`

The new scoreboard-derived event ID is shared by every match segment that accepts that scoreboard. `_postgame()` accepts a finished game's scoreboard while the current match is unidentified. The event upsert then replaces the original result's match key and evidence.

**Failing scenario** (`label_source=synthetic`, real SQLite)

1. Finish identified match 112691800 with an accepted scoreboard at 1022.
2. Supply an unidentified game from video second 1030, clock zero, for 170 frames.
3. Show the first game's scoreboard again through 1203.
4. Call `finish()` and `resume()`.

Query:

```sql
SELECT event_id, match_key, video_time_s, status
FROM events
WHERE type = 'match_end';
```

| Stage at HEAD | Event ID | Match key | Video second |
|---|---|---|---:|
| Before repeated scoreboard | `74907458cc8aca0f` | `src#112691800` | 1022 |
| After repeated scoreboard | `74907458cc8aca0f` | **`src#u2`** | 1203 |
| After rebuild | `74907458cc8aca0f` | **`src#u2`** | 1203 |

The original match loses its result event, while its broadcast outcome remains. At `4add55f`, the original event survives alongside a separately keyed provisional event.

There is a related failure in the new `_identify()` branch. With a provisional result for 112691800 followed by confirmed game 112714806, `finished_ids` is empty. Showing 112691800 again starts another live match and produces 16 predictions in 20 frames. Returning to 112714806 then holds that game as a replay. A repeated scoreboard also overwrites the provisional result.

**Smallest fix.** Register an outgoing accepted result's scoreboard ID as finished when its HUD ID is unavailable. Reject scoreboards identifying already-finished games before accepting votes or emitting a result for another segment. Preserve voided-result semantics.

### 3. P2 — Upgrading an existing recording silently invalidates a stored provisional-result void

`src/dlns_live/engine/engine.py:249–250,685–696,1233–1237`  
`src/dlns_live/pipeline.py:140–163`

Both settlement and emission now use the scoreboard-derived key. Neither recognizes a correction referencing the previous video-time key.

**Failing scenario** (`label_source=synthetic`, real SQLite)

On `4add55f`, store `provisional_result()` followed by ten returning HUD frames beginning at 1799 with left slot 2 dead. Finish the recording, store a `void_event` for its result and rebuild. Open the same store with HEAD and call `resume()`, without adding another correction.

| Measurement | `4add55f` | HEAD |
|---|---|---|
| Result ID | `e819c1616de98c24` | `74907458cc8aca0f` |
| Status | voided | **confirmed** |
| Winner | None | **amber** |
| Sapphire kills | 1 | **0** |

The correction remains active in SQLite. Its intended effect disappears.

I checked all four existing local SQLite databases using immutable read-only connections. None contains a stored correction or `match_end`. The review log's statement about existing local corrections therefore holds. The compatibility failure is reproducible with a recording created by the immediately preceding revision.

**Smallest fix.** Recognize the legacy video-time result ID as an alias when evaluating stored voids, consistently before settlement and during emission, or migrate those references during rebuild. Keep the new canonical event ID.

## Numerical and provenance verification

The regenerated perturbation, mixed-age, two-sided, souls-context, outcome, engine-snapshot and per-second sections match `data/eval/r12/kill_sensitivity.json` with model `v5+14d4c965-bfcb9e40`, 4,262 snapshots and 548 matches.

| Measurement | Reproduced |
|---|---:|
| Tier-2 eligible seconds | 12,379 |
| Tier-3 eligible seconds | 11,138 |
| Tier-3 seconds with kill errors | 2,146 |
| Tier-3 p90 / maximum | 0.0025 / 0.0266 |
| Tier-3 snapshot maximum | 0.0073 |
| Worst second | 100521177 at 977 s |
| Worst probability change | 0.48691 → 0.46027 |

Comparing the earlier and current structure trackers reproduced the additional seven seconds for 85214988, seven for 112691800 and eight for 109111762. All four kill inputs agree with the API on each additional second.

The saved one-to-one kill results agree by match ID across the earlier and current runs, with 562 of 569 API deaths matched, seven misses and one extra. The tier-3 snapshot artifacts are identical. The week-55 replay also reproduces its saved summaries and objective agreement.

The broadcast features are video-derived (`label_source=weak`). The comparison kills and outcomes come from archived payloads (`label_source=api`). The constructed regression streams are synthetic. I found no new provenance violation in the reviewed changes.

## Tests

The requested offline `uv run pytest -q tests -p no:cacheprovider` could not acquire its cache lock under the read-only sandbox. I ran pytest from the existing virtual environment with bytecode generation and file capture disabled.

- `test_r6_*` — **7 passed**.
- `tests/test_late_r5.py` and `tests/test_week52_r4.py` — **41 passed**.
- Broader focused suite — **124 passed, one temporary-directory setup error**.
- Full offline suite — **783 passed, 31 failed, 125 errors** under sandbox restrictions.

A clean unrestricted full-suite result remains unverified.

**Verdict — do not sign off**
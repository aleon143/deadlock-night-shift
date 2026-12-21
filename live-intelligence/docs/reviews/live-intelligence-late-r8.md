# Late round 8 review

Reviewed `55d49a4..4ec80fa` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory. No files modified.

**Four P1 and six P2 findings.** The original round-7 reproductions pass, but related identity and correction failures remain. D46 fixes the observed week-57 handover and introduces several attribution failures on synthetic streams.

## Part 1 — Round-7 verdicts

I reran the reproductions against the earlier and reviewed engine revisions using the production pipeline, in-memory SQLite and model v5.

| Round-7 finding | Verdict | Evidence |
|---|---|---|
| #1 P1 — Genuine rerun becomes live | **Partly** | The original stream stays in replay at 1180, with zero predictions instead of 18. The preceding-highlight variant correctly starts an unidentified game at 1181. A HUD gap during the candidate still produces 18 spurious predictions. See finding 1. |
| #2 P1 — Repeated scoreboard overwrites a result | **Resolved** | Repeating the scoreboard at 1202–1203 preserves event `74907458cc8aca0f` on `src#112691800` at 1022, including after `resume()`. The provisional-result variant registers 112691800 as finished and correctly resumes 112714806 after the highlight. |
| #3 P2 — Legacy provisional-result void lost | **Partly** | A recording created with `4add55f` and void `e819c1616de98c24` rebuilds with the canonical event voided, one sapphire kill, no winner and no outcome. Repeating that scoreboard in another unidentified segment can still undo the legacy correction. See finding 3. |

## Part 2 — Findings

### 1. P1 — Rerun identity evidence is lost across a HUD gap

`src/dlns_live/engine/engine.py:431–437,1335–1341`

`_read_identity()` clears `_last_read` after a HUD gap, while the clock retains its candidate. The reset consequently loses the only identification of a genuine rerun.

**Reproduction.** Use round-7 #1, with the original ID readable only at video second 1030. Omit frames 1050–1079 and resume the same restarted clock track at 1080.

| Measurement | Reviewed revision |
|---|---|
| Phase at 1180 | `in_game` |
| Match key | `src#u2` |
| Predictions from 1180 onward | 18 |
| After `resume()` | Same erroneous result |

The converse also occurs. An isolated old-game reading at clock 1800 during an otherwise unidentified restarted track is enough to hold that new game as a replay.

**Smallest fix.** Store identification evidence on the clock candidate itself. Preserve it while that candidate continues, discard it when the candidate changes, and exclude readings belonging to the separate return track.

### 2. P1 — An unnamed rerun inserts `None` into `finished_ids`

`src/dlns_live/engine/engine.py:512–518,1335–1347`

The revised guard computes `own` from the HUD or scoreboard ID, then registers `m.match_id` instead of `own`.

**Reproduction.** Follow `provisional_result()` with a clock restart at 1030, showing 112691800 only on its first frame.

At 1180 the engine enters replay with `finished_ids == {None}`. Showing 112691800 again for 12 frames subsequently names the provisional match and lifts the replay hold. With its result voided, that sequence produces ten live predictions from the rerun.

**Smallest fix.** Register the validated integer `own`, and use the scoreboard fallback only when the result constitutes accepted identity evidence. Add a regression covering subsequent reads of the same ID and a voided scoreboard.

### 3. P2 — A repeated scoreboard can undo a legacy void

`src/dlns_live/engine/engine.py:346–350,700–705,1220–1222,1244–1248`

The legacy alias is checked only at the current emission time. A voided provisional result does not register a finished ID, allowing the same scoreboard to be processed again under a different video-time alias.

**Reproduction.** Store `provisional_result()`, an unidentified restarted game, and the original scoreboard again at 1202–1203. Rebuild separately with each correction.

| Stored void | Final event status | Winner |
|---|---|---|
| Legacy `e819c1616de98c24` | `confirmed` at 1203 | amber |
| Canonical `74907458cc8aca0f` | `voided` at 1203 | None |

Both runs overwrite the original event's match key with `src#u2`.

**Smallest fix.** When a legacy alias matches, retain the corresponding canonical void for the remainder of the rebuild. Prevent repeated scoreboard evidence from replacing an existing void's original evidence.

### 4. P1 — The last-capturer rule depends on which faction wins the majority tie

`src/dlns_live/engine/extras.py:227–244`

The handover branch runs only when `last != top`. If the last capturer is already the majority leader, execution falls back to the old majority rules.

**Reproduction.** Show sapphire captures at 200–207 and amber captures at 204–211, with the new line below the old one.

| Stream | Result |
|---|---|
| Sapphire first, amber last | No claim, permanently unresolved |
| Amber first, sapphire last | Sapphire at 204 |
| Sapphire at 200–204 with icons, amber at 204–211 | Amber event, then both counts permanently unknown |

The first two streams differ only by exchanging faction names. The third retains sapphire's pending credit because amber already leads the vote.

**Smallest fix.** Apply a qualifying last-capturer decision independently of the majority leader. Reconcile pending credits in every such decision, including ties and cases where the last capturer already has the majority.

### 5. P1 — Insufficient evidence and old votes can manufacture or duplicate a claim

`src/dlns_live/engine/extras.py:160–162,179–183,221–242`

The fallback majority checks the number of distinct times across both factions. Neither faction needs to qualify individually. Also, the current observation is appended before an expired vote window is settled.

**Reproductions.**

- Sapphire on three frames followed by amber on two produces a sapphire claim. Neither side reaches `CLAIM_MIN_FRAMES = 4`.
- Three amber readings at 900–902, a coverage gap, then real amber readings at 1100–1107 produce **two claims**, dated 900 and 1101.
- A single stray at 900 followed by four real readings at 1100–1103 produces **no claim**. Removing the stray restores the claim at 1100.
- A stray amber line at 194, a Mid Boss kill at 200 and true amber lines from 206 produce a claim dated 194. The later kill remains pending and eventually makes the count unresolved.

**Smallest fix.** Expire or settle the preceding window before admitting an observation outside it. Require side-specific qualifying evidence for capture attribution and date the claim from the qualifying sequence. Do not carry isolated votes across coverage breaks.

### 6. P2 — The reader accepts real urn lines as captures

`src/dlns_live/vision/killfeed_compact.py:267–296,335`

The absence of an arrow detection is insufficient evidence of a capture. An obscured or poorly contrasted arrow lets an urn line through the yellow-square and grey-panel checks.

I reproduced these false positives through `read_killfeed()` and inspected the cached images.

| Match | Video second | Text visible in crop |
|---|---:|---|
| 85225088 | 5733.0 | SOUL URN RETURNED! |
| 85234319 | 8221.5 | SOUL URN RETURNED! |
| 85234319 | 8761.0 | SOUL URN RETURNED! |
| 85234319 | 8925.5 | URN PICKED UP! |

Each returns `mid_boss / rejuv_claimed`. Repeating the first actual crop over four synthetic game seconds creates an amber claim without a Mid Boss kill or credit icons.

**Smallest fix.** Require positive capture-specific evidence, such as the up-chevron or capture-panel text, and retain these four crops as negative regressions.

The observed false positives were isolated in the cached footage. I found no compact capture detections on the four finals games. The genuine week-52 handover was read correctly alongside an adjacent arrow-bearing objective.

### 7. P2 — A replacement capture line can be mistaken for an older holder

`src/dlns_live/engine/extras.py:95–102,235,242`

`_last_capturer()` considers a line new only when that faction's visible line count increases. It misses a new line replacing an expired line of the same faction.

**Reproduction.** Show amber at 200–204, sapphire at 202–209, then a new bottom-most amber line at 205–210. Amber's count remains one at the replacement. The engine awards sapphire at 202.

With overlapping amber lines, it correctly chooses amber but dates the event at 200, before sapphire's intervening capture and amber's eventual recapture.

**Smallest fix.** Track line arrivals using position and line identity, including replacements. Return the winning arrival's time along with its faction.

### 8. P2 — The voting delay also applies to non-capture evidence

`src/dlns_live/engine/extras.py:184–189,212–219`

The new delay tests `claim_votes`, which also contains banners.

**Reproduction.** Confirm sapphire icons at 202. With no claim evidence, the claim is emitted at 212 as D31 specifies. Add one unconfirmed rejuvenator banner at 206, without any feed capture lines, and emission moves to 222.

A single stray capture can similarly delay an otherwise complete icon decision beyond the end of a recording.

**Smallest fix.** Distinguish active capture-line voting from other claimant evidence and settle pending decisions appropriately at recording end. Preserve D31's ten-second behavior when no capture lines exist.

The ordinary icon-only case and the existing staggered-icon rejection tests pass.

## Part 3 — Numerical and provenance review

### 9. P2 — The week-57 comparison mixes evaluation settings

`docs/reports/week57-clean-test.md:24,31–32,42–43`

The alive comparison uses unfiltered week-57 results against titan-filtered comparison games. The probability comparison uses minimap-enabled week-57 and week-55 results against the ten-game baseline without the minimap.

I regenerated the following figures.

| Measurement | Week 57 | Week 55 | Ten games |
|---|---:|---:|---:|
| Alive runs, complete API timeline | 10 / 14 s | 7 / 7 s | 60 / 23 s |
| Alive runs, titan window excluded | 9 / 3 s | 6 / 4 s | 50 / 4 s |
| Probability gap, minimap enabled, median / max | 1.41 / 4.10 | 0.64 / 2.21 | 1.12 / 21.59 |
| Probability gap, minimap disabled, median / max | 2.18 / 7.76 | 1.57 / 5.61 | 1.565 / 24.37 |

Probability gaps are percentage points. The ten-game comparison pools 78 snapshots.

**Smallest fix.** Report both settings consistently across all three columns. Clarify that the week-57 14-second run disappears under the same titan exclusion used for the comparison games.

### 10. P2 — The report overstates what the original reader observed

`docs/reports/week57-clean-test.md:51–61`; `docs/decisions.md:64`; `docs/killfeed.md:294–296`

The original week-57 scan contains **zero Mid Boss feed entries**. Its events at 1039 and 1471 are icon-derived claim estimates, emitted at 1049 and 1481. The report describes the engine as having found both kills.

The reported wipe preceding amber's capture is also unsupported by the archived death data. At 1039, when amber's first capture line appears, the API has one sapphire player dead and the engine reports five alive. The later fight reaches one sapphire player alive.

Finally, there are four isolated urn false positives in the cached crops. Three fall outside the evaluation's −3 to +60-second Mid Boss windows. The fourth, at game second 1650, falls inside the window following the kill at 1599.

**Smallest fix.** Separate API destruction times, visually observed feed evidence, icon-derived claim estimates and emission times. Remove the unsupported wipe sequence. State four isolated false positives overall, three outside scoring windows.

### Measurements verified

The principal week-57 results reproduce from both saved scans with `v5+14d4c965-bfcb9e40`.

| Measurement | Original | D46 |
|---|---:|---:|
| Kills matched | 54/54 | 54/54 |
| Extra kills | 0 | 0 |
| Structure agreement | 42/42 | 42/42 |
| Mid Boss agreement | 10/14 | 14/14 |
| Tier-3 snapshots | 7/7 | 7/7 |
| Maximum probability gap | 4.10 points | 3.95 points |
| Video log loss | 1.0055 | 0.9981 |
| API-input log loss | 0.9537 | 0.9537 |

Also verified:

- Week-57 alive accuracy, badge misses, souls errors and aligned souls measurements.
- All seven week-57 snapshots belong to the DLNS test split. The match started September 23, after the September 17 cutoff.
- The archive contains 188 differing killer/claimant pairs among 1,111 Mid Boss entries.
- All 13 week-40/52 claim sides agree with the API after adding the new detections to the stored scans. Kill counts remain unchanged.
- The ten-game baseline reproduces 562/569 kills with one extra. Both minimap configurations reproduce the saved per-game summaries, as does week 55.

The D46 disclosure that the reader was designed after observing the week-57 failure is appropriate. Week 57 remains held out from the model, while its revised Mid Boss attribution is a post-failure measurement.

## Tests

**193 passed, three deselected** across the focused engine, late-review, extras and compact-feed suites. The three deselected tests require temporary directories unavailable in the read-only sandbox. An unrestricted full-suite run remains unverified.

All constructed regression streams above are synthetic. Cached broadcast observations are video-derived evidence. Archived payload comparisons use API labels.

do not sign off
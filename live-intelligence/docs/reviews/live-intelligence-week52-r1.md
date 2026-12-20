Reviewed `20294b5..ec4c12a` read-only. All 47 focused tests passed. I independently replayed the ten cached games and reproduced the reported one-to-one totals.

| Broadcast | Matched | Extra | Missed |
|---|---:|---:|---:|
| Finals | 218/219 | 0 | 1 |
| Week 40 | 169/172 | 0 | 3 |
| Week 52 | 175/178 | 3 | 3 |

The aggregate measurements are reproducible. There are correctness problems underneath them, including a confirmed false kill in the actual week-52 footage.

All paths below are relative to `live-intelligence/`.

## P1 — Wrong results

**1. A single compact kill line confirms two Rejuvenator deaths.**  
`src/dlns_live/engine/engine.py:796,839` and `src/dlns_live/engine/extras.py:257–272`

Reproduced on match **100521177**. The cached frames at video times 7575, 7579 and 7582 show the same LOMEIN → FEAKY MLC GOOBER line moving upward. The API lists one amber death at 947 s and the next at 958 s.

| Game time | Engine result | Witness usage |
|---|---|---|
| 949 | Counts death dated 948 | 1 |
| 954 | Counts another death dated 951 | 2 |

The compact event gains another unit of witness capacity after six seconds. The second use returns the portrait time as though it were another line. D40 consequently counts a real revive as a kill. This is the extra at 951 in the final score.

**Fix:** Require an independently observed, unused line for a revive override. Do not allow duration-derived additional capacity to confirm revives. Add a regression reproducing this exact sequence.

**2. Revives can steal a genuine death's sole witness inside the three-second window.**  
`src/dlns_live/engine/engine.py:832–846,853–856`

A synthetic revive at 300, ordinary death of another same-side player at 302, and one kill line starting at 302 produced a confirmed revive kill at 300 and an unwitnessed, uncounted ordinary death at 302.

The queue processes the revive first. Narrowing the window still permits this collision.

**Fix:** Resolve competing candidates together, prioritizing ordinary deaths and closer matches before granting a revive override. Apply the same rule during settlement.

**3. D38 permits invented early kills across coverage gaps.**  
`src/dlns_live/engine/engine.py:691–700,714–735`

The floor suppresses the reset of the portrait's debounce run along with the coverage penalty.

I reproduced a confirmed kill dated **9 s** using one dead reading at 9, no portrait readings from 10–22, and one dead reading at 23. The engine retained `kills_complete=True`. A full coverage break followed by a dead portrait at 23 also generated a counted kill.

**Fix:** Always break debounce runs and require reconfirmation after a lapse. Apply the floor separately to completeness and reject death transitions whose onset falls within the assumed death-free interval.

**4. A paused game can permanently disable a healthy classifier and double-count a death.**  
`src/dlns_live/engine/engine.py:710–718,771–782`

I simulated 40 normal frames followed by a death at 43 s, a pause with 70 readings of the same seven-second countdown, then normal countdown progression.

The frozen timer cannot satisfy the ticking rule. The classifier becomes stuck, the player becomes alive during the pause, and the resumed countdown produces a second death at 44. The final count is two kills for one death, with complete coverage.

**Fix:** Exclude paused or repeated clock readings from stuck detection and preserve the active death episode when changing classifier mode.

**5. A stuck portrait can generate a second kill from the same countdown after a coverage break.**  
`src/dlns_live/engine/engine.py:638–644,710–716` and `src/dlns_live/engine/extras.py:340–345`

Reproduced with a stuck portrait and a 45-second countdown starting at 150. Countdown readings disappeared from 156–162, followed by a coverage gap through 175. The same countdown resumed with its original projected expiry.

The engine emitted confirmed deaths at **151 and 177**. The coverage reset erased `episode_end`, defeating `continues_death`.

**Fix:** Preserve the projected expiry of a previously counted death across a coverage break for duplicate suppression, while resetting current countdown evidence. Require independent evidence before counting another episode.

**6. Counted revive overrides are published as confirmed revives for the victim side.**  
`src/dlns_live/engine/engine.py:817–824,1306–1314`

In match 100521177 at 948, the engine increments sapphire's kills and publishes `type="revive"`, `side="amber"`, `victim_side=None`, `status="confirmed"`.

Consumers receive contradictory accounts of the same event. The original revive classification is a heuristic, and the kill-line override does not establish that a revive actually happened.

**Fix:** Publish counted deaths as kills with their credited and affected sides. Retain the revive hypothesis separately in evidence. Publish an uncounted revive as such.

## P2 — Likely bugs and unsupported claims

**7. The floor's alleged misreading remains a real dead state.**  
`src/dlns_live/engine/engine.py:714–732`

The first-sight branch preserves completeness but leaves `DebouncedFlag.state=True`. In the actual 100502891 replay, sapphire has five players alive at 5–6 s and 10–11 s, despite its first API death being at 150.

In a synthetic stuck stream with countdowns starting at 40 and 100, only the latter death was counted because the first remained inside the original false dead episode.

**Fix:** Discard the early false death from the debounced state, while retaining the raw reading for stuck detection. Test alive counts and a genuine countdown before the 60-reading threshold.

**8. Unwitnessed revives incorrectly degrade feed reliability.**  
`src/dlns_live/engine/engine.py:793–796`

A witnessed ordinary death followed by two legitimate, unwitnessed revives produced witness history `[True, False, False]`. The next unsupported ordinary portrait death was counted because the feed was deemed unreliable.

The absent kill lines are expected for genuine revives.

**Fix:** Exclude uncounted revive candidates from the feed-reliability denominator.

**9. An unreadable objective panel becomes affirmative kill evidence.**  
`src/dlns_live/vision/killfeed_compact.py:95–103,199–206`

I constructed a valid compact line containing an opposing-colour 170 px panel. With the FRIENDLY template visible it classified as `other`. Obscuring part of the word changed it to `kill` at confidence 0.85. A completely textless panel also classified as a kill.

The new width allowance admits objective-sized panels even when the text discriminator has no usable evidence.

**Fix:** Introduce an unreadable result for inadequate text evidence and keep ambiguous wide panels unclassified. Test complete compact lines with visible, occluded and missing text.

**10. Missing API player data is reported as a verified successful check.**  
`src/dlns_live/eval/no_early_death.py:28–38,60–64`

Calling `check_store` with an assuming match and a loader returning `{}` produced `status="held"`, `violated=False`, `label_source="api"`.

The implementation rejects missing `death_details` on present players but accepts an entirely missing roster. All 548 archived matches I inspected have 12 players.

**Fix:** Validate roster completeness before evaluating the assumption. Report unusable payloads separately and never persist them as successful API checks.

**11. The stated classifier separation and remaining-misses explanation are inaccurate.**  
`src/dlns_live/engine/engine.py:69–72` and `docs/backlog.md:21–24`

The comment claims no other portrait across ten games exceeds 16% dead readings. Replaying the actual engine tallies gives:

| Match | Portrait | Dead readings |
|---|---|---:|
| 109111762 | right 4 | 429/1,734 (24.74%) |
| 109130915 | right 4 | 22.11% |
| 112714806 | right 3 | 21.74% |

The backlog also says only wrong pairing and late countdown remain. The actual residual API misses are 867, 809 and **1276**, with the latter still belonging to the long-name case.

**Fix:** Scope the 16% claim to the week-52 sample and document the actual residual misses and extras, including the duplicate revive witness.

## P3 — Test coverage

**12. Two regression tests do not isolate their intended fixes.**

- `tests/test_id_misreads.py:35–39` uses a five-digit, low-confidence ID. Removing the confidence check still passes because the length check rejects it. Use a full-length unrelated ID at confidence 0.5.
- `tests/test_week52_misses.py:70–85` exercises only `reads_friendly`. Restoring the old 140 px classification limit would still pass these tests. Exercise `read_killfeed_compact` with complete synthetic lines and assert their resulting kinds.

## Measurement assessment

I confirmed the 548-match minimum first death of 36 s and the four matches relying on D38. The recorded model comparisons and aggregate kill scores agree with the cached results. D40 appropriately identifies week 52 as fitted data.

The zero net kill error is genuine arithmetic, but the duplicate kill at 951 and missed death at 1276 demonstrate why it cannot establish event correctness.

No files were modified.

**do not sign off**
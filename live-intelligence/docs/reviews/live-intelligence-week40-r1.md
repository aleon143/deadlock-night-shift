## Review findings

### P0 — Silent corruption and evaluation integrity

**1. Feed-event ID reuse silently suppresses unrelated kills.**  
`src/dlns_live/engine/extras.py:89,230–232,247–258`

`feed_used` is keyed by Python's `id(ev)`. Closed events are discarded after 120 seconds, but their usage records survive. Python can assign the same ID to a subsequent event, which then inherits the previous event's exhausted capacity.

**Evidence:** I repeatedly created two-frame kill lines 160 seconds apart, consumed each witness and advanced the tracker by 130 seconds. Three independent runs rejected a fresh line at the fifth, third and fourth events respectively. This also violates deterministic replay.

**Smallest fix:** Store the consumed count on `FeedEvent` itself. Add a regression covering repeated creation, consumption and expiration of events.

**2. A compact feed can establish a falsely complete Mid Boss count.**  
`src/dlns_live/engine/extras.py:128–134,369–390`

Every observed feed contributes to Mid Boss coverage, including compact feeds that explicitly cannot classify Mid Boss events. The engine can consequently supply a known zero to tier 3 despite having no usable claim reader.

**Evidence:** Feeding the actual `feed_w40_2400.jpg` compact entry periodically, empty feed observations otherwise, and no credit readings through game time 1399 returns `mid_boss_known(1399) == True`.

**Smallest fix:** Track Mid Boss coverage separately from kill-feed coverage. Once compact style is established, require independent credit coverage or another supported claim source. Test compact-only observations through a possible claim period.

**3. Countdown interruptions can manufacture a second death during one continuous respawn.**  
`src/dlns_live/engine/extras.py:273–282,357–360`; `src/dlns_live/engine/engine.py:606–607`

When countdown evidence expires, a weak portrait classifier can reconfirm the player alive. A later reading of the same countdown then creates another death.

**Evidence:** Using the new `countdown_stream` helper with `[30, 29, None, None, None, None, None, None, 22, 21, 20, 19]` produces two confirmed Sapphire kills, at 301 and 309, for one uninterrupted timer. Both events have confidence 0.01.

Separately, `[6, 5, 0, 0, 0]` produces a death beginning with the stale positive countdown evidence even though the next reading is zero.

**Smallest fix:** Track countdown-confirmed death episodes per slot, invalidate positive evidence on a trustworthy zero, and prevent a matching continuation from initiating another death before the projected respawn. Reset this state on coverage and mapping resets. Add both regression cases.

**4. Clock reversal can leak a future kill into the model.**  
`src/dlns_live/engine/engine.py:696–704,1058–1074`

Witness resolution can publish a death whose game time is later than the accepted current clock. Cumulative kills include it immediately, while the 180-second calculation excludes it.

**Evidence:** After two witnessed deaths, a third portrait changes at 380, its confirming frame reads 379, and its feed line was seen at 379–380. The accepted live tick at 379 contains `sapphire_kills = 3`, `sapphire_kills_180s = 2`, and a confirmed death dated 380. All three deaths are within the 180-second window apart from that future timestamp.

**Smallest fix:** Defer resolution of future-dated candidates until the clock catches up. Exclude future-dated events from cumulative model features and add a regression for an accepted one-second backward step.

**5. Pro-adaptation hyperparameter selection leaks tuning labels into its prior.**  
`src/dlns_live/ml/pro_adapt.py:85,143–150,168`

Although this experiment was outside the enumerated D33–D36 changes, it is in the requested diff. `choose_lambda` splits DLNS training into fit and tuning groups, then uses v5's calibration slope fitted on **all** DLNS training labels to construct the prior for every candidate.

**Evidence:** Recalibrating the prior exclusively on the inner fit groups changes the selected penalty at both relevant tiers.

| Tier | Shipped calibration | Inner-fit calibration | Selected λ before → after |
|---|---:|---:|---:|
| 1 | 1.29114 | 1.37535 | 0.1 → 0.01 |
| 2 | 1.32424 | 1.39878 | 0.1 → 0.01 |

The outer validation split remains separate, but the reported experiment evaluates a contaminated tuning procedure.

**Smallest fix:** Recalibrate a copy of the ranked model on the inner fit partition before choosing λ. Retain the full-training calibration for the final refit. Rerun the experiment and update `docs/model.md`.

**6. The before/after report presents one match's log loss as the three-match result.**  
`docs/reports/week40-before-after.md:86–88`

The reported eight snapshots and API/video log losses describe match 85214988 alone.

**Evidence:** Running `eval.model_on_video` against v5 and the current enriched scans produces the following.

| Match | Snapshots | API log loss | S2 video log loss |
|---|---:|---:|---:|
| 85214988 | 8 | 0.4742 | 0.4630 |
| 85225088 | 9 | 0.4314 | 0.4176 |
| 85234319 | 9 | 0.3539 | 0.4033 |
| Pooled | 26 | ≈0.4177 | ≈0.4266 |

The pooled comparison reverses the apparent direction of the API-versus-video difference.

**Smallest fix:** Explicitly attribute the existing figures to 85214988, or recompute all three states over the same 26 snapshots and report the pooled figures.

**7. The countdown coverage claims lack reproducible API-labelled denominators.**  
`docs/decisions.md:41`; `docs/reports/week40-before-after.md:60`; `PROGRESS.md:40`

The claimed coverage of 0.81 on week 40 and 0.994 on finals does not follow from the project's API-labelled portrait evaluation.

**Evidence:** Applying `train_portraits.load_game`, `Game.remaining()` and the `eval_portraits` eligibility condition `remaining > 1` to the enriched readings gives:

| Match | Read / eligible | Coverage |
|---|---:|---:|
| 85214988 | 1,439 / 1,874 | 0.768 |
| 85225088 | Slot mapping unresolved | Unscorable |
| 85234319 | 1,483 / 1,913 | 0.775 |
| Four finals combined | 6,055 / 6,269 | 0.966 |

The two mappable week-40 matches alone exceed the stated denominator of 2,083. The remaining match fails the project's slot-mapping eligibility check.

**Smallest fix:** Publish the sampling procedure and exact numerator, denominator and label source for each measurement. If these are classifier-selected portraits, identify the measurement as weak-labelled coverage. Preserve the unresolved mapping exclusion for API-labelled results.

### P1 — Incorrect live behaviour

**8. A transient HUD loss or accepted clock jitter prematurely rejects a valid death.**  
`src/dlns_live/engine/engine.py:703–704,808–814`

One non-game frame flushes every pending death. An accepted clock reading below `first_t` also immediately rejects the candidate, even inside the supported clock jitter.

**Evidence:** With `trusted_feed_then({("left", 4)})`, adding a kill line at 384–389 produces three Sapphire kills. Changing only frame 382 to `in_game=False` produces two. An accepted clock sequence of `380, 380, 379, 380, 381` with the matching line on the last two frames produces the same loss.

The existing HUD-loss test covers permanent disappearance, without testing recovery.

**Smallest fix:** Preserve candidates through transient HUD gaps and supported clock jitter. Settle them at confirmed match termination, a genuine coverage boundary, or expiry of the witness window.

**9. Coverage breaks retain stale witnesses, while direct match changes discard pending deaths.**  
`src/dlns_live/engine/engine.py:228–232,249–256,560–565`; `src/dlns_live/engine/extras.py:325–329`

Coverage reset clears countdown evidence but leaves feed events available. Conversely, `_start_match` replaces the pending queue without resolving it.

**Evidence:**

- A line at 376–377, followed by a 20-second video gap and a newly dead portrait at game time 380, produces a counted death witnessed by the pre-gap line at 376.
- `death_stream(n_after=3)` followed directly by `game(1303, 0, 30, match_id=112714806)` leaves the previous match with only its `match_start` event. Its confirmed portrait death disappears entirely.

**Smallest fix:** Establish an explicit witness boundary on coverage loss. Settle pending deaths against the outgoing match before resetting it, persist those events, and retire pre-boundary feed candidates. Test both transitions.

**10. A kill line first appearing at the inclusive +10-second boundary cannot qualify.**  
`src/dlns_live/engine/engine.py:60–62,699–704`

The matching window includes +10 seconds, but the candidate expires on that frame before the second required observation can arrive.

**Evidence:** With the trusted-feed helper and a death at 380, a line visible at 390–395 leaves the kill count at two. Starting the same line earlier allows the third kill.

**Smallest fix:** At expiry, retain an eligible first-frame line long enough to receive its confirmation. Alternatively, explicitly shorten the documented first-sighting window. Add boundary tests at +9, +10 and +11 seconds.

**11. A single kill classification and an objective classification can satisfy the two-frame kill requirement.**  
`src/dlns_live/engine/extras.py:245–251`; `src/dlns_live/vision/killfeed.py:622–626`

`ev.frames` counts all classifications. `ev.kind` is the confidence-weighted winner. Together these checks do not establish that two frames classified the line as a kill.

**Evidence:** A frame classified as `kill` with confidence 0.9 followed by a matching `objective/guardian` frame with confidence 0.8 confirms the third death in `trusted_feed_then`. There was only one kill reading.

**Smallest fix:** Maintain a per-kind observation count on the tracked event and require two kill observations in addition to the winning classification. Cover mixed classifications in both witness and reader evaluation tests.

**12. Voided deaths consume witnesses needed by valid deaths.**  
`src/dlns_live/engine/engine.py:660–663,692–703`

The engine consumes witness capacity and updates reliability before `_emit` applies an operator's `void_event` correction.

**Evidence:** With two previously witnessed kills, simultaneous deaths in left slots 2 and 4 at 380, and one line at 381–385, voiding slot 2 leaves its event holding the witness. Slot 4 becomes uncertain and uncounted. The corrected total is two instead of three.

**Smallest fix:** Resolve the stable event ID and void status before reserving capacity or changing reliability history. Retain the voided event for audit. Add a correction-and-replay regression with competing candidates.

**13. Style detection fires in both directions on the cached broadcasts.**  
`src/dlns_live/vision/killfeed.py:433–441`; `src/dlns_live/vision/killfeed_compact.py:139–144`

The arrow and padding checks do not establish reliable style separation. Any compact result suppresses the full reader, while an empty compact result lets the full reader process week-40 frames.

**Evidence:** Rescoring the cached 2-fps crops identified:

- Finals 112691800, `002244.5.png`, produces two `compact_unclassified` entries. Finals 112714806, `005126.5.png`, produces another.
- Week 40 produces 7, 4 and 15 full-reader `rejuv_claimed` entries respectively, plus 1, 5 and 4 full-reader objective entries. For example, `85214988/000952.0.png` gives a claim at confidence 0.85 around game time 12, long before the first API Mid Boss at 1155.

The false finals detections did not change aggregate kill scores in this replay. The week-40 claims entered the voting path, although they did not produce additional committed claims in the 1-fps replay.

**Smallest fix:** Require stronger compact panel geometry and retain a confirmed broadcast style across empty or unreadable frames. Prevent unsupported full-reader claims on confirmed compact broadcasts. Add the cited real crops as negative regression fixtures.

### P2 — Limited defects and contract gaps

**14. Legitimate contract-shaped feed entries can crash the engine.**  
`src/dlns_live/engine/extras.py:219–228`; `src/dlns_live/vision/killfeed.py:553–554`

`FeedEntry` permits an omitted fingerprint, and `docs/contracts.md:152–153` does not require one. Construction succeeds with the default empty tuple, then `_widths` indexes positions 6 and 7.

**Evidence:** Removing `fingerprint` from the test helper's otherwise complete `feed_kill("amber")` payload raises `IndexError: tuple index out of range`. The existing `TypeError` handler does not catch it.

**Smallest fix:** Validate fingerprint shape and width types before submitting an entry to `FeedTracker`. Preserve any independently usable claim data. Test missing and truncated fingerprints.

**15. The compact evaluation overstates observation coverage and its held-out status.**  
`docs/killfeed.md:301–311`; `src/dlns_live/tools/eval_killfeed.py:40–42`

The document says every API death was observed. The scorer reports 59 observed deaths out of 60 for 85225088. The death at game time 2018 fails `_observed(times, t, (0, 5))`. The reported recall of 0.9833 is valid using all 60 deaths, while observed-only recall is 1.0.

The scorer also exports `held_out` for games repeatedly scored during development, despite the document's subsequent near-held-out qualification.

**Smallest fix:** Report observed denominators of 54/54, 59/60 and 58/58. Export the near-held-out qualification with the evaluation results while retaining the prohibition on fitting those games.

**16. The new one-to-one scorer omits label provenance and silently accepts absent API death data.**  
`scripts/kills_one_to_one.py:28–36,53–63`

The returned evaluation row lacks the `label_source` required by `docs/contracts.md:93–97`. Additionally, `pl.get("death_details") or []` treats unavailable death data as zero deaths, unlike the existing model feature loader, which rejects that payload.

**Evidence:** The scorer's returned dictionary contains no `label_source`. A player with missing or null `death_details` contributes zero deaths to both the denominator and API kill totals.

**Smallest fix:** Return `"label_source": "api"` and reject unavailable death details before scoring. Add regression tests for incomplete payloads and provenance.

---

**Verification:** The current enriched scans reproduced the headline one-to-one totals of **167/172 on week 40 and 218/219 on finals**, along with the stated compact kill-line precision and recall. The focused offline tests passed 99 tests, with three temporary-directory-dependent tests excluded. The full suite encountered filesystem and local-server restrictions in the read-only sandbox, so I could not establish a clean full-suite result. No files were edited.
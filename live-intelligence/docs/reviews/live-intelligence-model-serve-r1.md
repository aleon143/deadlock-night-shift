P0: 0 | P1: 4 | P2: 14

## P1 — High

1. **P1 — The glyph reader's held-out game repeats a training match.** `src/dlns_live/tools/train_glyph.py:44–52`, `docs/glyph-reader.md:43`, `docs/agent-glyph-report.md:19`

   `g2` is used for training and `g3` is reported as an unseen game. Both are match **112714806**. I counted 122 and 132 exact OCR matches for that ID in the corresponding intervals of `data/minimap/kSoLtekXbKk/clock.jsonl`. `docs/minimap.md:114–120` independently confirms the repeated broadcast through destruction times and pauses. Consequently, the reported 233/233 clock and 723/723 team-souls results cannot establish generalization to an unseen match.

   **Smallest fix:** Group splits by verified match ID. Reclassify `g3` as a repeat showing, remove the unseen-game claims, and evaluate on a genuinely independent match. Add a split-disjointness test.

2. **P1 — The shipped model reverses the effect of a soul advantage in long games.** `src/dlns_live/ml/model.py:94–101,162–183`, `tests/ml/test_model_inference.py:112`

   The unconstrained quadratic time interactions make the marginal effect of additional souls negative at realistic late-game totals. With `models/current`, 3,600 seconds, six alive per side, equal kills and recent gains, and sapphire at 400,000 souls, I reproduced the following tier-2 predictions.

   | Amber souls | Amber win probability |
   |---:|---:|
   | 360,000 | 74.00% |
   | 400,000 | 50.00% |
   | 440,000 | 22.55% |

   This occurs within the downloaded data's range. Increasing amber souls by 10% on actual match 114574476 at 3,600 seconds reduces tier-2 probability from 0.6752 to 0.3331. The existing monotonicity test uses short synthetic games and misses this.

   **Smallest fix:** Bound the time interaction at a validated cutoff or constrain the fitted soul effect, then retrain and reevaluate. Add monotonicity regression tests covering 55–60 minutes and observed late-game totals.

3. **P1 — The live minimap tracker ignores the configured sampling rate and can permanently declare a standing structure destroyed.** `src/dlns_live/run.py:103–108,148`, `src/dlns_live/pipeline.py:246–249`, `src/dlns_live/vision/minimap.py:184–190`

   The tracker supports FPS scaling, but the pipeline constructs it with no arguments. It therefore always uses the 1-fps thresholds. I decoded the held-out `qp0mpcj7qYs` footage from video seconds 1400–1416 at 6 fps. The default tracker declared `sapphire:guardian:center` destroyed at video time 1412.83, approximately game second 398. The API destruction time is **534**. `StructureTracker(fps=6)` emitted no destruction on the same observations. The false event is irreversible.

   **Smallest fix:** Pass the configured FPS into the tracker factory. Prefer elapsed-time evidence if capture drops frames. Add a regression using this occlusion sequence at multiple sampling rates.

4. **P1 — Tier 3 uses the eventual Mid Boss claimant before that information is observable.** `src/dlns_live/ml/features.py:168–171,218–220`, `docs/minimap.md:177–184`

   The feature credits `team_claimed` at `destroyed_time_s`. The documentation establishes that claiming-side evidence appears 4–10 seconds after the kill. Ranked match 107807133 has a boss killed by Team1 at exactly the 1,500-second snapshot but subsequently claimed by Team0. That snapshot immediately credits Team0. Ranked **test** match 156532051 also has a destruction exactly at 1,500 seconds. Removing that premature credit changes its shipped tier-3 prediction from 0.2420 to 0.2330.

   **Smallest fix:** Use an actual claim timestamp when available. Otherwise exclude ambiguous snapshots from tier-3 fitting and evaluation, or withhold that feature until the claim is observable. Add a kill-versus-claim timing regression.

## P2 — Medium

5. **P2 — Acquisition persists unnecessary player identifiers and unrestricted API fields.** `src/dlns_live/acquire/highrank.py:227–233,264–271`

   Both the temporary page cache and completed day files preserve the complete response. The first stored ranked match I inspected contains 12 nonempty `account_id` values. I found no Steam names or countries in that sampled payload, but neither storage path filters them if returned. The model needs player slots, not account identities.

   **Smallest fix:** Project payloads onto an explicit allowlist before either disk write. Remove existing personal identifiers from the cached corpus and regenerate its hashes. Test both cache and completed-day storage with injected name, country and account fields.

6. **P2 — The service accepts and publishes contradictory or out-of-phase probabilities.** `src/dlns_live/serve/bus.py:60–65,193–199`, `src/dlns_live/serve/app.py:81–83`, `overlay/overlay.js:357–358`

   Publishing `health.status="live"` with `phase="paused"` and probabilities `{amber: 0.8, sapphire: 0.8}` succeeds. `served_state()` returns both values unchanged. A null phase also passes and the overlay treats it as gameplay. This violates contracts §§3–4. The overlay derives one percentage from the other, masking contradictory input.

   **Smallest fix:** Validate complementary probabilities within a rounding tolerance. Suppress probabilities and history unless the phase is explicitly `in_game` and health is live. Test paused, replay, null-phase and inconsistent pairs.

7. **P2 — A malformed snapshot can poison `/state` and SSE after successful validation.** `src/dlns_live/serve/bus.py:34–65,167–179`, `src/dlns_live/serve/app.py:100–105,148–168`

   I published an otherwise valid snapshot with `confidence.souls=float("nan")`. The bus recorded it as published with zero rejections. Serializing the served envelope then raised `ValueError: Out of range float values are not JSON compliant`. The latest snapshot remains unusable until another publication.

   **Smallest fix:** Validate JSON serializability and finite numbers before replacing the latest snapshot. Convert validation failures to `SchemaError` and test that the previous valid state survives.

8. **P2 — Joining a game late silently turns unknown structure history into zero losses.** `src/dlns_live/vision/minimap.py:202–227,240–246`, `src/dlns_live/pipeline.py:248`

   I initialized a fresh tracker with 60 readings of `g1_guardians_destroyed.jpg`. All six guardians had already fallen according to the fixture's API truth. Both guardian-loss counts remained zero, while `is_standing("amber:guardian:left")` returned `None`. The integration marks objectives observed immediately on the first visible minimap.

   **Smallest fix:** Keep loss counts unknown until the required structures have known states, or establish a separately validated late-join initialization. Do not enable complete objective features merely because the map is visible.

9. **P2 — Minimap evaluation understates live detection latency.** `src/dlns_live/tools/eval_minimap.py:199–200,225–236`, `docs/minimap.md:79–81,106`

   The evaluator records `ev.time_s`, the retrospectively estimated first absence, while the documentation describes declaration timing. I replayed the 26 held-out destructions using the saved crops and the same tracker.

   | Timing measure | Median | p90 | Maximum |
   |---|---:|---:|---:|
   | First absence, as reported | 5.75 s | 21.5 s | 30 s |
   | Actual declaration | 21 s | 40 s | 56 s |

   **Smallest fix:** Report both timestamps separately. Use `declared_s` for live detection latency and declaration-based acceptance criteria. Add an evaluator test with a prolonged occlusion.

10. **P2 — The live glyph configuration returns readings with zero confidence.** `src/dlns_live/run.py:87–92`, `src/dlns_live/vision/glyph.py:410–418,451–452,485–491`

    The documented recommendation is 0.9, but `build_reader` loads the default threshold of 0.0 and supplies no hybrid threshold. On saved `g2` strips, the default reader returned `54k` at confidence 0.0 at video 4646 and `94k` at confidence 0.0 at 4650, both against consistent teacher readings of `74k`. At `g3` video 8540 it returned `13:91` at confidence 0.0.

    **Smallest fix:** Configure the live glyph and hybrid readers with the recommended threshold. Preserve explicit threshold-zero operation for evaluation. Test the actual `build_reader` configuration with rejected readings.

11. **P2 — Partial occlusion can produce a confidently truncated team total or clock.** `src/dlns_live/vision/glyph.py:96–111,260–269,370–384,444–452`

    Using the committed fixtures and `GlyphReader.load_default(min_confidence=0.9)`, setting the first 11 columns of `team_sapphire.png` to black changes `143k` into **`43k` at 0.9989**. Blanking the first 37 columns of `clock_b.png` changes `19:09` into **`9:09` at 1.0**. The remaining glyphs score well despite the missing leading digit.

    **Smallest fix:** Reject suspiciously truncated plates or text touching an occluded boundary using expected field geometry. Add both transformations as regression fixtures.

12. **P2 — The time-based glyph split uses test observations to decide training labels.** `src/dlns_live/tools/train_glyph.py:152–154,164–195`

    `label_consistent` runs over the entire scan before the split is applied. The final training frame at video 2099 receives 14 trusted labels, including `19:31`, using the next observation at 2100 from `g1_late`. Conversely, the test label filter inherits training-period history.

    **Smallest fix:** Apply the split boundaries before label filtering and reset the filter's history per split. Test that changing the first held-out observation cannot change any training label.

13. **P2 — Interrupted downloads can silently finish with missing matches.** `src/dlns_live/acquire/highrank.py:213–218,245–269,289–297`

    Cached pages are identified only by date and cursor. With a mocked five-match response, resuming a cached two-row page with `page_size=3` marked the day complete with two matches and made no further request. Independently, `page_size=1` stopped after two matches because a valid page whose sole ID equals the cursor triggers `max_id == cursor`.

    **Smallest fix:** Include the pagination configuration in cache identity or reject incompatible resumes. Track whether any valid cursor advancement was obtained, allowing a returned ID equal to the inclusive cursor. Add both regression cases.

14. **P2 — Retry-After is lost when retries are exhausted.** `src/dlns_live/acquire/client.py:95–98,106–113,150–157`

    With an injected clock, `max_retries=0` and a 429 carrying `Retry-After: 45`, a subsequent request was issued at second 3. The delay is applied only when another attempt remains in the current `get`. HTTP-date Retry-After values are also ignored.

    **Smallest fix:** Maintain a client-wide monotonic next-allowed-request deadline, update it even on the final failed attempt, and parse both valid Retry-After formats. Test consecutive calls after exhaustion.

15. **P2 — Bundle loading silently accepts incompatible model definitions.** `src/dlns_live/ml/model.py:309–324`, `src/dlns_live/ml/inference.py:39–43`

    In an in-memory copy of the shipped manifest, I changed the schema to an unsupported value and tier-1 `scale` to `[1]`. Loading succeeded because NumPy broadcasts that scale. The documented 613-second, 42k-versus-52k example changed from 0.11077 to **0.000416**. Unknown model kinds also fall through to the LightGBM loader, whose filename is unrestricted.

    **Smallest fix:** Validate schema, supported kinds, contiguous tiers, ordered features, exact coefficient dimensions, finite calibration values, strictly positive scales and prior bounds. Restrict referenced files to the bundle directory. Add malformed-manifest tests.

16. **P2 — Selection and comparison claims overstate what the evaluation establishes.** `docs/reports/model-eval.md:18,23,56–58`, `docs/model.md:33,41–43,94–96`

    The report correctly discloses the selection-rule change after seeing test results in §3, but elsewhere calls the test data untouched and says it played no part. The model document also cites test results as the reason for retaining the broader rank criterion. Additionally, the claim of being “at least as good as training on 500 pro games” is unsupported. The actual DLNS-only recipe fitted on **206** matches and calibrated on **135**, and the paired intervals include zero. The 0.574 versus 0.575 ranked comparison concerns the ranked-only recipes, while the shipped recalibrated model scores 0.5950 there.

    **Smallest fix:** Qualify the test results consistently as exploratory, distinguish automated validation selection from subsequent design decisions, state the actual comparator sizes, and identify the recipe attached to each comparison.

17. **P2 — Missing event collections become observed zero-valued training features.** `src/dlns_live/ml/features.py:146,163–171,206–220`

    Removing `death_details`, `objectives` and `mid_boss` from the synthetic per-match fixture still produces rows with zero kills, six alive, zero objective losses and zero boss claims. The shipped model accepts the resulting row at tier 3 with `missing=()`. Ranked acquisition checks these collections, but the DLNS normalization path does not distinguish unavailable data from explicit empty lists.

    **Smallest fix:** Require the collections when their absence indicates unavailable data, or propagate unknown values and exclude those rows from affected tiers. Add missing-versus-empty tests for both payload shapes.

18. **P2 — Evaluation rows omit the contract's required label provenance.** `src/dlns_live/ml/features.py:240–249`, `src/dlns_live/ml/evaluate.py:104–125`, `src/dlns_live/tools/train_glyph.py:358–390`, `src/dlns_live/tools/eval_minimap.py:236–253`

    Contract §5 requires `label_source` on every label or evaluation row. Neither parquet dataset contains that column. Glyph accuracy rows omit their weak teacher provenance, and minimap output uses a top-level `truth` field instead of row-level provenance. Downstream consumers cannot enforce separation by label source from the rows themselves.

    **Smallest fix:** Attach `label_source="api"` to API-derived rows and `"weak"` to teacher-derived rows. Preserve it through evaluation and assert that each reported metric contains a single provenance.

## Verification

I independently reproduced the shipped tier-3 DLNS test results on 102 matches and 817 rows, including the 1,000-resample match bootstrap. Log loss was 0.48887 [0.43343, 0.55275], Brier 0.16259, ECE 0.03755 and AUC 0.84198. Dataset content hashes matched the shipped manifest, and the ranked and DLNS datasets shared zero match IDs. The observed ranked lobby badges were 111–116, and the disclosed individual-rank distribution matched the downloaded dataset.

I found no additional medium-or-higher issue in the OBS read-only request allowlist, localhost defaults, static routing or team-name rendering.

This review used read-only inspection and targeted Python reproductions. I did not run the full pytest suite, connect to OBS, make network requests or write any files.
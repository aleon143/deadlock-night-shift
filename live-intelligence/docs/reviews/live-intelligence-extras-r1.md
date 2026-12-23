## Review of `87a65e2..306fcd1`

**6 P0, 5 P1 and 4 P2 findings.**

I ran the requested diff and all 39 targeted tests passed. I also replayed the cached scans, checked the archived match payloads and reproduced the failures below with offline scripts. I used the existing virtual environment directly because `uv` attempted to write a cache lock in the read-only sandbox. No files were modified.

## P0 — Silent corruption or information leakage

### 1. Recorded games can receive ratings incorporating their own results

**`src/dlns_live/pipeline.py:41–53,268–272`**

`_match_start()` substitutes the current wall clock whenever the match ID is unknown, the archive is missing or archive parsing fails. This makes subsequent results eligible for the supposedly pre-game rating.

**Evidence.** In the actual `qp0mpcj7qYs` scan, both team names are readable at game clock 6 seconds, but match 109111762 is identified only at 35 seconds. A context-aware model can therefore receive both teams with today's rating cutoff for the intervening predictions.

I reproduced the cutoff changing from `1797702208` to the archived `1791422303` when a synthetic stream acquired match ID 112691800. Earlier predictions have already been stored. Even a genuinely live broadcast joined midway through a game gets a cutoff later than kickoff.

**Smallest fix.** Omit rating context until a trustworthy match start is available. Distinguish live capture from recorded playback explicitly and preserve the original cutoff across rebuilds. Never infer that an archive failure establishes live provenance.

### 2. Mid Boss kills are credited as Rejuvenator claims, including to the wrong faction

**`src/dlns_live/engine/extras.py:67–85`**

The tracker treats `killer_faction` as the claimant. Its faction-independent 90-second deduplication then suppresses the actual claim announcement.

**Evidence.** Archived match 112691800 contains this real counterexample:

```json
{"team_killed": 1, "team_claimed": 0, "destroyed_time_s": 974}
```

I supplied a Sapphire kill-feed entry at 974 and an Amber Rejuvenator banner at 984. The resulting claims were `[("sapphire", 974)]`. Both attribution and timing are wrong. The training extractor deliberately delays attribution by 10 seconds (`ml/features.py:24–27,229–234`).

**Smallest fix.** Track the kill as pending. Credit a claim only from claimant-specific evidence, deduplicate repeated evidence for that claim, and leave attribution unknown when ownership cannot be established. Add a regression using this match's stolen Rejuvenator.

### 3. A previous game's draft survives into subsequent matches

**`src/dlns_live/engine/engine.py:203–206,700–702`; `engine/extras.py:87–88,147–154`**

`_last_draft` is never consumed or cleared. Every match reset copies it back into the tracker. Draft observations are also accepted before replay and identity checks, without a confidence threshold.

**Evidence.** I supplied one pre-game draft followed by games 112691800 and 112714806, with no draft between them. Game two returned:

```python
{
    "amber_team": "cloud9",
    "amber_heroes": [1, 2, 3, 4, 5, 6],
    "amber_bans": [9, 10],
    "sapphire_team": "new-legacy",
}
```

Those heroes and bans belonged to game one, when Amber was New Legacy. A separate probe accepted six identical hero IDs from an in-game draft observation with confidence `0.01`.

**Smallest fix.** Maintain a validated, pending pre-game draft, consume it once when the next match starts and discard it when its association is ambiguous. Reject replay/in-game draft updates, low-confidence readings and invalid lineups.

### 4. A Mid Boss count can become zero without feed coverage

**`src/dlns_live/engine/extras.py:61–81,128–138`**

Any banner advances the feed coverage timestamps, including unrelated banners. A detected Mid Boss entry with an unreadable faction is silently discarded while the count remains complete.

**Evidence.** With `killfeed=None` throughout and only Walker banners, I obtained `amber_mid_boss=0.0`. With continuous feed coverage and a high-confidence Mid Boss entry whose faction was unreadable, both faction counts remained `0.0`.

Neither case establishes that the teams have zero claims.

**Smallest fix.** Advance feed coverage only on an actual feed observation, including an explicitly empty list. Keep unresolved claims separate and return `None` for affected counts until ownership is resolved.

### 5. A side flip erases the history of feed coverage gaps

**`src/dlns_live/engine/engine.py:414–420`; `engine/extras.py:33–36`**

The flip preserves faction-based claims but resets the timestamps and completeness flag that determine whether those claims form a complete count.

**Evidence.** With an unread feed from seconds 180–239 and a screen flip beginning at 280, the count changed from `None` before the flip to `0.0` afterwards. The newly initialized feed started at 296, satisfying the early-coverage threshold despite the earlier gap.

Conversely, flipping after 300 seconds discarded a previously complete count.

**Smallest fix.** Separate screen-dependent tracker reset from match-wide state. Reset hero votes, countdowns and glow readings while preserving claims, feed coverage and completeness. Continue checking elapsed feed gaps through the flip.

### 6. Clock regressions expose future Mid Boss and Rejuvenator state

**`src/dlns_live/engine/extras.py:121–138`**

`mid_boss()` counts all recorded claims regardless of `t`. Both freshness checks accept negative ages. The clock tracker permits small backward movements under its jitter tolerance.

**Evidence.** A claim at 974 followed by a clock reading of 973 produced:

```text
live 974   amber_mid_boss = 1.0
live 973   amber_mid_boss = 1.0
```

The second prediction knows about a claim from its future. Rejuvenator state has the same negative-age problem.

**Smallest fix.** Count only claims with `ct <= t`, require nonnegative observation ages and suppress state derived from later observations when the accepted clock regresses.

## P1 — Realistic incorrect features, events or context

### 7. Real OCR errors produce impossible soul distributions

**`src/dlns_live/engine/engine.py:822–840,885–901`**

Player filters are updated independently before the team-total consistency check. `_soul_distribution()` trusts those filtered player values even when their sum contradicts the trusted team total.

**Evidence.** At video second 937 in `kSoLtekXbKk`, the cached image visibly shows six Amber players with 600 souls each. OCR repeatedly read one `600` as `009`, which became 9000.

The engine emitted:

| Feature | Produced | Expected |
|---|---:|---:|
| `amber_souls` | 3500 | 3500 under D25 |
| `amber_souls_top_share` | 0.7358 | 0.1667 |
| `amber_souls_spread` | 3130.5 | 0 |

The error persisted across subsequent frames. I found the same share error in the second recording.

**Smallest fix.** Cross-check the six accepted player values against a fresh trusted team total before emitting distribution features. Return `None` for inconsistent sets. Add a regression for repeated `009` readings.

### 8. Rejuvenator state becomes fresh again before reconfirmation

**`src/dlns_live/engine/extras.py:54–58,91–93,121–126`**

The timestamp advances on any qualifying vote, even when that vote contradicts the previously confirmed state. `break_run()` retains the confirmed value.

**Evidence.** After confirming the glow, withholding portrait observations for 34 seconds, then supplying consecutive negative readings, the feature sequence was:

```text
None → 1.0 → 1.0 → 0.0
```

The old positive state reappeared precisely when the reader reported its absence. Missing glow readings can also leave an unfinished debounce run intact.

**Smallest fix.** Reset expired glow state and pending runs before processing resumed readings. Refresh a confirmed state's timestamp only with supporting observations, and require fresh confirmation after a gap.

### 9. Voiding a Mid Boss event does not remove it from the feature

**`src/dlns_live/engine/engine.py:798–811,959`; `engine/extras.py:84,138`**

The tracker records a claim before `_emit()` applies event corrections. The feature counts the independent tracker list, including voided events.

**Evidence.** I replayed a synthetic match with a `void_event` correction targeting its Mid Boss event. The event had status `voided`, while `sapphire_mid_boss` remained `1.0`.

The death path already handles this distinction at `engine.py:599–600`.

**Smallest fix.** Derive the count from non-voided confirmed events, or commit tracker claims only after applying corrections. Keep deduplication evidence separate from countable events.

### 10. Conflicting team identities reach context-aware models

**`src/dlns_live/engine/engine.py:877–883`; `src/dlns_live/pipeline.py:217–232,268–272`**

`Engine.context()` passes team IDs even when the engine explicitly marks their attribution as conflicting. Prediction and persistence happen before the health check.

**Evidence.** For registered game 112691800, swapping the recognized team names produced:

```text
side_status = conflict
amber_team = cloud9
sapphire_team = new-legacy
features available = True
```

The registry says the opposite. The overlay suppresses the probability, but the model still receives disputed team identities and the database stores its prediction.

**Smallest fix.** Withhold team context when attribution conflicts, including duplicate team identities. If faction mapping itself is disputed, withhold prediction until resolved.

### 11. Death time reports zero immediately after lost coverage

**`src/dlns_live/engine/engine.py:532–537,921,960–964`; `engine/extras.py:106–119`**

After a coverage break, the death debouncer retains its old confirmed state. One fresh portrait reading restores slot freshness before the new state has been confirmed.

**Evidence.** I processed 30 seconds with everyone alive, skipped 20 seconds, then resumed with one visibly dead Amber player and no countdown. The first two resumed ticks produced:

```text
amber_alive = 6.0   amber_dead_s = 0.0
amber_alive = 5.0   amber_dead_s = None
```

The first zero asserts that nobody is dead using pre-gap state.

**Smallest fix.** Require each slot's post-gap state to be reconfirmed before using it for `dead_s`. Clear stale countdown observations at the break and return `None` during reconfirmation.

## P2 — Evaluation, evidence and test coverage

### 12. Snapshot matching permits future frames and hides the actual alignment

**`src/dlns_live/eval/model_on_video.py:47–65,68–90`**

The nearest-frame search accepts `ts+1` and `ts+2`. The exported row records only the API timestamp. A usable earlier frame can also be overlooked when a closer tick has no features.

**Evidence.** Supplying only a usable tick at 181 seconds to the comparison produced a prediction recorded against the 180-second API snapshot. A death or objective in that intervening second would enter the comparison early.

All 28 published comparisons happened to match exactly when I replayed the scans, so this defect did not change those reported numbers.

**Smallest fix.** Search usable ticks at `ts`, `ts-1`, `ts-2` only. Export the selected game time, video time and offset, and test future-only and missing-feature cases.

### 13. The comparison conflates measurement error with switching model tiers

**`src/dlns_live/eval/model_on_video.py:67,81`; `docs/reports/model-on-video.md:3–5,19–25`**

Every API prediction uses tier 3. Video predictions use separately fitted tier 1 or tier 2 models. The result measures the combined effect of missing features, model fallback and measurement errors.

I reran the comparison with `max_tier=vid.tier` on the API prediction.

| Match | Published median difference | Same-tier median difference |
|---|---:|---:|
| 112691800 | 0.0144 | 0.0091 |
| 112714806 | 0.0231 | 0.0171 |
| 109111762 | 0.0046 | 0.0032 |
| 109130915 | 0.0199 | 0.0146 |

**Smallest fix.** Retain the existing end-to-end comparison and add a same-tier API baseline. Describe the two measurements separately.

### 14. D25 overstates the rounding evidence and misses raw player precision

**`src/dlns_live/engine/engine.py:45–49,885–898`; `docs/decisions.md:32`; `docs/reports/model-on-video.md:9–10,21–34`**

I reproduced the reported 49-reading median absolute errors of **602, 227 and 418**. The evidence has several limitations:

- Five of the 49 API totals were outside the asserted `[shown, shown+1000)` interval. The largest discrepancy was 2183 souls.
- None of those 49 readings was below 10k.
- The cached broadcasts show whole-thousand **team** totals even below 10k. At video second 970, the team total is `4k`, while individual boxes show exact values including `740`, `735` and `652`. The player calculation incorrectly adds 50 to these exact sub-1000 readings. The footage supports hundred-soul precision for decimal player boxes, not a blanket switch to a +50 team offset below 10k.
- The supposedly held-out recording contributed to the pooled offset selection. D22 also explicitly says the identity rule was fitted on all five scans.
- In the full replay of 109130915, Amber remained on the left. Kill coverage became incomplete at the first trusted clock reading of 24 seconds, not because of the reported side flip.

**Smallest fix.** Use actual display precision for player midpoints, including no adjustment for raw values below 1000. Retain the team offset as an empirically measured estimate for the observed layout. Document the sample range, exceptions, tuning overlap and correct reason for the tier fallback.

### 15. The recorded-game start-time test never tests a recorded game

**`tests/test_extras.py:104–108`**

Both assertions exercise the fallback path, passing whenever the returned timestamp exceeds a historical constant. An implementation returning `time.time()` unconditionally would pass.

**Smallest fix.** Mock an archived payload with a fixed start timestamp and assert exact equality. Add a context-aware prediction spy covering late identity, missing archive, replay reconstruction and the absence of an unsafe rating cutoff.

---

**Verdict — Request changes. The current implementation can leak later results into ratings, attribute claims and drafts to the wrong faction or match, and silently convert missing evidence into model inputs.**
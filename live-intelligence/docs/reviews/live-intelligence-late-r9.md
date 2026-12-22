# Review of `a8344e5`

**5 P1 and 6 P2 findings.** Both guards improve the targeted recordings, but the new paths can transfer a result between games, invent confirmed events, and permanently lose coverage.

I reviewed only this commit and its interactions with the requested callers. No files were modified.

All paths below are relative to `live-intelligence/`. Synthetic sequences use 1 fps unless specified. For brevity, **U** means the unregistered `112691900` and **R** means the registered `112691800`.

## P1 — High

### 1. A completed game can be renamed onto another game

**New.** `src/dlns_live/engine/engine.py:580–591`, `src/dlns_live/db/store.py:218–226`

Reproduced through `Pipeline` with an in-memory SQLite database and the real registry.

1. Follow U for eight frames at game seconds 1690–1697.
2. Read two agreeing scoreboards naming U and declaring sapphire the winner.
3. After a HUD break, show R at game seconds 0–2.

The engine renames the completed match to R, retaining its winner. The database then contains:

| Evidence | Match ID |
|---|---:|
| Match row | 112691800 |
| `match_end` event key | 112691800 |
| Scoreboard inside that event | 112691900 |
| Broadcast outcome | 112691900 |

Continuing R's clock eventually puts R in `finished_ids` and holds it as a replay. The new game cannot be followed.

The existing protection at lines 564–572 covers only unnamed games.

**Smallest fix:** Prevent automatic renaming across an accepted result with a different scoreboard ID. Start a separate match when the new identity is confirmed. Add a pipeline regression covering the outcome, event evidence and subsequent clock reset.

### 2. A real cut permanently commits events at the wrong time

**New.** `src/dlns_live/engine/clock.py:190–202`, `src/dlns_live/engine/engine.py:1492–1535`, `src/dlns_live/engine/structures.py:94–100`

Feed game seconds 0–39, then cut directly to 100 and continue normally. Show a dead left portrait throughout seconds 100–124.

| Video second | Actual game clock | Accepted clock | Result |
|---:|---:|---:|---|
| 44 | 104 | 44 | Coverage complete |
| 45 | 105 | 45 | Confirmed death dated 44 |
| 115 | 175 | 175 | Forward jump finally accepted |

The death remains **confirmed at 44** after the jump. The parent instead recorded an uncertain death at 104.

I also reproduced a permanent objective failure using a synthetic structure tracker. Cut from 59 to 180, then report a guardian destruction at actual second 184. The engine dates it at 64, declares the geometry impossible and disables structure tracking for the remainder of the match.

D48 documents temporary clock error. These consequences survive the hold indefinitely.

**Smallest fix:** Expose the held-clock condition to consumers. Defer irreversible event confirmation and permanent geometry rejection until the candidate resolves, or retain enough evidence to correct those decisions when the jump is accepted.

### 3. A pause can turn a genuine misread into a forward jump

**New guard failure.** `src/dlns_live/engine/clock.py:110–124,190–204`

Start at `5:48, 5:49, 5:50`. Read `6:51` five times while the real clock pauses at `5:51`.

The fifth reading produces `forward_jump` to `6:51`. Correct readings `5:51, 5:52, 5:53` then enter replay.

A second reproduction starts a successful hold with `6:51…6:55`, followed by three unreadable frames and another `6:55`. The latter immediately jumps to 415 instead of retaining 355.

`_slip_of` considers a frozen clock only when `_frozen_since` is already set. A pause beginning during pending or unreadable frames cannot establish that state.

**Smallest fix:** Include plausible paused positions using the candidate's observed progression, including a pause beginning during confirmation. Test both sequences and preserve the distinction between an advancing candidate and a frozen one.

### 4. Two registered neighbours can permanently select the wrong match

**New.** `src/dlns_live/engine/engine.py:434–448,455–472,518–532`

The actual registry contains both `85617616` and `85617626`. `85617636` is unregistered and is one edit from either.

Feed:

```text
85617616, 85617626, 85617616, 85617626,
85617636, 85617636, 85617636,
85617626 × 16
```

At frame seven, both registered candidates have five supporting votes out of seven. The engine selects `85617616` according to set iteration order.

All sixteen subsequent exact readings of `85617626` are discarded as misreads of the selected game. The engine remains on `85617616`. The parent correctly settles on `85617626`.

**Smallest fix:** Require an unambiguous registered winner before transferring votes. Exclude shared ambiguous votes or defer tied decisions. Allow sustained exact readings of another registered game to challenge a previous inferred identification.

### 5. Renaming during a rerun invalidates its own rerun evidence

**New.** `src/dlns_live/engine/engine.py:587–591,1411–1447`

Reproduced with this sequence:

- Follow U at game seconds 1000–1007.
- Restart the clock at zero, showing U for five frames.
- Show R for the next 100 frames, triggering the rename.
- Continue the restarted clock without readable IDs through second 162. Show a dead portrait from second 155.

The candidate evidence retains `{U, R}` while the current identity becomes R. At second 150 the equality check against `{R}` fails. The engine opens an unnamed game, finishes R, and emits a **confirmed death at 155 from the rerun**.

The parent keeps the sequence in replay.

**Smallest fix:** When a same-game rename is accepted, reconcile the old identity in the relevant candidate evidence, preserving genuinely conflicting IDs and D46a's track boundaries. Add a regression with unreadable IDs after the rename.

## P2 — Medium

### 6. The documented 75-second upper bound can be exceeded indefinitely

**New.** `src/dlns_live/engine/clock.py:167–173,190–204`, `docs/decisions.md:67`

Feed seconds 0–39, cut forward 60 seconds, and continue with one isolated incorrect reading of `903` at video seconds 100, 160 and 220.

At video second 180 the actual clock is 240. The engine still reports 180 with complete kill coverage. No discontinuity occurs through video second 239.

Each isolated outlier restarts `_cand_first_v`, renewing the hold.

**Smallest fix:** Preserve the original hold deadline separately from the short-lived candidate confirmation count when the same offset resumes. Expire it according to elapsed video time.

### 7. A manual ID correction can retroactively merge separate games

**New.** `src/dlns_live/engine/engine.py:425–428,580–591`

Follow U for video seconds 0–9 at game seconds 40–49. At video second 10 start `112691901` at clock zero, with a `set_match_id` correction covering video seconds 10–30.

The correction returns `known=True` even though `112691901` is unregistered. The rename branch consequently rewrites the preceding game's identity, retains its original start time of zero, and treats the corrected game's clock as replay.

The parent starts a separate match at video second 10.

**Smallest fix:** Distinguish a forced identity from registry-backed misread evidence. Preserve explicit correction boundaries unless a correction specifically requests a same-game rename.

### 8. A genuine unregistered game can be locked to contradictory registry evidence

**New.** `src/dlns_live/engine/engine.py:434–448,518–532,580–591`

Feed U ten times, R twice, then U sixty times. Use the opposite team mapping from R's registry entry throughout.

The engine selects R with reported identity support of 100%, retains R's series, reports a side conflict, and ignores every subsequent U reading. `identity_settled` remains false. The parent continues following U.

The live pipeline consequently keeps requesting static OCR while the health check suppresses probability publication.

Two exact R reads are sufficient to override substantial evidence for a genuine unregistered match, even when the teams contradict R.

**Smallest fix:** Reject or defer inferred renames when established team evidence contradicts the proposed registered game. Keep sufficient subsequent evidence to reconsider that inference.

### 9. Vote pooling depends on which raw ID leads

**New.** `src/dlns_live/engine/engine.py:429–452`

Two verified failures:

- Repeat `[R, U, 112691901, R, 112691902]` ten times. Every unregistered reading fits R, and R has five exact votes in the final window. The match remains unnamed because R itself leads, bypassing `_registered_near`.
- Repeat `[R] + [U] × 11` three times. A single registered reading in each window prevents U from satisfying its otherwise valid 11-of-12 confirmation. The parent confirms U.

The first case contradicts D48's claim that compatible misreads count towards the registered ID. The second lets one registered read veto identification indefinitely.

**Smallest fix:** Compute eligible pooled candidates before selecting the winner, independently of the raw leader. If no registered candidate passes its own-read threshold, retain the ordinary unregistered confirmation path.

### 10. Renaming can leave identity unsettled or held indefinitely

**New interaction with older hold logic.** `src/dlns_live/engine/engine.py:394–416,518–542,587–591`

Feed U for 40 frames, then R twice. The rename succeeds, but the raw vote leader remains U. Subsequent U readings are ignored, so `identity_settled` stays false.

Now insert one unrelated full ID, `123456789`, followed by U for 25 frames. The engine remains pending with its clock frozen at 41. The parent resumes normally. A HUD break followed exclusively by U also leaves the renamed game held indefinitely.

The alias that established the new identity cannot subsequently support or resume it.

**Smallest fix:** Reconcile votes and the accepted alias on rename. Use consistent identity semantics for confirmation, settlement and hold recovery, while retaining D39's stronger protection against finished games.

### 11. Stored team attribution and published history diverge after a rename

**New interaction with older persistence and publication logic.** `src/dlns_live/engine/engine.py:587–591,668–706`, `src/dlns_live/db/store.py:218–226`, `src/dlns_live/serve/bus.py:203–209`

Using an in-memory pipeline, follow U, record a left-side death at second 40, and rename to R with a `set_sides` correction for R that reverses the teams.

The resulting match row assigns sapphire to `new-legacy`. Its existing death still credits `cloud9`. Historical snapshots also retain the previous assignments under the new match key.

Separately, with a synthetic prediction model, the bus history drops from 41 points to one on the same-game rename. The stored predictions survive.

**Smallest fix:** Reconcile faction-based event attribution when the canonical identity applies a side correction. Propagate a same-match rename to the publication layer so it preserves the existing probability history.

## Tests and documentation

**111 tests passed**, including all 43 tests in the three requested files and the existing ID, engine-review and late-review regressions.

Two coverage weaknesses deserve attention:

- `tests/test_digit_guards.py:87–94` inspects `t.match.match_id` after processing the whole stream. Those ticks share a mutable match object. A transient wrong ID subsequently renamed in place can escape the assertion. Check `t.state["match_id"]` at each tick.
- The new tests cover uninterrupted holds and straightforward renames. They do not exercise interrupted deadlines, reconstructed event times, competing registered neighbours, completed matches, correction boundaries, or persistence and publication across a rename.

I independently reproduced the principal 720p report results using the cached scans, archived API data and v5 model.

| Measurement | Verified |
|---|---|
| Finals with registry | Correct ID at video second 370, about five minutes later than the equivalent 1080p segment |
| Week 57 coverage | Previously lost at 417, now lost at 1398 |
| Week 57 tier 3 | 6 of 7 snapshots |
| Week 57 probability gap | 1.41 points median, 7.64 maximum |
| Week 57 kills | 44 of 54, one extra |
| Week 52 tier 3 and kills | 8 of 8, 39 of 47 |

I also compared the commit against its parent across the cached 1080p engine replays, with and without the registry. I found no differences in the compared tick states, features, clock decisions, emitted events, holds or identity settlement.

Ordinary digit rollover, the uninterrupted 15- and 75-second expirations, replay return tracking, and held-frame exclusion from `on_candidate` behaved as expected in the sequences tested. At 0.4 fps, the first four pending readings already cause a 12.5-second coverage gap. That follows the older coverage rule and limits the guard's benefit at low sampling rates.

I did not recapture footage, operate OBS, or independently verify every reader-level measurement. The synthetic failures establish engine behaviour, not their frequency in production broadcasts.

**Verdict: do not sign off.**
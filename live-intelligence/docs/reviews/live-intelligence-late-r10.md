# Re-review of `1bed54f` — D48 and D48a

**Do not sign off.** The redesign fixes most of round 9, and the reported improvements on the cached recordings hold. But the original manual-correction failure still reproduces, and I found new paths that confirm deaths from replays, finish an ongoing game, or suppress coverage for an entire game.

I reviewed the requested net diff against `17afb11` (`a8344e5~1`) and the redesign in `1bed54f`. All paths below are relative to `live-intelligence/`. No files were modified.

Synthetic sequences run at 1 fps unless specified. The following IDs recur throughout the report.

| Symbol | Match ID | Registry |
|---|---:|---|
| U | 112691900 | Unregistered |
| R | 112691800 | Registered, finals game 1 |
| V | 112691801 | Unregistered |
| B | 112714806 | Registered, finals game 2 |

## Part 1. Round 9 verdicts

I reran the original sequences against the baseline, D48 and D48a, including the original sequence lengths where the new regression tests use different ones.

| # | Previous severity | Verdict | Measured result on `1bed54f` |
|---|---|---|---|
| 1 | P1 | **Partly** | Eight U frames, two scoreboards declaring sapphire, then R. The completed game stays under `src#u1`, its event retains U, and R starts separately and reaches game second 167. However, the database contains **zero broadcast outcomes**. A subsequent HUD break also leaves R pending indefinitely. |
| 2 | P1 | **Resolved** | The cut from 39 to 100 leaves video seconds 44–45 pending without a clock. No death is recorded. The jump is accepted at video 115, game 175. The guardian destruction at actual 184 never reaches the tracker during the hold, and geometry remains enabled. |
| 3 | P1 | **Resolved** | Five frozen readings of 411 produce no jump. Correct readings 351–353 are live. After five advancing misreads and three unreadable frames, 415 remains pending. |
| 4 | P1 | **Resolved** | With the original two registered neighbours and shared misread, frame seven is unnamed. `85617626` wins on frame 13 and remains selected, as in the baseline. |
| 5 | P1 | **Resolved** | The original eight-frame prefix ends with U in `finished_ids`, the restarted track in replay and zero deaths through second 162. The five-frame variant also passes. |
| 6 | P2 | **Resolved** | Strays at video 100, 160 and 220 no longer renew the deadline. The jump occurs at 115 and the accepted clock at video 180 is 240. The unconditional upper-bound claim still needs qualification below. |
| 7 | P2 | **Not resolved** | With the original ten U frames, the correction at video 10 attaches `112691901` to the **same match object**, retaining start time zero. At video 30 it is still replay, with the last accepted clock at 49. The baseline starts the corrected match at video 10. |
| 8 | P2 | **Resolved** | The original swapped-team sequence ends on U, `unverified`, with identity settled. R never appears. Earlier pooling can still bypass this protection. |
| 9 | P2 | **Resolved** | The first original sequence selects R on frame four. The second selects U on frame 12. Both settle. |
| 10 | P2 | **Resolved** | Forty U reads followed by two R reads leave U settled. After the unrelated ID, U resumes through clock 67. After a break it resumes through 124. |
| 11 | P2 | **Resolved for the original rename** | U remains U. The stored sapphire team and death credit both remain `cloud9`. With the original 41-point D48 history reproduction, D48a's history grows from 34 to 35 instead of dropping to one. The unnamed-game variant still reproduces, detailed below. |

**Nine resolved, one partly resolved, one not resolved**, counting #11 against its original named-game reproduction.

The review log correctly says that the new round-9 regression tests fail against D48. I independently checked all 13 parameterized cases. However, `tests/test_digit_guards.py:156–161,173–180` substitutes 14 initial readings for the original eight and ten, and the first test omits the scoreboard and clock restart altogether. Those changes conceal the remaining failures.

## Part 2. New and remaining findings

### P1 — 1. Delayed identification merges separate games and can finish the new game as a rerun

**New regression, including unresolved round 9 #7.** `src/dlns_live/engine/engine.py:443–449,595–601,1447–1455`

The full-window rule keeps U unnamed during the interval in which the previous implementation had already established its identity.

Two reproductions:

| Sequence | Before D48 | D48a |
|---|---|---|
| U at game 40–49, correction to `112691901` starting video 10 at clock zero | Separate match starting at 10, live at 20 by video 30 | Same object starting at zero, replay, last clock 49 |
| Eight U frames at game 1000–1007, HUD break, then B at game 0–179 | B starts at video 62, 176 trusted frames | B attached to the old match starting at zero, **zero trusted frames**, B added to `finished_ids` |

The second reproduction needs no correction or ambiguous registered neighbour. The new game's exact ID becomes evidence that its own restart is a rerun.

**Broadcast likelihood:** Realistic with a short preceding segment or sparse successful ID reads. The observed 720p identity errors make that combination credible.

**Smallest fix:** Preserve the provisional identity and segment boundary separately from permission to publish the ID. A correction beginning a different game, or a different confirmed ID following a break and restarted clock, must not retrospectively name the preceding segment. Restore both original-length regressions.

### P1 — 2. A replay inside a held forward cut can permanently finish the live game

**New.** `src/dlns_live/engine/clock.py:139–159,175–196`, `src/dlns_live/engine/engine.py:1447–1455`

Use R throughout, with no explicit replay banner.

| Video seconds | Clock shown |
|---|---|
| 0–39 | 0–39 |
| 40–49 | 100–109 |
| 50–55 | 20–25 |
| 56 onward | Video time + 60 |

The initial cut starts a hold. Three backward readings establish replay. When the broadcast returns to the cut-forward track, `_main` still describes the original clock. The returning track cannot satisfy the old live-return test. Once it continues as the replay candidate, the forward-hold logic is bypassed.

**Observed:** At video 206 the clock tracker accepts a reset. The engine puts R in `finished_ids`. At video 299 it is still replay with no clock.

**Before D48:** The jump is accepted at 44. Live play resumes at 56, and video 299 reports game 359.

**Broadcast likelihood:** Realistic in an edited recording containing an unmarked highlight. The explicit scene-banner path avoids it.

**Smallest fix:** Retain the pending forward track and its original deadline across a separate backward replay. Recognize a return to that track before treating it as a restarted game.

### P1 — 3. The old clock can admit a highlight as live during a hold

**New.** `src/dlns_live/engine/clock.py:139–160,185–194`, `src/dlns_live/engine/engine.py:1504–1545`

The opposite branch of the preceding problem also fails.

1. Show game seconds 0–39.
2. Cut forward to 100–106.
3. At video 47–55 show a highlight at game 42–50, with a dead left portrait from video 48.
4. Return to the forward track.

**Observed:** The highlight fits the old live-clock envelope. Video 47 accepts game 42. A **confirmed death at game 43** is recorded from the highlight. The subsequent forward jump does not undo it.

**Before D48:** The highlight enters replay and records no death.

I also reproduced a paused cut. After 0–39, hold the shown clock at 50 with a dead portrait. At video 49 the old clock catches up sufficiently to accept 50 without a discontinuity. Coverage remains complete and the death is confirmed. The baseline accepts a forward jump at 44, breaks coverage and records an uncertain death.

**Broadcast likelihood:** The highlight case is realistic in edited footage. The paused-cut case requires more specific timing.

**Smallest fix:** Once a forward candidate has enough supporting frames, distinguish a genuine return to the old track from a backward cut into its expanding acceptance envelope. Preserve uncertainty when the two tracks cannot be distinguished. A continuing held candidate must not silently become an ordinary live reading merely because elapsed video time caught up.

### P1 — 4. Recomputing the pool forgets accepted aliases and restores the rerun death bug

**New.** `src/dlns_live/engine/engine.py:483–494,551–554,1443–1455`

Feed these IDs at game seconds starting from 1000:

```text
U × 5, V × 5, R × 2, R × 5
```

After the first 12 readings, the engine selects R and records both aliases. Five more R readings remove U from the rolling window. The next successful pool replaces `_aliases` with `{V: R}`.

Restart the clock at zero. Show U for 100 frames, then unreadable IDs. Show a dead portrait from game second 155.

**Observed:** The rerun opens an unnamed match and records a **confirmed death at 155**.

**Before D48:** U was followed, the restart remains replay and no death is recorded.

A simpler variant inserts one unrelated ID after the initial sequence and then U for 100 frames. D48a remains pending at clock 1016. The baseline resumes through 1117. A HUD break produces the same failure.

**Broadcast likelihood:** Multiple consistent digit variants are realistic. The exact replay sequence is less common.

**Smallest fix:** Make the aliases that established an identity stable for that match. Commit them when identification succeeds, retain them across subsequent pools and HUD breaks, and clear them at an actual match boundary. Keep the D39 finished-game checks ahead of alias acceptance.

### P1 — 5. The full-window requirement can blank an entire following game

**New.** `src/dlns_live/engine/engine.py:443–449,511–535,565–571,1410–1417`

Follow B, take a HUD break, then show an unregistered U game lasting 1,800 seconds. Make U readable on the first eight frames and unreadable thereafter.

| Measurement | Before D48 | D48a |
|---|---:|---:|
| Trusted frames in the following game | 1,794 | **0** |
| Last accepted clock | 1799 | 9 |
| Identity | U | B, pending |

The first differing ID converts the break hold into a hold without a timeout. Eight unanimous readings cannot pass the new 12-read rule. Repeating eight readable frames after each HUD interruption longer than 20 seconds also leaves the entire game blank because each interruption resets the votes.

The cost appears even with perfect subsequent ID readings. Starting U at game second 20 after B, the baseline first trusts 26 and retains complete kill coverage under D38. D48a first trusts 33 and loses that coverage permanently.

**Broadcast likelihood:** Sparse identification is realistic with cropped or obscured IDs. The uninterrupted 1,800-second example illustrates the absence of a recovery path.

**Smallest fix:** Decouple starting a provisional new game from publishing its unregistered ID. After sufficient evidence of a different game, release the previous game's hold and track the new clock provisionally while the ID window fills.

### P1 — 6. Pooling can permanently select the wrong registered neighbour before ambiguity becomes visible

**New variant of round 9 #4.** `src/dlns_live/engine/engine.py:473–494,551–554`

The real registry contains both `85617616` and `85617626`. The shared misread `85617636` is unregistered.

Feed:

```text
85617616 × 2, 85617636, 85617626 × 120
```

**Observed:** D48a selects `85617616` on frame three. All 120 exact readings of `85617626` are ignored as misreads. Identity remains unsettled.

**Before D48:** It selects `85617626` and settles.

The original simultaneous-ambiguity test passes. The new problem occurs when the second registered candidate first appears immediately after the pool commits.

**Broadcast likelihood:** The exact neighbouring IDs are real. Consecutive OCR errors producing another registered ID are unusual, although repeated full-confidence digit errors are documented.

**Smallest fix:** Keep inferred identifications challengeable by sustained exact readings of another registered ID. Alternatively, exclude shared aliases using registry-wide neighbour information before making an irreversible pooled identification.

### P1 — 7. Team contradictions are checked too late or skipped entirely

**New variant of round 9 #8.** `src/dlns_live/engine/engine.py:491–505,624–650,1407–1417,1473`, `src/dlns_live/pipeline.py:416–441`

Show the opposite team mapping from R throughout.

| Sequence | Before D48 | D48a |
|---|---|---|
| `U, R, R, U × 60` | U, live, 61 published probabilities | R, conflict, one published probability |
| Previous B game, break, `U × 10, R × 2, U × 60` | U, live, 66 published probabilities | R, conflict, one published probability |

The first sequence commits before the team-name evidence is available. The second bypasses `_teams_contradict` because the previous match is already named, and the held frames do not collect the new game's team evidence.

I reproduced both failures with just one recognizable contradictory team. A single agreeing team works. An intentionally reversed registry row produces the same timing dependency.

There is also a missing-data issue. A registry row with a null team is treated as contradicting a recognizable screen team, even though the registry supplies no comparison. Both real `856176xx` rows above have null teams.

**Broadcast likelihood:** Realistic when recognition is initially noisy, teams are swapped between games, or registry metadata is incomplete.

**Smallest fix:** Collect candidate-game team evidence independently of the outgoing match. Delay irreversible pooled identification until available contradictory evidence has been considered. Compare only populated registry team fields. Allow a newly established conflict to invalidate a provisional inference.

### P2 — 8. An accepted scoreboard can lose its persisted outcome

**New interaction with older unnamed-game handling.** `src/dlns_live/engine/engine.py:443–449,1297–1359`, `src/dlns_live/pipeline.py:284–289`

This is the remaining result-storage failure from round 9 #1.

Eight U frames and two agreeing scoreboards produce a confirmed `match_end` event under `src#u1`. Its scoreboard evidence names U and declares sapphire. The following R game starts separately.

**Observed:** `SELECT * FROM outcomes` returns no rows.

**Before D48:** It returns `(112691900, sapphire, 1698, broadcast)`.

The pipeline requires `m.match_id` even when the accepted scoreboard has supplied its own ID. The new vote requirement makes this older omission reachable for a previously identified game.

**Broadcast likelihood:** Realistic for a late join near a result.

**Smallest fix:** Persist an accepted, confirmed scoreboard outcome under its validated scoreboard ID when the tracked game remains unnamed. Preserve the existing void and duplicate-scoreboard protections.

### P2 — 9. Pooled identification leaves the live pipeline requesting OCR on every frame

**New.** `src/dlns_live/engine/engine.py:399–420,493,551–554`, `src/dlns_live/pipeline.py:211–217`

Feed U ten times, R twice, then V for 600 frames. V fits R but was absent from the naming pool.

The inferred match is R, while the raw vote leader remains U with 10 of 12 votes. V is ignored and cannot change that leader.

| Next 600 frames, `static_every=10` | Before D48 | D48a |
|---|---:|---:|
| Static OCR requests | 60 | **600** |
| Identity settled | Yes | No |
| Registry-game queries over 100 frames | 200 | 500 |

Even with continued U, which is an accepted alias, D48a requests 65 static reads over those 600 frames while the raw vote majority catches up.

**Broadcast likelihood:** Realistic. The 720p finals recording contains several recurring variants. On that cached scan the correct ID first appears at video 370 but settlement comes at 410.

**Smallest fix:** Canonicalize the accepted pool's votes and last-read evidence when identification commits, or calculate settlement using the same accepted pool that established identity. Preserve the rule that a newly appearing variant supplies no independent exact-ID evidence.

### P2 — 10. The stated 75-second blanking limit is not an upper bound

**New cost, with an older confirmation-rule interaction.** `src/dlns_live/engine/clock.py:162–168,185–196`

Start at 0–39 and cut forward 60 seconds as in round 9 #6.

| Outliers | First accepted clock after the cut | Blank duration |
|---|---:|---:|
| None | Video 115 | 75 s |
| 903 at video 114 | Video 119 | 79 s |
| 903 at 114, 118, 122, 126 | Video 131 | 91 s |
| 903 every fourth frame from video 50 | None through video 239 | At least 200 s |

**Before D48:** All four sequences accept the jump at video 44.

`_slip_since` does preserve its original deadline. The additional delay occurs because the already-supported track loses its confirmation count when a stray reading replaces the candidate. The older five-frame rule then has to be satisfied again.

**Broadcast likelihood:** One stray near expiry is realistic. The indefinite example needs sustained corruption at a particular frequency.

**Smallest fix:** Preserve accumulated confirmation for the held track across isolated outliers, independently of the latest candidate. Document the remaining sampling and confirmation conditions on the deadline.

### P2 — 11. Pending clock frames still supply identity and side evidence

**New documentation and interaction gap.** `src/dlns_live/engine/clock.py:9–13`, `src/dlns_live/engine/engine.py:1407–1420,1472–1492`

D48a says nothing on pending frames is evidence. The engine reads identity before deciding the clock and updates sides before returning for an absent accepted clock.

I supplied eight U readings at video 32–39, then a held forward clock from 40–47. The only two R readings occurred at video 44–45.

**Observed:** R becomes the published identity at video 45, while the clock is pending. It survives the return to the original clock.

**Before D48:** The game stays U.

In another sequence, six normal frames followed by eight held frames with reversed bar colours changed the accepted amber mapping from left to right and permanently broke kill coverage. The baseline also admitted those colours, but did so after accepting a forward jump.

**Broadcast likelihood:** Correlated recognition errors are realistic on degraded frames. A sustained complete colour reversal is more contrived.

**Smallest fix:** Prevent held-clock frames from committing identity or side changes, or buffer that evidence until the track resolves. Clarify the decision record if some static evidence is intentionally allowed.

### P2 — 12. A leading zero creates a false registered neighbour

**New.** `src/dlns_live/engine/engine.py:452–464`

The real registry contains `85617616`. The unregistered nine-digit ID `185617616` has no registered nine-digit ID one substitution away.

Nevertheless, `_registered_neighbour(185617616)` returns true. Replacing the leading digit with zero creates `"085617616"`, which `int()` shortens to `85617616`.

**Observed:** Ten unanimous readings leave the game unnamed.

**Before D48:** It is named on reading five.

**Broadcast likelihood:** Limited. It requires a specific relationship between IDs of different lengths.

**Smallest fix:** Skip zero at position zero when enumerating substitution neighbours.

## Older behavior exposed by the redesign

### P2 — 13. Naming a provisional game still splits historical attribution and resets probability history

**Older mechanism, newly reachable for this sequence.** `src/dlns_live/engine/engine.py:595–601,678–698`, `src/dlns_live/pipeline.py:393–396`, `src/dlns_live/serve/bus.py:203–209`

I checked the path deferred to the backlog because the new full-window rule exercises it directly.

Run game seconds 0–43. Make IDs unreadable until second 32, show U through 41, then R twice. Record a left-side death at 40 and supply a `set_sides` correction reversing R's teams.

**Observed:**

- The match becomes R at 43, with sapphire assigned to `new-legacy`.
- The existing death still credits `cloud9`.
- The snapshot at 41 is stored under R with sapphire assigned to `cloud9`.
- Bus history falls from **41 points to one**, while 42 predictions remain stored.

**Before D48:** U is confirmed earlier. The match, death and snapshot all retain `cloud9`, and history grows from seven to eight.

The named-game rename was removed successfully. The older provisional-key transition produces the same externally visible inconsistency when the new guard delays naming.

**Broadcast likelihood:** Late identity confirmation is realistic and occurs in the 720p finals scan. The attribution example also requires a side correction.

**Smallest fix:** Reconcile faction-derived team attribution when the provisional identity acquires a correction. Give the bus a stable match-instance identity across provisional-to-confirmed key changes.

## Verification of D48a's claims and costs

### Cached recordings

I replayed the cached observations against both revisions with in-memory registry data loaded from the real registry, and separately without a registry.

| Claim | Independent result |
|---|---|
| Seven 1080p scans unchanged | **Verified.** Zero differences across 40,712 observation frames per registry configuration, plus final ticks. |
| 720p finals identified correctly | **Verified.** R at video 370, game time 322. The equivalent 1080p segment identifies R 70 seconds into the segment. |
| Week 57 coverage | **Verified.** First loss moves from game 417 to 1398. |
| Week 57 tier | **Verified.** Tier 3 on six of seven snapshots, tier 1 on one. |
| Week 57 probability gap | **Verified.** Median 1.41 points, maximum 7.64. |
| Week 57 kills | **Verified.** 44 of 54, one extra, unchanged. |
| Week 52 tier and kills | **Verified.** Tier 3 on eight of eight, 39 of 47 kills, two extras, unchanged. |

The 1080p comparison covered published tick state, features, clock decisions, phase, emitted events, match transitions, holds and identity settlement. I also checked the earlier week-57 scan and the equivalent finals segment. The 720p probability results used the archived API data, cached minimap crops and v5 model.

### Clock limits and coverage

The clean, uninterrupted deadline behaves as intended at ordinary sampling rates.

| Sampling rate | Seconds-tens hold | Minutes hold |
|---:|---:|---:|
| 0.25 fps | 16 s | 76 s |
| 0.4 fps | 15 s | 75 s |
| 0.5 fps | 16 s | 76 s |
| 1 fps | 15 s | 75 s |
| 2 fps | 15 s | 75 s |
| 5 fps | 15 s | 75 s |

The 16- and 76-second results are the first available samples after expiry. The larger overruns in finding 10 have a separate cause.

Additional checks:

- Explicit reset, accepted live return and accepted clock reset all clear `_slip_since` and `_slip_until`.
- One or two backward outliers preserve the initial deadline. Three can establish the replay failure in finding 2.
- Unreadable frames preserve the candidate and consume elapsed hold time.
- Changing from a minute slip to an incompatible multi-digit forward track permits the ordinary five-frame jump.
- The deadline belongs to the first slip since the last accepted clock. A different later slip can inherit an already-expired deadline. I reproduced that behavior after 20 unreadable frames. The baseline also accepts the resulting jump.
- The documented 12-second coverage cost refers to the interval **between trusted frames**. At 1 fps, ten consecutive misread samples preserve coverage, while eleven already lose it because the returning frame is 12 seconds after the last trusted one. At 0.5 fps, ten seconds of misread samples suffice. The D38 early-game exemption still applies.

### Identity and cache checks

- Two exact registered reads plus one compatible reading pass at three of three. Three supporting votes out of five pass at exactly 60%. Three out of six fail. One registered read remains insufficient.
- A shared unregistered vote counts for neither registered candidate when both are already in the window.
- A retained alias resumes its own game after a HUD break. After another game's pool replaces it, the original alias is treated as evidence of the finished game. Two accepted reads of the new game's alias resume that game.
- Finished-game protection precedes alias acceptance. I found no direct bypass of D39 through `_aliases`.
- The neighbour cache avoids repeat enumeration. U required 63 registry lookups on its first check and zero additional lookups on its second. A nine-digit non-neighbour required 81 and then zero. The leading-zero defect remains.
- The documented wrong-ID cost is understated. Ten U reads, one R and one U also permanently select U, even with 100 subsequent R readings. A two-edit unregistered variant can be confirmed after five readings. These follow older identification behavior once a name is committed.

### Test and verification limits

**143 tests passed**, covering the digit guards, clock, engine, engine-review, ID misreads and relevant late-review suites.

I used synthetic HUD observations, the actual registry, in-memory SQLite pipelines, a synthetic prediction model for publication tests, and cached recordings for the measured scan results. I did not recapture footage, run OBS, measure actual OCR execution latency, or independently establish how often the synthetic failure sequences occur in production broadcasts.

The redesign has a measurable benefit on the targeted recordings. The remaining identity-boundary and replay failures are sufficient to block approval independently of those gains.

**Verdict: do not sign off.**
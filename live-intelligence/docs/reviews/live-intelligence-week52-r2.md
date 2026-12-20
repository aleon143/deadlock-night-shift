# Week 52 — Round 2 review

Reviewed `ec4c12a..4fcb6f9` read-only. **The aggregate improvements reproduce, but several event-level correctness problems remain.**

All paths are relative to `live-intelligence/`. No files were modified.

## Round-1 findings

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | Resolved | `engine/extras.py:261` restricts revive overrides to unused lines. Replaying 100521177 counts 948 and rejects 951. |
| 2 | P1 | Partly | The original 300/302 collision passes. An ordinary death still loses its line when its near-witness wait overlaps the revive deadline. See A. |
| 3 | P1 | Partly | The original debounce-gap reproductions pass. The floor still permits early kills when completeness is lost or an earlier witness replaces the portrait time. See C. |
| 4 | P1 | Resolved | `engine/engine.py:803–805` excludes repeated clock seconds. The 70-frame pause regression produces one kill and leaves the classifier enabled. |
| 5 | P1 | Resolved | `engine/extras.py:344–350` preserves `episode_end` while clearing current evidence. The repeated countdown produces only the death at 151. |
| 6 | P1 | Resolved | `engine/engine.py:1360–1374` publishes a counted override as a kill with the correct credited and victim sides. |
| 7 | P2 | Partly | The original alive-count and early-countdown tests pass. One stray alive reading still releases the hold and creates a false kill. See D. |
| 8 | P2 | Resolved | `engine/engine.py:825–828` excludes revive candidates from witness history. The trusted-feed regression passes. |
| 9 | P2 | Partly | Empty wide panels are rejected. Occluded objective panels can still become affirmative kill evidence through the complete reader. See F. |
| 10 | P2 | Partly | Empty and short rosters are rejected. Duplicate slots can still produce a successful API check with a missing player. See G. |
| 11 | P2 | Not resolved | The revised 16% statement and the updated residual-miss explanation are both inaccurate. See H. |
| 12 | P3 | Partly | `tests/test_id_misreads.py:60–64` isolates confidence correctly. The panel tests exercise the helper, leaving complete-reader classification and occlusion untested. |

## New and remaining findings

### P1 — Incorrect kills and event attribution

**A. A revive can still take an ordinary death's only witness.**

`src/dlns_live/engine/engine.py:874–895`

Reproduced with `revive_stream([(2,300)], ordinary=[(4,309)], lines=[(302,5)])`.

| Clock | Result |
|---|---|
| 310 | Ordinary death waits because its valid line is seven seconds earlier. |
| 311 | Revive takes that line while the ordinary death is still waiting. |
| 320 | Ordinary death resolves without a witness. |

With an initially empty witness history, both deaths count. With a previously witnessed death establishing feed reliability, the revive counts and the ordinary death is rejected.

The ordinary-first sorting does not reserve lines for candidates whose near wait has not expired.

**Smallest fix:** Prevent a revive from consuming a line eligible for any pending ordinary death, including candidates still inside `NEAR_WAIT_S`. Apply the same allocation rule at settlement.

**B. The new near-witness rule can lose a previously counted ordinary death.**

`src/dlns_live/engine/engine.py:884–893`

Reproduced with two ordinary deaths at 300 and 301, and two five-frame lines beginning at 288 and 301.

| Revision | First death's witness | Second death's witness | Kills |
|---|---:|---:|---:|
| `ec4c12a` | 288 | 301 | 2 |
| `4fcb6f9` | 301 | None | 1 |

The first death waits for a nearer line and takes the only line available to the second. The older line subsequently falls outside the second death's window.

Both candidates are already known when the new allocation happens.

**Smallest fix:** Match competing ordinary candidates together, maximizing valid one-to-one assignments before minimizing timing distance. Preserve the near preference when it does not reduce the number of supported deaths.

**C. D38 can still publish confirmed deaths at or before 30 seconds.**

`src/dlns_live/engine/engine.py:659,705–707,740–753,832–833`

I reproduced three failures.

- Left slot 0 unread from 18 through 30, left slot 4 dead from 30. At 31 the engine emits a confirmed kill dated **30**. Moving the unread portrait to slot 5 suppresses that kill instead. The result depends on iteration order because `_rely_on_floor` checks mutable `kills_complete`.
- A kill line beginning at 29 and an ordinary portrait death beginning at 35 produce a confirmed kill dated **29**, with `kills_complete=True`.
- A first-sight dead run beginning at 30 and confirmed at 31 leaves the portrait dead and degrades completeness because the first-sight branch tests confirmation time.

**Smallest fix:** Separate the unconditional early-onset rejection from completeness bookkeeping. Use the first reading's game time consistently and exclude witnesses that would date a death inside the prohibited interval.

**D. One noisy alive reading can defeat the misread hold.**

`src/dlns_live/engine/engine.py:720–725,791–796`

Synthetic stream with one portrait persistently rated dead, a single alive reading at 33, and its only genuine countdown starting at 70.

The engine produces confirmed kills at **34 and 71**, with complete coverage. The isolated reading releases `_misread_hold`, allowing the original false classification to generate a kill before the stuck threshold takes effect.

**Smallest fix:** Require a sustained, debounced alive run before restoring classifier authority. Keep countdown-based detection available during the hold.

### P2 — Boundary handling and unsupported evidence

**E. Delayed witnesses can disappear at recording end or be published in the future at settlement.**

`src/dlns_live/engine/engine.py:642,881–889,901–909`, `src/dlns_live/eval/cv_eval.py:42–50`, `src/dlns_live/pipeline.py:425–433`

Two finite synthetic recordings demonstrate a regression.

| Recording ends after | Previous kills | Current kills |
|---|---:|---:|
| Revive at 300, confirmed line at 301, recording through 309 | 1 | 0 |
| Ordinary death at 300, confirmed line at 295, recording through 302 | 1 | 0 |

Both remain pending. Calling `_settle_pending()` produces the missing confirmed kill immediately.

I also reproduced a revive and its line on two frames reading 300, followed by a coverage break and an accepted clock of 299. Settlement publishes a confirmed kill dated **300** in the state at **299**.

Normal `_resolve_witnesses` guards against future dates. Settlement bypasses that guard.

**Smallest fix:** Finalize pending evidence explicitly at genuine EOF in evaluation and completed recordings. Pass the accepted clock into coverage-break settlement and defer future-dated publication until the clock catches up.

**F. Occlusion still becomes positive kill evidence.**

`src/dlns_live/vision/killfeed_compact.py:105–116,129–133,231–232`

I constructed complete synthetic compact lines with the actual arrow and FRIENDLY templates and passed them through `read_killfeed_compact`.

| Opposing panel | Classification |
|---|---|
| 170 px, visible FRIENDLY | `other` |
| 170 px, empty | `other` |
| 170 px, first 50 px of the word covered by a white rectangle | `kill`, 0.85 |
| 170 px, only a 15 × 11 white rectangle | `kill`, 0.85 |
| 137 px, partially hidden word classified as unreadable | `kill`, 0.85 |

The minimum ink check accepts an opaque block as name evidence. The short-panel rule accepts explicitly unreadable text. The documented residual is consequential because these lines can override a revive or confirm a false portrait transition.

**Smallest fix:** Reject masks dominated by solid occlusions and retain an ambiguous classification for objective-sized panels with insufficient text evidence. Add complete-reader regressions.

**G. Six rows per side do not establish a complete roster.**

`src/dlns_live/eval/no_early_death.py:29–38,66–79`

Using the test payload with a death at 18, I replaced player 0 with a duplicate of same-team player 2.

`check_store` returned `status="held"`, `api_first_death_s=None`, `violated=False`, `label_source="api"`.

All 548 archived matches contain twelve distinct player slots and twelve distinct account IDs.

**Smallest fix:** Require twelve distinct valid player slots. Reject duplicate player identities when available and classify malformed player or death records as unusable.

**H. The revised classifier and residual-miss documentation still disagrees with replay.**

`src/dlns_live/engine/engine.py:71–73`, `docs/reports/week52-misses-by-eye.md:29,106–110`, `docs/backlog.md:24–25`

The pause-aware tally for **100521177, right slot 3** is **370/2,178 = 16.99%**, contradicting the revised week-52 maximum of 16%.

The remaining API misses are:

| Match | Missed API death | Extra |
|---|---:|---:|
| 100512229 | 867 | 880 |
| 100521177 | **1276** | None |

The death at 809 now takes the line at 810 and counts correctly. At 1276 the amber death remains unwitnessed. I confirmed this both from cached observations and by rerunning the current compact reader on the saved crops.

**Smallest fix:** Correct the maximum and residual lists directly from the current run. Qualify the unchanged finals/week-40 statement as referring to aggregate kill scores.

## Measurement assessment

I independently replayed all ten games and additionally reread the compact-feed crops for weeks 40 and 52.

| Broadcast | Matched | Extra | Missed | Net kill error |
|---|---:|---:|---:|---:|
| Finals | 218/219 | 0 | 1 | 1 |
| Week 40 | 169/172 | 0 | 3 | 3 |
| Week 52 | 176/178 | 1 | 2 | 1 |

The aggregate numbers agree with D40a. Individual assignments changed outside week 52. In finals match 109111762, right slots 5 and 1 changed from death dates 1744 and 1754 to 1753 and 1744 respectively. Week 40 also has changed witness assignments despite identical totals.

The archive check reproduces the minimum first death of 36 seconds across 548 matches. All four scanned matches relying on D38 satisfy it.

**Tests:** 202 focused tests passed. Three temporary-directory-dependent tests were excluded because the read-only sandbox prevented their setup.

The real duplicate revive at 951 is fixed. The remaining witness-allocation failures and early-death violations prevent sign-off.

do not sign off
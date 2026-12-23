# Second-iteration readers inside the engine, on real footage

The portrait readers (`docs/readers/portraits.md`) were run on the cached top-bar strips of all five
scans (`tools/enrich.py --portraits`; the strips cover the portraits and the Rejuvenator
credit boxes), and the engine was replayed over them. Scored against the API payload of each
match (`label_source = api`) unless a row says otherwise (the Rejuvenator proxy is `weak`,
icon presence read by eye `manual`). Games 112691800 and 112714806 are the development recording
(the portrait models were fitted on them); 109111762 and 109130915 the held-out one.

Reproduce: `uv run python -m dlns_live.eval.mid_boss_eval <scan> --match <id>`,
`uv run python -m dlns_live.eval.cv_eval <scan> --match <id>`,
`uv run python -m dlns_live.eval.model_on_video <scan> --match <id>`.

## Mid Boss: who claimed the Rejuvenator

The claim is read from two sources: the credit icons that appear under the claiming side's
team total, and the kill feed's claim lines (one per player of the claiming side; majority
over 15 s, at least 4 frames). Kill lines (at least 3 frames) make the count unknown until a
claim is seen. The feed was replayed from crops the feed agent cached at 2 fps, bound to
each scan's recording by content fingerprint. The table holds with the icons alone and with
both sources.

| Match | API claims | Found | Right side | Delay after the API kill time | False claims |
|---|---|---|---|---|---|
| 112691800 | 2 | 2 | 2 | 14 s, 9 s | 0 |
| 112714806 (both airings) | 2 | 2 | 2 | 8 s, 9 s | 0 |
| 109111762 (held out) | 2 | 2 | 2 | 11 s, 9 s | 0 |
| 109130915 (held out) | 2 | 2 | 2 | 10 s, 9 s | 0 |

A first replay of the feed paired crops with scans by video time alone and so mixed the two
recordings (video times overlap); it produced 10 false claims and one miss. That was a bug
in the replay tool, fixed by binding crops to the recording. Single-frame misread claim
lines also exist (three in 112691800); the frame minimums keep them out.

The first claim in 112691800 is a steal (killed by sapphire, claimed by amber); it is
credited to amber. The model's training data credits a claim 10 s after the kill, so the
broadcast is on time or a few seconds late. Eight claims is a small sample.

## Deaths: Rejuvenator revives kept out of the kill count

A death whose respawn countdown reads at most 4 s while the side holds a credit is recorded
as `uncertain` with `rejuvenator_revive` and not counted as a kill (the API does not list
these deaths, so the model was trained without them).

| Match | API kills (amber / sapphire) | Engine before | Engine now | Deaths matched to the API |
|---|---|---|---|---|
| 112691800 | 15 / 32 | 15 / 35 | 15 / 33 | 47 of 47 (unchanged) |
| 112714806 | 37 / 16 | 38 / 17 | 38 / 16 | 53 of 53 (unchanged) |
| 109111762 | 52 / 13 | 54 / 17 | 54 / 14 | 63 of 65 (unchanged) |
| 109130915 | 45 / 9 | 45 / 12 | 45 / 9 | 54 of 54 (unchanged) |

Net team-count error (sum over both sides of |engine − API| kills) over the four games:
14 before (the "Engine before" column, not re-run), 5 now (112691800 3 → 1, 112714806 2 → 1, 109111762 6 → 3, 109130915 3 → 0). This is
not the number of extra detections: a missed death offsets an extra one in the count
(109111762 has 8 extras and 2 misses). Extra detections, i.e. engine deaths with no API death
(`eval.cv_eval`, re-run 2026-12-19 on the four scans): 3 + 2 + 8 + 3 = **16**, of which 9 are
now recorded `uncertain` as Rejuvenator revives and left out of the kill count (2, 1, 3, 3;
detected minus counted kills equals these 9 in every game). An earlier version of this page
said "9 of 18"; 18 was wrong. Most of the remaining 7 are deaths in the last 20 s of a game
(also absent from the API's list) and one or two misreads; not checked one by one by eye.

**Update after Codex extras r2 #5 and r3 #2** (re-run 2026-12-19): after r2 the last credit
spent on a revive counted (11 of 16 extras revives, net error 3). Round 3 showed that one
unconfirmed icon reading could turn a real kill into a revive, so only confirmed icons count
now; that loses one real revive in 109111762. Current: engine kills 15 / 32, 38 / 16, 54 / 14,
45 / 9; revives 3, 1, 3, 3 (10 of 16 extras); net count error against the API column above 0 +
1 + 3 + 0 = **4**. Counted from the players' own `kills` in the payload instead, 109111762 has
52 / 12 and the total is 5; the two API counts differ by one sapphire kill in that game (cause
not checked). Deaths matched are unchanged.

## New features at the API snapshots

28 snapshots (3 to 25 minutes) in the four games, both sides: 56 values per feature. The
reference column is the training extractor's value from the API payload (`ml.features`).
For `rejuv_active` that value is **not** API credit state: the API gives claimants and kill
times only, and the extractor infers "credits held" with a fixed window after each claim
(`label_source = weak`, a proxy). It ignores credits spent early: in 112691800 the icons of
the first claim were gone by 1012 (28 s after the kill), while the proxy stays on to 1149.

| Feature | Reference (label source) | Available on video | Equal to reference | Largest difference |
|---|---|---|---|---|
| `<side>_mid_boss` | API claims (`api`) | 56 | 56 | 0 |
| `<side>_rejuv_active` | claim-time proxy (`weak`) | 56 | 56 | 0 |
| `<side>_dead_s` | API deaths (`api`) | 56 | 52 | 37 s |
| `<side>_alive` | API deaths (`api`) | 56 | 52 | 1 |
| `<side>_souls_top_share` | API souls (`api`) | 55 | within 0.002 (median) | 0.012 |

What the 56 `rejuv_active` values say about actual credits, split by what can be known:

- 46 values come before that side's first claim in the API's claim list. That list names one
  claimant per Mid Boss and cannot prove the other side holds no credit (109111762 shows a
  sapphire credit and revive at video 1892–1900 where the API names amber; Codex extras r3 on
  r2 #15), so these zeros are inferred (`weak`), not certain. Video said 0 on all 46.
- 5 values fall in the manually labelled icon windows (`label_source = manual`, icons read
  by eye, `tools.eval_portraits.MANUAL_REJUV`): icons shown on all 5, video 1 on all 5.
- 5 values are 226–629 s after the side's last claim, past the ~180 s lifetime measured on
  footage (`docs/readers/portraits.md`) but not labelled by eye; only the proxy covers them (video 0,
  proxy 0).

So agreement with actual remaining credits is measured on 5 snapshot values (5/5); the 46
zeros are inferred; the 56/56 is agreement with the proxy. None of the 56 falls in a window where
credits were spent early, the case where the proxy is wrong.

Icon presence frame by frame (the portrait reader, `tools.eval_portraits`, every scanned
second; an unreadable box abstains and counts against coverage only), claimant's box in the
8 manually labelled windows:

| Match | Manual P / R (pos, neg) | Coverage | Claim-time proxy P / R, `weak` (pos, neg) | Coverage |
|---|---|---|---|---|
| 112691800 | 1.000 / 0.975 (197, 195) | 0.985 | 0.979 / 0.576 (323, 3158) | 0.989 |
| 112714806 | 1.000 / 0.993 (285, 32) | 0.964 | 0.993 / 0.993 (272, 2755) | 0.985 |
| 109111762 (held out) | 1.000 / 0.976 (297, 90) | 0.970 | 0.972 / 0.879 (321, 3030) | 0.986 |
| 109130915 (held out) | 1.000 / 0.986 (286, 32) | 0.967 | 0.996 / 0.996 (274, 2910) | 0.988 |

The proxy's low recall on 112691800 is the proxy being wrong (credits spent at 1012), not the
reader. Most snapshots have nobody dead, so `dead_s` and `alive` agreeing mostly means
agreeing on zero. The model (v3) does not use `dead_s`, `rejuv_active` or the soul
distribution: none improved validation log loss (`docs/reports/model-eval-ablation.md`).
`mid_boss` is a tier 3 input; tier 3 also needs the minimap counts, which these strip-based
replays do not carry.

**Mid Boss after Codex extras r3:** a claim from credit icons now waits 10 s for the other
side's icons (`CREDIT_HOLD_S`). Still 8 of 8 claims, right side, 0 extra on the four games;
the claim time is unchanged (8–14 s after the API kill) but the engine decides 18–24 s after
it. The precision of manual icon presence on 109130915 is 1.000, not 0.997: the one false
positive was a frame after the last labelled tile that the evaluator labelled 0 (r3 #4).

**After installing the corrected kill-feed classifier** (objective 8 as a Walker; the four
scans re-enriched with portraits and feed): deaths, kill counts, revives and Mid Boss are
identical to the numbers above. Mid Boss from the feed alone (portrait state removed): 8 of 8,
right side, 0 extra, evidence 6–10 s and decision 21–25 s after the API kill. The video
comparison with v5 is unchanged (median |Δp| 0.005–0.023, largest 0.073; Mid Boss and
Rejuvenator 56 of 56, alive and dead time 52 of 56).

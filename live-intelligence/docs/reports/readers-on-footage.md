# Second-iteration readers inside the engine, on real footage

The portrait readers (`docs/portraits.md`) were run on the cached top-bar strips of all five
scans (`tools/enrich.py --portraits`; the strips cover the portraits and the Rejuvenator
credit boxes), and the engine was replayed over them. Scored against the API payload of each
match (`label_source = api`). Games 112691800 and 112714806 are the development recording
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

Total kill-count error over the four games: 14 before, 5 now. 9 of the 18 extra detections are
now marked as revives. Most of the rest are deaths in the last 20 s of a game (also absent
from the API's list) and one or two misreads; not checked one by one by eye.

## New features at the API snapshots

28 snapshots (3 to 25 minutes) in the four games, both sides: 56 values per feature.

| Feature | Available on video | Equal to API | Largest difference |
|---|---|---|---|
| `<side>_mid_boss` | 56 | 56 | 0 |
| `<side>_rejuv_active` | 56 | 56 | 0 |
| `<side>_dead_s` | 56 | 52 | 37 s |
| `<side>_alive` | 56 | 52 | 1 |
| `<side>_souls_top_share` | 55 | within 0.002 (median) | 0.012 |

Most snapshots have nobody dead, so `dead_s` and `alive` agreeing mostly means agreeing on
zero. The model (v3) does not use `dead_s`, `rejuv_active` or the soul distribution: none
improved validation log loss (`docs/reports/model-eval-ablation.md`). `mid_boss` is a tier 3
input; tier 3 also needs the minimap counts, which these strip-based replays do not carry.

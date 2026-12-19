# Glyph reader

`dlns_live.vision.glyph.GlyphReader` reads the 15 numeric HUD fields of a frame (clock, 2 team
souls, 12 player souls) with numpy and OpenCV only: no macOS dependency, about 5 ms per frame
against about 230 ms for Apple Vision (the lead's figure, not re-timed here). It was trained
by distillation from Apple Vision readings (the "teacher"). `match_id` and `team_name` are
not supported and return `EMPTY`; `HybridReader(glyph, fallback)` sends those to a fallback
reader in one batched call.

Readings below confidence **0.9** are returned as `EMPTY` by default, by `GlyphReader`,
`GlyphReader.load_default()` and `HybridReader`. Pass `min_confidence=0.0` to see everything
(the evaluation does).

All numbers below were measured on 2026-12-19 on the lead's 10-core machine with the
committed `glyph_model.npz` (54 kB), after the fixes for the Codex review (model-serve r1).
Rows compared with the teacher have `label_source = weak`; rows compared with the Deadlock
API have `label_source = api`.

## How it works

1. **Plate and polarity** (`field_ink`). The columns whose rows just above and below the text
   have one flat colour are the plate. Text polarity is taken from the pixels (dark on gold,
   white on blue, dark on the teal highlight, white on the clock box), so the faction in
   `kinds` is not needed. A field with no plate, or under 36 grey levels of contrast (faded
   boxes of dead players, overlays), is rejected.
2. **Over-segmentation** (`split_pieces`). The bold digits are 9 px tall (14 px for team
   souls) and touch at 1080p, so the band is upscaled 3x and cut at ink gaps and at valleys of
   the column mass. Cuts are only candidates: every union of up to 4 consecutive pieces is
   rendered on a 16x14 canvas. A decimal point that sits under the flag of a following `1`,
   or under the bar of a preceding `7`, gets a slanted cut.
3. **Classifier**. One MLP (228 inputs, 128 hidden, 14 classes: digits, `.`, `:`, `k` =
   suffix or edge speck, `?` = not one whole glyph), stored as plain float16 arrays.
4. **Grammar search** (`search`). A small automaton per field (`m:ss`; `38k`; `600`, `8.1k`,
   `14k`; souls never start with 0) picks the most probable segmentation of that shape.
   Confidence is the smallest probability on the chosen path.
5. **Position check** (`geometry_ok`). The digits must sit where the field puts them: the
   clock centred (centre in columns 46.2-49.8 of the crop), team souls starting at columns
   5-8.5 or ending at 60.5-64.8 with the plate reaching the crop's left edge, and at least 2
   clear plate columns on both sides of the digits everywhere. A value whose first digit is
   hidden keeps a valid shape (`143k` -> `43k`, `19:09` -> `9:09`); its position gives it
   away. The ranges were measured on 7,968 confident readings of matches 112691800 and
   112714806.

Training (`dlns_live.tools.train_glyph train`) never uses hand labels. A split is cut first;
inside it a teacher value is trusted only if its neighbours in time agree (clock advances
with the video; souls do not fall and do not jump). The expected text is aligned to the
pieces with the current model (or, where the model contradicts the label, by ink runs and
glyph heights), the model is retrained on the aligned glyphs plus all other spans as junk,
four rounds. Each field is also used as its 720p round trip.

## Data and splits (grouped by match ID, never by random frame)

| split | match | source | frames | role |
|---|---|---|---|---|
| `g1_train` | 112691800 | VOD kSoLtekXbKk, video < 2100 s, 1 fps, JPEG strips | 1174 | train |
| `g2` | 112714806 | same VOD, 3850-5800 s, every 4 s, PNG | 439 | train |
| `g1_late` | 112691800 | same VOD, 2100-2749 s | 650 | same match, later part |
| `g3` | 112714806 | same VOD, 7100-9200 s, every 4 s, PNG | 476 | **repeat showing of a training match** |
| `ind_a` | 109111762 | VOD qp0mpcj7qYs, 1011-2901 s, 1 fps, JPEG strips | 1865 | **independent** |
| `ind_b` | 109130915 | VOD qp0mpcj7qYs, 4288-6435 s, 1 fps, JPEG strips | 1884 | **independent** |

`g3` was first reported as an unseen game. It is match 112714806 aired a second time (Codex
finding 1; confirmed here: 317 of 397 g2 frames have the same team totals as g3 within 2 s of
game clock). It measures nothing about new matches. `ind_a` and `ind_b` are a different
broadcast and two matches the model never saw; `train_glyph.check_splits` and a test enforce
that no independent split shares a match ID with training. The second VOD shows 109130915
again from 7991 s; that part is not used.

## Independent broadcast (the generalisation result)

Threshold 0.9 unless stated. "cov all" is the share of all fields read; the other columns are
over fields with a trusted teacher label, values compared after parsing. `label_source = weak`.

| split | field | thr | fields | cov all | labelled | read | agree | agreement |
|---|---|---|---|---|---|---|---|---|
| ind_a | clock | 0.9 | 1865 | 0.943 | 1574 | 1496 | 1494 | 0.9987 |
| ind_a | team souls | 0.9 | 3730 | 0.963 | 3176 | 3068 | 3068 | 1.0000 |
| ind_a | player souls | 0.9 | 22380 | 0.942 | 10282 | 10074 | 10009 | 0.9935 |
| ind_b | clock | 0.9 | 1884 | 0.926 | 1614 | 1518 | 1517 | 0.9993 |
| ind_b | team souls | 0.9 | 3768 | 0.944 | 3056 | 2932 | 2932 | 1.0000 |
| ind_b | player souls | 0.9 | 22608 | 0.937 | 10492 | 10307 | 10179 | 0.9876 |
| ind_a | clock | 0.0 | 1865 | 0.995 | 1574 | 1571 | 1568 | 0.9981 |
| ind_a | team souls | 0.0 | 3730 | 0.998 | 3176 | 3175 | 3172 | 0.9991 |
| ind_a | player souls | 0.0 | 22380 | 0.979 | 10282 | 10259 | 10184 | 0.9927 |
| ind_b | clock | 0.0 | 1884 | 0.994 | 1614 | 1611 | 1604 | 0.9957 |
| ind_b | team souls | 0.0 | 3768 | 0.997 | 3056 | 3054 | 3040 | 0.9954 |
| ind_b | player souls | 0.0 | 22608 | 0.980 | 10492 | 10476 | 10336 | 0.9866 |

Frames with all 15 fields read at 0.9: 0.532 (ind_a), 0.541 (ind_b).

### The disagreements, looked at by eye

At 0.9 there are 196 disagreements with the teacher on the two matches (3 clock, 0 team
souls, 193 player souls). They fall in a few groups; 17 crops covering every group were
inspected:

| teacher | glyph | count (a + b) | inspected | on screen |
|---|---|---|---|---|
| `9.0k` | `600` | 52 + 116 | 2 | `600`: teacher wrong (start of game, all players at 600) |
| `17k` | `11k` | 6 + 7 | 3 | `11k`: teacher wrong |
| `27k` | `21k` / `22k` | 5 + 2 | 4 | `21k` / `22k`: teacher wrong |
| `17k` | `12k` | 0 + 1 | 1 | `12k`: teacher wrong |
| `9.0k`, `9.5k` | `9.6k` | 0 + 2 | 2 | `9.6k`: teacher wrong |
| `26k` | `25k` | 1 + 0 | 1 | `26k`: **glyph wrong** |
| `33k` | `34k` | 1 + 0 | 1 | blurred mid-change frame, undecidable |
| clock `4:38`, `23:42`, `15:56` | `4:39`, `23:40`, `15:55` | 2 + 1 | 3 | teacher right: **glyph wrong** (bright or washed-out frames; one at confidence 1.0) |

So of the 17 inspected, the reader was right in 12, wrong in 4 and one is undecidable. The
large groups are teacher errors; the reader's own errors are the singletons. If the
uninspected members of each group behave like the inspected ones, the reader's errors at 0.9
on the independent broadcast are 3 of 3014 clock reads, 0 of 6000 team-souls reads and 1 or 2
of 20381 player-souls reads. That extrapolation is an estimate, not a count: 179 of the 196
disagreements were not looked at individually. Fields the teacher could not label (about
half of the player fields) have no truth at all.

## Matches the model has seen (not generalisation)

Threshold 0.9, `label_source = weak`:

| split | field | fields | cov all | labelled | read | agree |
|---|---|---|---|---|---|---|
| g1_late (same match, later) | clock | 650 | 0.983 | 551 | 543 | 543 |
| g1_late | team souls | 1300 | 0.973 | 1198 | 1164 | 1164 |
| g1_late | player souls | 7800 | 0.967 | 7081 | 7008 | 7004 |
| g3 (repeat of g2's match) | clock | 476 | 0.935 | 246 | 235 | 235 |
| g3 | team souls | 952 | 0.955 | 743 | 719 | 719 |
| g3 | player souls | 5712 | 0.933 | 2632 | 2581 | 2508 |
| g2 (train) | clock | 439 | 0.950 | 323 | 317 | 317 |
| g2 | team souls | 878 | 0.965 | 712 | 693 | 693 |
| g2 | player souls | 5268 | 0.943 | 4059 | 3999 | 3996 |

72 of the 73 g3 disagreements are the teacher's `600` -> `9.0k` error (8 inspected); the
other is a blurred `18k` read as `19k` (inspected: the reader is wrong). The 4 on g1_late:
three `21k` the teacher read as `27k` (inspected, teacher wrong), one not inspected.

## Against API truth (match 112691800, `label_source = api`)

Clock truth is `video_time - 928` corrected by the API pause list (86 s at 1317, 43 s at
1323), frames within 3 s of a pause excluded. Pause lengths are whole seconds in the API, so
after the pauses the truth can be off by one; "within 1 s" is the fair figure.

| split | thr | frames | glyph read | exact | within 1 s | teacher read | teacher within 1 s |
|---|---|---|---|---|---|---|---|
| g1_late | 0.0 | 508 | 507 | 222 | 506 | 506 | 500 |
| g1_late | 0.9 | 508 | 499 | 219 | 498 | 506 | 500 |

Souls at the 180 s API snapshots on g1_late at 0.9: team souls 4 fields, glyph 2 right,
teacher 2 right; player souls 24 fields, glyph read 23 and 11 right, teacher read 23 and 11
right. Reader and teacher agree with each other and miss the API value in the same places:
the API snapshot is not the number on screen at that second, so this says little about
reading accuracy. No API comparison was made for the other matches.

## 720p robustness

Each crop scaled to 2/3 and back (cubic), threshold 0.9, `label_source = weak`. A simulation
on crops, not a real 720p encode.

| split | field | cov all | read | agree |
|---|---|---|---|---|
| ind_a | clock | 0.858 | 1354 | 1353 |
| ind_a | team souls | 0.877 | 2839 | 2839 |
| ind_a | player souls | 0.877 | 9625 | 9564 |
| ind_b | clock | 0.842 | 1383 | 1381 |
| ind_b | team souls | 0.857 | 2680 | 2680 |
| ind_b | player souls | 0.871 | 9701 | 9572 |

Agreement holds; coverage drops by 6 to 9 points.

## Latency

`GlyphReader.read` for the 15 numeric fields of one frame, single thread, crops already cut,
about 300 frames per split timed 3 times:

| split | median | p95 |
|---|---|---|
| ind_a | 4.74 ms | 5.79 ms |
| ind_b | 4.95 ms | 6.02 ms |
| g1_late | 4.59 ms | 5.50 ms |

## Recommended use

- Keep the default threshold 0.9. `HybridReader(glyph, vision)` with its defaults blanks
  anything below it and sends only `match_id` / `team_name` to the fallback.
- All 15 fields are read at 0.9 on 53-54 % of frames of the independent broadcast, so
  retrying rejected fields with Apple Vision every frame would cost a call on every second
  frame; `fallback_rejected=True` exists for occasional use.

## Known limits

- **Clock on bright or washed-out frames**: 3 confirmed misreads of the last digit in 3014
  reads on the independent broadcast, one at confidence 1.0. The clock tracker's
  one-second-per-second rule should catch them.
- **Occlusion**: the position check rejects a hidden leading digit when it moves the text
  off its expected place or cuts the plate. Tests slide a black and a white occluder across
  six fixtures from both sides and every reading is the true value or nothing. An occluder
  with the plate's own colour that hides a leading digit of a right-aligned team total, or
  of a player value, cannot be told from a shorter number.
- **`7.Nk` read as `7Nk`**: 14 confident cases before the mirror slanted cut was added;
  none remain among the disagreements at 0.9 on g2, g3, ind_a and ind_b. No unit fixture
  for it.
- Single-digit errors on blurred frames where a value is changing (`18k`/`19k`, `26k`/`25k`).
- No `match_id` or `team_name`. One layout (`DLNS_2026`), one font.
- Truth outside match 112691800 is the teacher only.

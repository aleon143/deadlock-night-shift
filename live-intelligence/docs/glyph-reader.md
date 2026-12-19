# Glyph reader

`dlns_live.vision.glyph.GlyphReader` reads the 15 numeric HUD fields of a frame (clock, 2 team
souls, 12 player souls) with numpy and OpenCV only: no macOS dependency, about 5 ms per frame
against about 230 ms for Apple Vision. It was trained by distillation from Apple Vision
readings (the "teacher"). `match_id` and `team_name` are not supported and return `EMPTY`;
`HybridReader(glyph, fallback)` sends those to a fallback reader in one batched call.

All numbers below were measured on 2026-12-19 on the lead's 10-core machine while other
decode jobs were running, with the committed `glyph_model.npz` (55 kB).

## How it works

1. **Plate and polarity** (`field_ink`). The columns whose rows just above and below the text
   have one flat colour are the plate. Text polarity is taken from the pixels (dark on gold,
   white on blue, dark on the teal highlight, white on the clock box), so the faction in
   `kinds` is not needed. A field with no plate, or under 36 grey levels of contrast (faded
   boxes of dead players, overlays), is rejected.
2. **Over-segmentation** (`split_pieces`). The bold digits are 9 px tall (14 px for team
   souls) and touch at 1080p, so the band is upscaled 3x and cut at ink gaps and at valleys of
   the column mass. Cuts are only candidates: every union of up to 4 consecutive pieces is
   rendered on a 16x14 canvas. A decimal point under the flag of a following `1` gets a
   slanted cut.
3. **Classifier**. One MLP (228 inputs, 128 hidden, 14 classes: digits, `.`, `:`, `k` =
   suffix or edge speck, `?` = not one whole glyph), stored as plain float16 arrays.
4. **Grammar search** (`search`). A small automaton per field (`m:ss`; `38k`; `600`, `8.1k`,
   `14k`) picks the most probable segmentation of that shape. Confidence is the smallest
   probability on the chosen path. The `k` is restored from the number's shape.

Training (`dlns_live.tools.train_glyph train`) never uses hand labels. A teacher value is
trusted only if its neighbours in time agree (clock advances with the video; souls do not
fall and do not jump). The expected text is aligned to the pieces with the current model,
the model is retrained on the aligned glyphs plus all other spans as junk, four rounds. Each
field is also used as its 720p round trip.

## Data and splits (by time and by game, never by random frame)

| split | source | frames | role |
|---|---|---|---|
| `g1_train` | VOD kSoLtekXbKk game 1, video < 2100 s, 1 fps, JPEG q92 strips | 1174 | train |
| `g2` | same VOD, game 2 (3850-5800 s), every 4 s, PNG | 439 | train |
| `g1_late` | game 1, video 2100-2749 s | 650 | test: later in a trained game |
| `g3` | same VOD, game 3 (7100-9200 s), every 4 s, PNG | 476 | test: unseen game |
| `vod2` | VOD qp0mpcj7qYs, 1010-6420 s, every 10 s, PNG | 373 | test: unseen broadcast (partial) |

`vod2` covers only the first 6420 s of the second VOD: the collection was stopped early for
time. Its frames are 10 s apart, so the neighbour filter labels none of them and it is
compared with the unfiltered teacher instead.

## Accuracy against the teacher (Apple Vision, consistent labels)

"cov all" is the share of all fields read at the threshold; "cov lab", "read", "right" and
precision are over fields with a trusted teacher label. Values are compared after parsing.

| split | field | thr | fields | cov all | labelled | cov lab | read | right | precision |
|---|---|---|---|---|---|---|---|---|---|
| g1_late | clock | 0.0 | 650 | 1.000 | 552 | 1.000 | 552 | 551 | 0.9982 |
| g1_late | clock | 0.9 | 650 | 0.971 | 552 | 0.969 | 535 | 535 | 1.0000 |
| g1_late | clock | 0.99 | 650 | 0.912 | 552 | 0.913 | 504 | 504 | 1.0000 |
| g1_late | team souls | 0.0 | 1300 | 1.000 | 1200 | 1.000 | 1200 | 1199 | 0.9992 |
| g1_late | team souls | 0.9 | 1300 | 0.977 | 1200 | 0.976 | 1171 | 1171 | 1.0000 |
| g1_late | team souls | 0.99 | 1300 | 0.956 | 1200 | 0.957 | 1148 | 1148 | 1.0000 |
| g1_late | player souls | 0.0 | 7800 | 0.986 | 7093 | 0.999 | 7088 | 7073 | 0.9979 |
| g1_late | player souls | 0.9 | 7800 | 0.963 | 7093 | 0.985 | 6988 | 6985 | 0.9996 |
| g1_late | player souls | 0.99 | 7800 | 0.867 | 7093 | 0.887 | 6292 | 6289 | 0.9995 |
| g3 | clock | 0.0 | 476 | 0.994 | 246 | 1.000 | 246 | 245 | 0.9959 |
| g3 | clock | 0.9 | 476 | 0.937 | 246 | 0.947 | 233 | 233 | 1.0000 |
| g3 | clock | 0.99 | 476 | 0.870 | 246 | 0.911 | 224 | 224 | 1.0000 |
| g3 | team souls | 0.0 | 952 | 0.994 | 743 | 1.000 | 743 | 743 | 1.0000 |
| g3 | team souls | 0.9 | 952 | 0.962 | 743 | 0.973 | 723 | 723 | 1.0000 |
| g3 | team souls | 0.99 | 952 | 0.928 | 743 | 0.942 | 700 | 700 | 1.0000 |
| g3 | player souls | 0.0 | 5712 | 0.978 | 2632 | 0.999 | 2630 | 2542 | 0.9665 |
| g3 | player souls | 0.9 | 5712 | 0.903 | 2632 | 0.981 | 2581 | 2508 | 0.9717 |
| g3 | player souls | 0.99 | 5712 | 0.845 | 2632 | 0.924 | 2432 | 2360 | 0.9704 |

The g3 player-souls precision is limited by the teacher, not the reader: 72 of the 73
disagreements at 0.9 are fields where Apple Vision read `600` as `9.0k` at the start of the
game (8 of them inspected by eye, all show `600`; one is the test fixture
`player_amber_raw`). Counting those 72 as the reader being right gives 2580/2581. The 73rd
is `7.0k` read as `70k`, a reader error (see limits). The 3 disagreements on g1_late at 0.9
(`27k` vs `21k`) were inspected: the screen shows `21k`, the teacher is wrong.

On the training game g2 at 0.9: clock 312/312, team souls 694/694, player souls 3839/3855
(truth: teacher). 12 of those 16 disagreements are the `7.Nk` -> `7Nk` reader error below;
3 are teacher errors (`3.1k` read as `3.0k`, inspected).

### Second broadcast (vod2, 373 frames, truth: teacher, unfiltered)

| field | thr | teacher read | glyph read | agree | agreement |
|---|---|---|---|---|---|
| clock | 0.9 | 371 | 349 | 346 | 0.9914 |
| team souls | 0.9 | 713 | 689 | 688 | 0.9985 |
| player souls | 0.9 | 4231 | 4012 | 3887 | 0.9688 |
| player souls | 0.99 | 4231 | 3802 | 3691 | 0.9708 |

Coverage over all fields at 0.9: clock 0.941 (n=373), team 0.966 (n=746), player 0.922
(n=4476). The teacher is unfiltered here, so its own errors count as disagreements: the most
frequent pairs at 0.9 are teacher `9.0k` / glyph `600` (27), `17k` / `11k` (11), `241` /
`24k` (9), `121` / `12k` (3), `111` / `11k` (3). The `600` and `24k` patterns are the teacher
errors seen in the first VOD; **none of the vod2 disagreements were inspected by eye**, so
the true precision on the second broadcast is not established (the `17k` / `11k` group in
particular could be either side).

## Against API truth (match 112691800, game 1)

Clock truth is `video_time - 928` corrected by the API pause list (86 s at 1317, 43 s at
1323), frames within 3 s of a pause excluded. The pause lengths are whole seconds in the API,
so after the pauses the truth can be off by one; "within 1 s" is the fair figure there.

| split | thr | frames | glyph read | exact | within 1 s | teacher read | teacher within 1 s |
|---|---|---|---|---|---|---|---|
| g1_train (in training) | 0.0 | 1172 | 1172 | 1156 | 1168 | 1161 | 1153 |
| g1_train (in training) | 0.9 | 1172 | 1098 | 1086 | 1098 | 1161 | 1153 |
| g1_late | 0.0 | 508 | 508 | 222 | 507 | 506 | 500 |
| g1_late | 0.9 | 508 | 491 | 214 | 491 | 506 | 500 |

Souls at the 180 s API snapshots (frames whose true clock equals the snapshot time; HUD value
= net worth floored as the HUD shows it). The sample is tiny:

| split | field | fields | glyph read (0.9) | right | teacher read | teacher right |
|---|---|---|---|---|---|---|
| g1_train | team souls | 10 | 10 | 9 | 10 | 9 |
| g1_train | player souls | 60 | 58 | 34 | 59 | 33 |
| g1_late | team souls | 4 | 4 | 2 | 4 | 2 |
| g1_late | player souls | 24 | 23 | 11 | 23 | 11 |

Reader and teacher agree with each other and both miss the API value in the same places, so
the API snapshot is not the number on screen at that second (the HUD shows 10k for a team
whose API net worth is 11045 at 180 s). API souls truth therefore says little about reading
accuracy; it needs a tolerance or a time alignment that this work did not do.

## Does it generalise across games? (ablation, not the committed model)

A model trained on `g1_train` only, evaluated at 0.9 (truth: teacher): g2 clock 314/314, team
690/691, player 3819/3823, coverage of all fields 0.932 / 0.962 / 0.900; g3 clock 235/235,
team 719/719, player 2508/2581 (72 of the 73 are the teacher's `600` error), coverage 0.920 /
0.954 / 0.899.

## 720p robustness

Each crop scaled to 2/3 and back (cubic), committed model, threshold 0.9, truth: teacher:

| split | field | cov all | read | right |
|---|---|---|---|---|
| g1_late | clock | 0.783 | 417 | 417 |
| g1_late | team souls | 0.958 | 1151 | 1151 |
| g1_late | player souls | 0.728 | 5247 | 5243 |
| g3 | clock | 0.828 | 211 | 211 |
| g3 | team souls | 0.937 | 708 | 708 |
| g3 | player souls | 0.769 | 2170 | 2095 (72 = teacher's `600`) |

Precision holds; coverage drops by 10 to 25 points. This is a simulation on crops, not a real
720p encode.

## Latency

`GlyphReader.read` for the 15 numeric fields of one frame, single thread, crops already cut:

| split | frames timed | median | p95 |
|---|---|---|---|
| g1_late | 301 x 3 | 4.52 ms | 5.26 ms |
| g3 | 476 x 3 | 4.87 ms | 6.19 ms |
| vod2 | 373 x 3 | 4.86 ms | 5.90 ms |

Apple Vision was not re-timed here (the 230 ms figure is the lead's).

## Recommended use

- Threshold **0.9**. Coverage of all fields there: clock 0.94-0.97, team souls 0.96-0.98,
  player souls 0.90-0.96 (the rest are mostly faded or covered boxes).
- All 15 fields are read at 0.9 on 50 % (g3, vod2) to 71 % (g1_late) of frames. So do not
  send rejected fields to Apple Vision every frame: use `HybridReader(glyph, vision)` with
  its defaults (fallback only for `match_id` / `team_name`, which `read_hud` asks for every
  N frames) and let the engine bridge the gaps. `fallback_rejected=True` exists for
  occasional use.

## Known limits

- **`7.Nk` on sapphire read as `7Nk`** (ten times the value) with confidence above 0.9: 12
  cases in g2 (n=3855 labelled reads), 1 in g3 (n=2581). The top bar of the `7` overhangs
  the point. At 0.99 it is 0 in g3 and 5 in g2. The engine should treat a tenfold jump in a
  player's souls as suspect. Not fixed.
- One blurred `18k` was read as `19k` at 0.9999 by an earlier model on g3; the committed
  model does not repeat it at 0.9, but single-digit errors on transition frames exist.
- No `match_id` or `team_name`.
- One layout (`DLNS_2026`), one font. Another HUD needs new bands in `SPECS` and retraining.
- Truth for g2, g3 and vod2 is the teacher only; no API payload was matched to those games.

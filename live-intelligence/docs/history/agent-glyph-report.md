# Glyph agent report

Status 2026-12-19: Codex review fixes applied (model-serve r1 findings 1, 10, 11, 12, 18;
cv-engine r3 finding 5). Branch `research/li-glyph`.

## Delivered

- `src/dlns_live/vision/glyph.py`: `GlyphReader` (`load_default()`, `read(crops, kinds)`,
  `name = "glyph"`) and `HybridReader(glyph, fallback)` (`name = "hybrid"`). Both default to
  threshold 0.9.
- `src/dlns_live/vision/glyph_model.npz` (54 kB, plain arrays, no pickle), retrained after
  the fixes.
- `src/dlns_live/tools/train_glyph.py`: `train`, `eval`, `collect`.
- `tests/glyph/`: 75 offline tests, 15 PNG fixtures.
- `docs/readers/glyph-reader.md`: method, splits, every measured number, limits.

## Review findings

| finding | verdict | what changed |
|---|---|---|
| r1 #1 P1, g3 repeats a training match | confirmed (317/397 g2 frames match g3 team totals) | splits carry match ID and role; g3 is "repeat"; `check_splits` + test; evaluated on VOD qp0mpcj7qYs (matches 109111762, 109130915) with 17 disagreements inspected by eye |
| r1 #10 P2, live threshold 0.0 | confirmed | 0.9 is the default of `GlyphReader`, `load_default()` and `HybridReader`; explicit 0.0 still works; tests |
| r1 #11 P2, occlusion truncates values | confirmed (reproduced both cases) | position check `geometry_ok`, souls cannot start with 0; both cases are fixtures; sliding-occluder test |
| r1 #12 P2, labels cross the split boundary | confirmed | split is cut first, labels and their history are per split (`cut_and_label`); model retrained; tests |
| r1 #18 P2, label provenance | confirmed | `label_source="weak"` on teacher rows, `api` on API lines, mixed tables refused; test |
| r3 #5, raw output paths | confirmed | `writable_path` on the model and collect destinations before anything is created; CLI tests |
| `7.Nk` -> `7Nk` | fixed (mirror slanted cut) | no such disagreement left at 0.9 on four splits |

## Headline numbers (threshold 0.9, independent broadcast, `label_source = weak`)

- Match 109111762: clock 1494/1496, team souls 3068/3068, player souls 10009/10074.
- Match 109130915: clock 1517/1518, team souls 2932/2932, player souls 10179/10307.
- Of 17 disagreements inspected by eye the reader was right in 12, wrong in 4 (3 clocks on
  bright frames, one `26k` read as `25k`), 1 undecidable. The big groups are teacher errors.
- Coverage of all fields: clock 0.93-0.94, team 0.94-0.96, player 0.94.
- Latency 4.7-5.0 ms median, 5.8-6.0 ms p95 per frame.

## Unverified or unfinished

- 179 of the 196 disagreements on the independent broadcast were not inspected one by one.
- No API truth for the independent matches; API souls truth on match 112691800 is
  uninformative.
- Occluders with the plate's own colour are not detectable (see limits).
- The game-1-only ablation and the API clock figure on `g1_train` were not re-run after
  retraining and were removed from the doc.
- 720p robustness is a crop round trip, not a real 720p stream.
- `collect` was not re-run since `hud.py` changed on the lead branch.

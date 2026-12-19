# Glyph agent report

Status 2026-12-19: wrapped up at the lead's request. Branch `research/li-glyph`.

## Delivered

- `src/dlns_live/vision/glyph.py`: `GlyphReader` (`load_default()`, `read(crops, kinds)`,
  `name = "glyph"`) and `HybridReader(glyph, fallback, *, min_confidence=None,
  fallback_rejected=False)` (`name = "hybrid"`).
- `src/dlns_live/vision/glyph_model.npz` (55 kB, plain arrays, no pickle).
- `src/dlns_live/tools/train_glyph.py`: `train`, `eval`, `collect` subcommands.
- `tests/glyph/`: 94 offline tests, 13 PNG fixtures (56 kB) from game 3 (not in training).
- `docs/glyph-reader.md`: method, splits, every measured number, limits.

No dependency added. Nothing outside the owned paths was changed.

## Headline numbers (threshold 0.9; details and sample sizes in glyph-reader.md)

- Unseen game g3, truth teacher: clock 233/233, team souls 723/723, player souls 2508/2581
  (72 of the 73 misses are Apple Vision reading `600` as `9.0k`; 8 checked by eye).
- Game 1 clock vs API: 491/491 within 1 s on g1_late (214 exact; API pause lengths are whole
  seconds), 1098/1098 within 1 s on the part used for training.
- Latency 4.5-4.9 ms median, 5.3-6.2 ms p95 per frame of 15 fields.
- Coverage of all fields: clock 0.94-0.97, team 0.96-0.98, player 0.90-0.96.

## Decisions

- Polarity from pixels, not from the faction in `kinds`; `kinds=None` returns all `EMPTY`.
- Over-segmentation plus grammar search instead of connected components: digits touch.
- Final model trains on game 1 (first 1174 frames) and game 2; game 3, late game 1 and the
  second VOD are held out. A game-1-only ablation is reported.
- `HybridReader` does not retry rejected fields by default: only half of the frames have all
  15 fields above 0.9, so retrying would call Apple Vision on every second frame.

## Unverified or unfinished

- Second VOD: only 373 frames (first 6420 s), compared with the unfiltered teacher; its
  disagreements (125 of 4012 player reads) were not inspected by eye.
- Known reader error: `7.Nk` read as `7Nk` on sapphire boxes (13 confident cases found).
- API souls truth is uninformative (teacher and reader both differ from the snapshots).
- 720p robustness is a crop round trip, not a real 720p stream.
- Not run end to end through `read_hud` / `tools/scan.py --reader glyph` on decoded frames;
  the evaluation uses the same boxes on saved strips.
- Apple Vision latency was not re-measured.

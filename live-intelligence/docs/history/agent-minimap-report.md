# Minimap agent report

Branch `research/li-minimap`, 2026-12-19. Details and all tables: [minimap.md](../readers/minimap.md).

## Delivered

- `src/dlns_live/vision/minimap.py`: `MinimapReader` (`load_default`, `read`,
  `is_minimap_visible`), `StructureObs`, `StructureTracker`, `DestructionEvent`.
- `src/dlns_live/vision/minimap_model.json`: 24 icon positions, colour ranges, thresholds,
  tracker defaults.
- `src/dlns_live/tools/eval_minimap.py`: `extract` (video to minimap crops plus sparse clock
  OCR) and `eval` (reader and tracker against API objectives).
- `tests/minimap/`: 31 tests, six real crops and one reading sequence (240 KB): all standing, guardians destroyed,
  occluded, low health, lane line over a destroyed spot, minimap not drawn.
- `docs/readers/minimap.md`: mapping, method, results, limits, Mid Boss / Rejuvenator / Urn note.

## Results (truth: api)

| Set | Games | Destroyed n (no patron) | Detected | False | Timing median | p90 | Frame accuracy (decided) |
|---|---|---|---|---|---|---|---|
| Development, `kSoLtekXbKk` | 112691800, 112714806 | 30 | 30 | 0 | +5.0 s | +17.2 s | 0.9957 (n 68,424) |
| Held-out, `qp0mpcj7qYs` | 109111762, 109130915 | 26 | 26 | 0 | +5.8 s | +21.5 s | 0.9973 (n 70,119) |

`read()` median 1.4 ms, p99 about 2.5 ms. Patron destruction is not readable (0 of 4).

Held-out at 2 fps (live default), time-based tracker: 26/26 detected, 0 false; first absence
median +5.2 s, p90 +23.0 s; declared median +21.8 s, p90 +40.8 s, max +71 s.

## Interface, as built

```python
reader = MinimapReader.load_default()
reader.is_minimap_visible(crop) -> bool
reader.read(crop) -> list[StructureObs]   # key, present (True/False/None), score, busy, dim
tracker = StructureTracker()              # time-based; fps= is accepted but only a hint
tracker.update(observations, time_s)      # or update(time_s, observations)
    # -> list[DestructionEvent(key, time_s, declared_s, before_join)], unpacks as (key, time_s)
tracker.lost_counts()    # {"amber_guardians_lost": int | None, ...}: None = not known yet
tracker.counts_known()   # True once all six counts are numbers
tracker.is_standing(key) # True / False / None
tracker.lost_before_join # {key: DestructionEvent(before_join=True)}; not emitted by update()
                         # unless StructureTracker(emit_late_join=True)
```

Notes for the pipeline:

- `time_s` must be one clock on every call (video time is fine). Evidence is elapsed time
  between calls, capped at 1.5 s per frame, so dropped frames and any fps are handled.
- `time_s` of an event is when the absence began; `declared_s` is when it was emitted. Live
  latency is `declared_s` (held-out median +21 s, p90 +40 s, max +56 s after the API time).
- Late join: do not treat objectives as observed on the first visible minimap. Use
  `tracker.lost_counts()` (None per count until known) or gate on `tracker.counts_known()`.
  Structures already gone at join show up in `lost_counts()` and `lost_before_join` after
  30 s; they produce no event by default because their time is unknown.
- `read` also returns `<side>:patron`. Keys use `left`, `center`, `right` and shrine `0`, `1`.

## Review findings (model-serve r1, cv-engine r3)

- **r1 #3 (P1), confirmed and fixed.** Reproduced: at 6 fps the old tracker declared
  `sapphire:guardian:center` at video 1412.83 (API 534 s). The tracker now counts seconds.
  Regression on those real readings at 1, 2 and 6 fps
  (`tests/minimap/fixtures/qp0_guardian_occlusion_6fps.json`).
- **r1 #8 (P2), confirmed and fixed.** Counts are None until known; late-join rule validated
  at 28 join points (0 wrong counts; arming time tuned on all four games, see minimap.md).
- **r1 #9 (P2), confirmed and fixed.** `eval_minimap.py` and `minimap.md` report first-absence
  and declared timing; Codex's declared numbers (21 / 40 / 56 s) reproduce exactly.
- **r1 #18 (P2), fixed** for the minimap tool: `label_source: "api"` on every structure row,
  per-tier block and late-join row.
- **cv-engine r3 #5, fixed.** `extract --out` and `eval --json` go through
  `config.writable_path` before anything is created; CLI test for both.

## Decisions taken alone

- Game 2 of `kSoLtekXbKk` was used for tuning after its first run exposed the lane-line miss,
  so the held-out set is the second VOD only.
- The "third game" of `kSoLtekXbKk` (video 7120..8880 s) is match 112714806 shown again; it is
  reported separately and not counted as held-out.
- Tracker default is 10 s absent out of 12 s. The data would have allowed less; the margin is
  for low-health icons, which these games did not exercise.
- Files written outside the repository tree, all under the lead's `data/minimap/`: crops and
  clock samples for both VODs, `eval_*.json`, `evidence/*.png`, `vis_kSoL/`.

## Open

- Low-health structure left alone for a long time: untested, could produce a false
  destruction.
- `is_minimap_visible` on a broad sample of non-game footage: started, not finished.
- Other layouts, resolutions and frame rates: untested.
- Amber shrine order: one game.
- Mid Boss respawn timer and Rejuvenator icons in the top strip look readable (n = 2 kills);
  nothing implemented. Soul Urn icons located, semantics not established.
- Proposal for the contract: add the Mid Boss respawn timer under the clock as the live source
  for `<side>_mid_boss`.

# Minimap agent report

Branch `research/li-minimap`, 2026-12-19. Details and all tables: [minimap.md](minimap.md).

## Delivered

- `src/dlns_live/vision/minimap.py`: `MinimapReader` (`load_default`, `read`,
  `is_minimap_visible`), `StructureObs`, `StructureTracker`, `DestructionEvent`.
- `src/dlns_live/vision/minimap_model.json`: 24 icon positions, colour ranges, thresholds,
  tracker defaults.
- `src/dlns_live/tools/eval_minimap.py`: `extract` (video to minimap crops plus sparse clock
  OCR) and `eval` (reader and tracker against API objectives).
- `tests/minimap/`: 17 tests, six real crops (240 KB): all standing, guardians destroyed,
  occluded, low health, lane line over a destroyed spot, minimap not drawn.
- `docs/minimap.md`: mapping, method, results, limits, Mid Boss / Rejuvenator / Urn note.

## Results (truth: api)

| Set | Games | Destroyed n (no patron) | Detected | False | Timing median | p90 | Frame accuracy (decided) |
|---|---|---|---|---|---|---|---|
| Development, `kSoLtekXbKk` | 112691800, 112714806 | 30 | 30 | 0 | +5.0 s | +17.2 s | 0.9957 (n 68,424) |
| Held-out, `qp0mpcj7qYs` | 109111762, 109130915 | 26 | 26 | 0 | +5.8 s | +21.5 s | 0.9973 (n 70,119) |

`read()` median 1.4 ms, p99 about 2.5 ms. Patron destruction is not readable (0 of 4).

## Interface, as built

```python
reader = MinimapReader.load_default()
reader.is_minimap_visible(crop) -> bool
reader.read(crop) -> list[StructureObs]   # key, present (True/False/None), score, busy, dim
tracker = StructureTracker()              # StructureTracker(fps=4.0) scales the frame counts
tracker.update(observations, time_s)      # or update(time_s, observations)
tracker.lost_counts()                     # contract features: <side>_guardians_lost, ...
tracker.is_standing(key)
```

Differences from what the lead described:

- `update` returns `DestructionEvent` objects (`key`, `time_s`, `declared_s`). Each unpacks as
  `(key, time_s)`, so `for key, t in tracker.update(...)` works; `declared_s` is the frame at
  which the tracker became sure (about 10 s later at 1 fps).
- Observations may be `StructureObs` or dicts with `key` and `present`.
- `read` also returns `<side>:patron` (always present in practice). Keys use `left`, `center`,
  `right` for lanes and `0`, `1` for shrines (0 = `TitanShieldGenerator1`, the right-hand icon).
- The tracker copies whatever time it is given (game clock or video time).

## Decisions taken alone

- Game 2 of `kSoLtekXbKk` was used for tuning after its first run exposed the lane-line miss,
  so the held-out set is the second VOD only.
- The "third game" of `kSoLtekXbKk` (video 7120..8880 s) is match 112714806 shown again; it is
  reported separately and not counted as held-out.
- Tracker default is 10 of 12 frames. The data would have allowed 3 of 3; the margin is for
  low-health icons, which these games did not exercise.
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

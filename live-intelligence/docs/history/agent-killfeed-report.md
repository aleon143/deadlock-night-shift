# Agent report: kill feed and banners

Branch `research/li-killfeed`. Full method, tables and failure modes: `docs/readers/killfeed.md`.
All numbers `label_source = api` (match payload via on-screen match ID, aligned by the
engine's trusted clock); held-out = EU finals 109111762, 109130915.

## Findings

- The feed (top-left, y ≈ 220–560) shows kills, objectives, **Mid Boss kills (side that
  killed it)**, **Rejuvenator claims (one line per player of the claiming side, gold ankh)**,
  Rejuvenator revives, urn and soul-bag events. Sides are panel colours.
- There is no broadcast banner; centre messages belong to the spectated player's HUD.
  `read_banner` returns None.

## Results

- Mid Boss: 8/8 claims on the right side (4 dev, 4 held out), claim seen 4.5–10 s after the
  API time; Mid Boss kill line read 7/8 (all right side, 0–1 s delay); the miss is held-out
  109130915 at 1560 s (orange wall behind the feed). Only one of the eight is a steal.
- Kills, held out (frozen reader): precision 0.93 / 0.89, recall 0.86 / 0.91, sides 105/105.
  After a lane-badge rule written because of the held-out failure (threshold set on dev):
  precision 0.88 / 0.85, recall 0.98 / 0.98, sides 117/117. Dev: precision 0.90 / 0.91,
  recall 0.98 / 0.94.
- Heroes (known 18 heroes): held-out victim 72/91, killer 81/94; dev leave-one-game-out victim
  37/38, killer 52/56. 5 of the 24 held-out heroes are unknown and always wrong.
- Revives: the engine's extra deaths are followed by a feed "REVIVED!" line in 10 of 19
  cases; the other 9 are mostly in the last seconds of a game.
- Latency: median ~3 ms, CPU p95 ≤ 6 ms per 1080p frame (wall p95 35–40 ms under load ~200).

## For the lead

- Add `extra={"killfeed": (0, 200, 480, 700)}` to `DLNS_2026` (the module defaults to it).
- Engine: run `FeedTracker`, count events with ≥ 2 frames; Mid Boss claim side = majority of
  `rejuv_claimed` lines in the 60 s after a `mid_boss/killed` line (or alone); `revived` lines
  mark the preceding portrait death of that side as a revive.
- Pass `heroes=` (contract §6.1) once a draft/portrait reader exists.

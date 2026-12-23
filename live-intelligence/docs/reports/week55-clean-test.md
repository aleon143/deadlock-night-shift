# Week 55 NA Challenger: a broadcast used for no fit (2026-12-20)

Night Shift #55 NA Challenger VOD (`XvxxODx2enQ`, 63 min), one game: match 104761941. This
broadcast was never scanned before, and nothing in the readers, the engine or the model was
changed for it. It runs the current HUD (`dlns_2026`), like the broadcasts tuned on. Truth is
`label_source = api`. DLNS match data originates from the dlns-stats community project.

**One game is a small sample.** It shows whether the readers carry over to a new broadcast, not
a precise accuracy figure. The match is in the DLNS validation split, which was used to choose
the model's settings, so the outcome scores below (log loss) are not held out from the model.
The reading measurements (engine against API values) do not depend on that.

How it was run: `tools.scan` at 1 fps, with strips and the portrait, kill-feed and scene
extras, then `tools.enrich` with no flags, as for week 52 (`week52-clean-test.md`). Then
every measurement script with `--games XvxxODx2enQ:104761941`.

## Results

| Measure | Week 55 (unseen) | Ten scanned games |
|---|---|---|
| Kills one to one (`kills_one_to_one.py`) | 47 of 51 matched, 1 extra, 4 missed | 562 of 569, 1 extra |
| Alive: exact / within ±1 (`alive_accuracy.py`) | 93.4 % / 99.5 % | 93.3 % / 99.6 % |
| Alive, titan-loss window left out | 94.1 % / 99.7 % | 93.7 % / 99.8 % |
| Alive: runs of 2+ off, longest (titan window out) | 6 runs, 4 s | 50 runs, 4 s |
| Deaths / respawns shown, median lag | 3 s / 3 s | 2 s / 3 s |
| Multi-death fights, depth exact | 3 of 3 | 34 of 42 |
| Badge misses (`badge_misses.py`, before the API's end) | 0 (5 badged portrait-seconds, all read dead; 10 more after the end, all dead) | 0 before and after D43 (the 20 first counted were after the end) |
| Souls, difference: median / max (`souls_accuracy.py`) | 227 / 770 | 301 / 4,382 |
| Win probability, video vs API: median / max | 1.6 / 5.6 points | 1.6 / 24.4 points |
| The same, at the same tier | 0.55 / 1.5 points | |

The win probability uses model v5 at the 9 API snapshots. The video side ran at tier 2 at all
9. Log loss on those snapshots: API 0.406, video 0.411.

- **Kills.** 92 % matched one to one, against 99 % on the tuned broadcasts and 89 % on week 52
  when it was first tested. The misses have not been checked by eye. By
  `kill-sensitivity.md`, one side off by 3 kills moves the probability by 1.1 points at
  the 90th percentile if the kills are older than 180 s, 2.5 if they are recent.
- **Alive and souls.** Both match the tuned games. The alive reader and the souls estimate
  were built from display rules and checked on ten games, and they hold here.
- **Structures were not read.** The minimap reader gave no structure counts (0 of 18
  side-snapshots for guardians, walkers and base), so the video side never reached tier 3.
  Mid Boss claims matched on 17 of 18. Whether this broadcast's minimap differs, as weeks 40
  and 52 did, has not been checked yet.

  **Update (D45, `docs/readers/minimap.md`):** it uses the round map of weeks 40 and 52. With a
  geometry for that map, measured on week 52 only, this game reads 16 of 16 structure losses
  (patron excluded) with none invented, the counts equal the API's on 54 of 54
  side-snapshots, the video side is at tier 3 on all 9 snapshots, and the median distance
  from the API-input probability goes from 1.57 to 0.64 points (max 5.6 to 2.2).

## Conclusion

On a broadcast it was never tuned on, the reading pipeline does about as well as on the ten
it was built on, for alive, souls and the win probability. Kills drop from 99 % to 92 %
matched, and the minimap gave nothing until the round-map geometry (D45; it now reads every
structure loss here). With one game, the kill result is the one to follow up: look at the 4
missed and 1 extra kill by eye.

Reproduce (after `tools.scan` and `tools.enrich` as above):

    uv run python scripts/kills_one_to_one.py data/scans/XvxxODx2enQ 104761941
    uv run python scripts/alive_accuracy.py --games XvxxODx2enQ:104761941
    uv run python scripts/souls_accuracy.py --games XvxxODx2enQ:104761941
    uv run python scripts/badge_misses.py --games XvxxODx2enQ:104761941
    uv run python scripts/tier3_on_video.py --only-extra --extra XvxxODx2enQ:104761941

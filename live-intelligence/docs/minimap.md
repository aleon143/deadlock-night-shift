# Minimap: which structures are standing

Code: `src/dlns_live/vision/minimap.py` (reader + tracker), `minimap_model.json` and `minimap_model_round.json` (positions,
colours, thresholds), `tools/eval_minimap.py` (crop extraction and scoring), tests in
`tests/minimap/`. Every number below was measured on 2026-12-19 against the API payloads in
the dashboard archive (`match_info.objectives[].destroyed_time_s`); the truth source is `api`
throughout and nothing was hand-labelled.

## What the minimap shows

The minimap crop (full-frame box x 1500..1900, y 630..1060) is a fixed overlay: icons do not
move, and the layout is pixel-identical on the two broadcasts examined (`kSoLtekXbKk`, week 59
NA finals; `qp0mpcj7qYs`, week 58 EU finals). Sapphire (blue) is at the top, amber (gold) at
the bottom.

- An icon is drawn in its owner's colour. It **drains from the top** to a dark shade of the
  same hue as the structure loses health, flashes red while under attack, and disappears when
  the structure is destroyed.
- Lane lines run through the icons and stay after a structure is gone; in the base the centre
  line is 5 px wide. Trooper waves are blobs of team colour that collect where a guardian was.
- Hero portraits (about 22 px, ringed in their team colour), pings and ability effects cover
  the icons, most of all in the seconds around a destruction.

## Icon to structure mapping (established from data)

Each icon position was scored over a whole game and the time it vanished was compared with
the API destruction time of every objective. All 22 non-patron icons were seen destroyed at
least once across the four games, each within the timing errors listed below of exactly one
API objective, so tier and lane are verified for every one of them.

| Icon (reference crop 400x430) | Structure | Key | `team_objective_id` |
|---|---|---|---|
| Small solid diamond, outermost on each lane | Guardian | `<side>:guardian:left\|center\|right` | 1, 3, 4 |
| Large diamond with a dark centre | Walker | `<side>:walker:left\|center\|right` | 5, 7, 8 |
| Medium solid diamond next to the base | Base guardian | `<side>:base_guardian:left\|center\|right` | 12, 14, 15 |
| Two small hollow diamonds beside the patron | Shrine | `<side>:shrine:0\|1` | 10, 11 |
| Diamond inside the half-ring at the map edge | Patron | `<side>:patron` | 0 (9 = first phase) |

`<side>` is the owner (`amber` = API team 0, `sapphire` = team 1). Lanes are as drawn: API lane
1 is left, 3 centre, 4 right, for both teams (the dashboard's convention, confirmed here).
Shrine index 0 is `TitanShieldGenerator1` (id 10) and is the **right-hand** icon on screen for
both sides; index 1 (id 11) is the left-hand one. Evidence: amber in match 112691800 (left icon
gone at about 1618 s, API id 11 = 1615 s; right at about 1672 s, id 10 = 1669 s); sapphire in
109111762 (ids 10 and 11 are 292 s apart) and in 112714806 and 109130915.

The patron icon does not change before the game ends (id 9, the first patron phase, fell at
1681 s in 112691800 and the icon was unchanged at 1691 s), and the minimap leaves the screen
with the game, so **patron destruction cannot be read**; it is the end of the game.

## Method

`MinimapReader.read(crop)` is stateless. The crop is rescaled to 400x430 if needed. Per
structure, inside the icon's diamond (centre and half-diagonal from the model file):

- `score`: fraction of pixels with the owner's hue (amber H 10..28, sapphire H 105..122, S >=
  80, V >= 45, OpenCV HSV). Before counting, the colour mask is opened with a radius-3 diamond,
  which keeps icon-sized blobs and removes lane lines.
- `dim`: fraction with the owner's hue in the drained or under-attack shades (too dark or
  reddish to count as `score`).
- `busy`: fraction that is bright (V >= 100) or saturated (S >= 80 and V >= 60).

`present` is `True` when `score >= 0.75`; `False` when `score + dim <= 0.30` and `busy <= 0.50`
(the spot shows plain map background); otherwise `None` (covered, or a low-health icon).
During tuning on games 1 and 2, frames of a standing structure that scored low because
something covered it had `busy` >= 0.57 at the 1st percentile (n = 375 structure-frames), while
destroyed spots had a median `busy` of 0.23 (n = 17,823).

`is_minimap_visible` checks the two base half-rings (one at least half blue/gold, the other at
least a quarter); when it fails, every structure is `None`.

`StructureTracker` measures evidence in **seconds, not frames**: each frame is worth the time
since the previous `update` call, capped at 1.5 s, so the result does not depend on the
sampling rate or on dropped frames (review r1 finding 3: with frame counts tuned at 1 fps, a
1.7 s effect over a standing guardian was an irreversible false destruction at 6 fps). A
structure is armed after 8 s of present readings with no absent reading in between, then
declared destroyed when 10 s of the last 12 s of informative readings (`None` ignored) were
absent. Destroyed structures never return. An event carries two times: `time_s`, the first
absent frame of that window (a retrospective estimate of when it fell), and `declared_s`, the
frame at which the event was emitted. **Live latency is the declaration time.**

Late join: a tracker that starts mid-game cannot know what fell earlier. Its loss counts are
`None` until every structure behind a count is armed, declared destroyed, or has read absent
for 30 s without one present reading ("lost before join", listed in
`tracker.lost_before_join`, no event emitted unless `emit_late_join=True`).

## Results

Crops at 1 fps of every in-game frame; game clock from OCR samples (`obs.jsonl` or
`clock.jsonl`). "Detected" means declared no earlier than 5 s before the API time; anything
earlier, or a declaration for a structure the API says never fell, is a false destruction.
Two timing errors are given, both minus API `destroyed_time_s`: "first absence" (the event's
`time_s`, known only in hindsight) and "declared" (`declared_s`, when a live consumer learns of
it). Every row of the tool's JSON output carries `label_source: "api"`. Per-frame accuracy leaves out frames
within 3 s of a destruction; "abstained" is the share of structure-frames read as `None`.

Thresholds were tuned on the two development games. The held-out games were scored once, after
the thresholds were frozen.

Timing cells are median / p90 / max.

### Development: `kSoLtekXbKk`, matches 112691800 and 112714806 (3,435 frames, 1 fps)

| Tier | Destroyed (api) n | Detected | False destructions | First absence | Declared (live) | Frame accuracy (decided) | n decided | Abstained |
|---|---|---|---|---|---|---|---|---|
| guardian | 12 | 12 | 0 | +12.5 / +18.8 / +22 s | +27.5 / +36.8 / +40 s | 0.9835 | 16,161 | 21.3% |
| walker | 9 | 9 | 0 | +5.0 / +9.6 / +12 s | +19.0 / +26.4 / +28 s | 0.9993 | 18,644 | 9.3% |
| base_guardian | 5 | 5 | 0 | +4.0 / +21.0 / +31 s | +18.0 / +36.0 / +40 s | 0.9995 | 20,167 | 2.0% |
| shrine | 4 | 4 | 0 | +5.0 / +5.0 / +5 s | +14.0 / +16.8 / +18 s | 0.9999 | 13,452 | 1.9% |
| all but patron | 30 | 30 | 0 | +5.0 / +17.2 / +31 s | +20.5 / +35.2 / +40 s | 0.9957 | 68,424 | 9.2% |
| patron | 2 | 0 | 0 | - | - | 1.0000 | 6,842 | 0.3% |

### Held-out: `qp0mpcj7qYs` (different broadcast), matches 109111762 and 109130915 (3,447 frames, 1 fps)

| Tier | Destroyed (api) n | Detected | False destructions | First absence | Declared (live) | Frame accuracy (decided) | n decided | Abstained |
|---|---|---|---|---|---|---|---|---|
| guardian | 12 | 12 | 0 | +7.5 / +18.9 / +21 s | +20.0 / +31.9 / +33 s | 0.9905 | 17,024 | 17.4% |
| walker | 5 | 5 | 0 | +5.5 / +28.0 / +30 s | +18.0 / +38.6 / +39 s | 0.9999 | 19,848 | 3.9% |
| base_guardian | 5 | 5 | 0 | +11.0 / +18.4 / +22 s | +41.0 / +50.8 / +56 s | 0.9988 | 19,824 | 4.0% |
| shrine | 4 | 4 | 0 | +4.5 / +5.0 / +5 s | +14.0 / +18.9 / +21 s | 1.0000 | 13,423 | 2.4% |
| all but patron | 26 | 26 | 0 | +5.8 / +21.5 / +30 s | +21.0 / +40.0 / +56 s | 0.9973 | 70,119 | 7.3% |
| patron | 2 | 0 | 0 | - | - | 0.9999 | 6,825 | 0.9% |

Held-out per-frame confusion (all but patron): standing and read present 56,451; standing and
read absent 5; destroyed and read present 181; destroyed and read absent 13,482; abstained
while standing 1,004; abstained while destroyed 4,530. Structures that never fell: none was
declared (18 on the held-out games, 14 on the development games). The time-based tracker gives
the same events at 1 fps as the frame-count tracker it replaced.

### Held-out at 2 fps (the live default): same two matches, 6,890 frames

Crops re-extracted at 2 fps, same reader and tracker, nothing retuned.

| Tier | Destroyed (api) n | Detected | False destructions | First absence | Declared (live) |
|---|---|---|---|---|---|
| guardian | 12 | 12 | 0 | +4.8 / +17.9 / +22 s | +21.0 / +32.8 / +34 s |
| walker | 5 | 5 | 0 | +5.5 / +28.1 / +30 s | +19.0 / +39.0 / +40 s |
| base_guardian | 5 | 5 | 0 | +11.0 / +20.2 / +25 s | +41.5 / +59.4 / +71 s |
| shrine | 4 | 4 | 0 | +4.2 / +5.2 / +6 s | +14.2 / +19.8 / +22 s |
| all but patron | 26 | 26 | 0 | +5.2 / +23.0 / +30 s | +21.8 / +40.8 / +71 s |

The earliest first-absence time was 4 s before the API time (inside the 5 s tolerance).

### Late join

Extra trackers were started at game times 300, 500, ..., 1500 s (7 per game) and their six
loss counts compared with the API counts 60 s later (`--join-at`). A count that differs only
because a structure fell during those 60 s is "pending" (ordinary detection latency).

| Set | Join points | Counts known after 60 s | Correct | Pending | Wrong |
|---|---|---|---|---|---|
| Development (2 games) | 14 | 70 of 84 | 67 | 3 | 0 |
| Held-out (2 games) | 14 | 71 of 84 | 70 | 1 | 0 |

The counts still unknown after 60 s are guardian counts where a spot was covered or busy the
whole time. The arming time (8 s without an absent reading) was chosen on all four games:
with 3 s, trooper waves on a destroyed guardian's spot armed it as standing and 5 of 168
counts were wrong (3 development, 2 held-out). So the late-join numbers are not held-out.

### Not independent: second showing of match 112714806

The stretch of `kSoLtekXbKk` at video 7120..8880 s, which looked like a third game, is match
112714806 shown again (on-screen ID, the 44 s pause at clock 0:10, and 15 of 15 detected
destruction times fit that payload; the next best archive match fits 6). Scored separately:
15 of 15 detected, 0 false, median +6 s, p90 +20 s (1,734 frames). It adds no independent
evidence and is not counted as held-out.

### Reading the numbers

- No false destruction in four games. The longest run of "absent" readings on a standing
  structure was about 2 s (the tracker needs 10 s of 12 s); the margin also covers low-health
  icons, which these games did not exercise.
- Live latency is the "declared" column: a median of about 21 s and up to 56 s after the API
  time. Roughly 10 s of that is the tracker's own evidence requirement.
- Timing is late, never meaningfully early (earliest: -3 s). About +5 s is systematic: the
  icon outlasts the API time by 4 to 5 s. The rest is occlusion: heroes stand on a structure
  when it dies, so guardians take a median of 8 to 13 s.
- Before the first tuning round, game 2 with game-1 thresholds gave 13 of 15 and missed the
  centre base guardian (the lane line kept its score at 0.4). The mask opening fixed that; this
  is why game 2 counts as development.
- `read()` took a median of 1.4 ms and a p99 of 2.1 to 2.5 ms per frame on the M1 Pro while
  other jobs were running (load average above 8).

### Reproduce

```sh
uv run python -m dlns_live.tools.eval_minimap extract data/footage/vod/qp0mpcj7qYs.mp4 \
    --start 960 --duration 2040 --out data/minimap/qp0mpcj7qYs
uv run python -m dlns_live.tools.eval_minimap eval --crops data/minimap/qp0mpcj7qYs/map \
    --clock data/minimap/qp0mpcj7qYs/clock.jsonl --match 109111762 --video-range 960 3000
```

Result files: `data/minimap/eval_*.json` in the lead's worktree (git-ignored).

## Round map of the regular season (D45)

Weeks 40, 52 and 55 show an older, round minimap: the same 24 structures, drawn elsewhere
(the finals geometry read them as absent, which D37 caught). `minimap_model_round.json` holds
its geometry: positions from the median of 300 early crops of `N1SiFHm7XiA` (week 52, game
clock 12 to 312 s), colour blobs of the reference colours, sizes and thresholds as the finals
map. `MinimapReader.load_default()` now returns a `MultiMinimapReader` with both geometries.

**Choosing the geometry.** Each geometry scores a frame by the mean fill of its two base
arcs. One frame decides badly: while a hero or the broadcast's souls bar covers one arc, the
other geometry can score higher, and reading with the wrong one called whole bases destroyed
(the first version declared 9 to 11 structures lost at once in four of six games). A
broadcast keeps one map, so the choice is sticky: a running average of each geometry's fill
over the frames where a minimap shows (weight 0.05 per frame, about 20 frames), and the frame
is read with the higher average. `reset()` forgets it. On the finals scans the round geometry
never wins (the arcs differ by 0.6 in fill), so finals results are unchanged.

**Results** (`tools.eval_minimap eval`, label_source api; patrons left out, since the game
ends with them). "Declared" is when the tracker reports the loss; "early" a first absence
more than 10 s before the API time.

| Games | Role | Destroyed | Declared after the API time | Early | Invented | Declared delay (median) |
|---|---|---|---|---|---|---|
| Week 40 (`dzTBAt8Ec7c`, 3 games) | not used for the geometry | 44 | 44 | 1 first absence 12 s early, declared 10 s late | 0 | 18-19 s |
| Week 52 (`N1SiFHm7XiA`, 3 games) | geometry measured here | 49 | 48 | 1 (below) | 0 | 17.5-21 s |
| Week 55 (`XvxxODx2enQ`, 104761941) | unseen | 16 | 16 | 0 | 0 | 21.5 s |

The early one is a drained icon. In 100502891 amber's left guardian is drawn from 178 s to
483 s as a dark diamond with a thin outline and a sliver of fill: on this map the lost health
is drawn dark, not in the dim shade of the finals map, so the icon reads as plain background
and was declared lost at 257 s, 226 s early. An outline test did not separate it from a
destroyed spot (lane lines leave the same colour there). The D37 floor (guardian 111 s) does
not catch it.

The table above counts declared losses, which the tracker debounces. Single frames do read
wrongly now and then. Shrines are hollow icons on this map and abstain on 37 to 43 % of
week-52 frames (2 to 3 % on weeks 40 and 55). Of the decided shrine frames, week 52 read 13
standing shrines absent and 7 lost shrines present, against 14,549 read correctly; week 40
6 and 13 against 24,330; week 55 6 and 5 against 8,744 (`frames` in
`data/eval/minimap_round/<match>.json`; label_source api). None of
them led to a shrine loss declared before its API time.

End to end (`scripts/tier3_on_video.py`, model v5, label_source api; rerun after the Codex late
r1 fixes, which give the 180 s snapshots a souls gain and so tier 2), the snapshots the video
side had at tier 2 without the minimap reach tier 3 on 37 of 41. The four that do not are the
180 s snapshot of 100502891 and three of 100521177, where structure state is not yet complete.

| Match | Tiers (no minimap -> minimap) | Median distance from the API-input probability | Max |
|---|---|---|---|
| 85214988 | 2 on 8 -> 3 on 8 | 3.45 -> 1.98 points | 8.3 -> 5.7 |
| 100502891 | 2 on 7 -> 3 on 6, 2 on 1 | 1.13 -> 2.32 | 7.3 -> 3.5 |
| 100512229 | 2 on 8 -> 3 on 8 | 1.34 -> 0.55 | 3.0 -> 2.4 |
| 100521177 | 2 on 9 -> 3 on 6, 2 on 3 | 6.12 -> 2.68 | 24.4 -> 21.6 |
| 104761941 (unseen) | 2 on 9 -> 3 on 9 | 1.57 -> 0.64 | 5.6 -> 2.2 |

85225088 and 85234319 stay at tier 1 (their limit is elsewhere), and the four finals games
are identical to before. Structure counts (guardians, walkers, base) equal the API's on
34 of 36 to 54 of 54 read side-snapshots per game; Mid Boss is unchanged. The 100502891
median rises with the early guardian above.

**Replays (Codex late r1 #1).** The geometry evidence learns only from frames the engine
accepts as live (`commit()` after `StructureFeed.live`); replay frames of another map are
read but teach nothing, so they cannot switch the geometry of the live game. Each
observation stores its frame's arc fills (`minimap_fills`), and a rebuild from the store
commits them again, so a resumed pipeline reads with the same geometry as an uninterrupted
one (Codex late r2 #1: without this, a resume at 9142 in `dzTBAt8Ec7c` declared amber's patron
lost).

**One tracker per match, not per key (Codex late r5 #1).** A match first seen without its
ID gets a provisional key, renamed when the ID is read. `StructureFeed` keeps its tracker
across that rename and starts a new one only for another match; resetting on the rename had
counted the same structures twice (85214988: 2 amber walkers lost against the API's 1).
Structure counts in features and published state are as of the tick's clock: a loss
confirmed at a later second is left out after the clock steps back (Codex late r5 #6).

## Limits and what is not verified

- **Low-health structures.** An icon drained below about 30% that is neither attacked nor
  covered could read as absent. It did not happen for 10 frames in a row in these four games
  (the lowest unoccluded reading of a standing structure was a guardian at about a third of
  its health, read as `None`), but a walker left at a sliver of health for a long time is
  plausible and untested.
- **`is_minimap_visible`** was only checked on the frames at hand: true on 99.7% of in-game
  frames (the exceptions are the first seconds, before the minimap is drawn) and false on all
  34 non-game crops saved during extraction. A wider sweep of non-game footage (one frame
  every 40 s of `kSoLtekXbKk`) was stopped part-way for time; up to that point its only
  disagreement with the HUD check was the pre-game frame at video 927 s.
- Two maps (finals and round, D45), both at 1080p. Another layout, resolution or minimap
  scale needs new positions in a model file. Rescaling was tested only on a
  resized fixture.
- Amber's shrine order rests on one game (112691800); amber lost no shrine in the other three.
- The clock mapping during a pause is approximate (nothing is destroyed during one).
- Evaluated at 1 and 2 fps on full games; 6 fps only on the 24 s regression sequence.

## Mid Boss, Rejuvenator and Soul Urn (investigated, not implemented)

Evidence images are in the lead's worktree under `data/minimap/evidence/` (git-ignored).
Observations are from match 112691800; API `mid_boss`: killed at 974 s (claimed by team 0)
and 1454 s (claimed by team 1).

- **Mid Boss alive or dead, minimap** (`midboss_minimap_g1.png`): a yellow winged icon sits at
  the map centre (about x 200, y 216 in the crop) while the boss is alive and becomes a dark
  disc after a kill. A yellow-pixel test on that disc read "alive" until the first kill, dark
  from about 1030 s, yellow again around 1390 to 1430 s (974 + 420 = 1394) and dark after
  1470 s. The moment of the kill itself is hidden: all ten portraits are on the spot.
- **Mid Boss kill time, top strip** (`midboss_top_g1.png`): a respawn countdown appears under
  the game clock at the kill: `7:00` at clock 16:14 (= 974 s) and `6:00` at 24:15 (1454 s is
  24:14). Reading that timer by OCR would give the kill time to about a second. This looks
  like the better source.
- **Rejuvenator owner, top strip**: yellow winged icons (one to three) appear under the soul
  bar of the claiming side about 4 to 10 s after the kill and stay for at least 40 s: under
  amber's bar after the first kill (team 0) and under sapphire's after the second (team 1).
  Matches the API in both cases; n = 2.
- **Soul Urn** (`urn_minimap_g1.png`, `urn_top_g1.png`): on the minimap a teal urn icon follows
  the carrier and a glowing urn outline marks a fixed spot at the map edge (teal, once red).
  In the top strip a small teal urn appears under the carrier's portrait. What red means and
  how a delivery looks were not established; the API payload has no urn events to check
  against.

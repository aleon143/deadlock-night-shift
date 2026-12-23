# Kill feed reader (`vision/killfeed.py`)

Reads the DLNS 2026 broadcast kill feed into `FeedEntry` lines (contract §6.3) and follows
each line across frames (`FeedTracker`). Every number below is from
`tools/eval_killfeed.py`, scored against the match payload found through the on-screen match
ID (`label_source = api`). Games 109111762 and 109130915 (EU finals, `qp0mpcj7qYs`) are held
out; see "Held-out discipline" for the one rule added after looking at them.

## What the broadcast shows

The feed is top-left, starting at y ≈ 220 (1920x1080), one line every ~58 px, up to ~6
lines; a line stays ~5–9 s and slides up as older lines leave. Every line starts at the frame
edge with a panel in the acting side's colour (amber = orange, sapphire = blue):

| Line | Look | `kind` / `detail` |
|---|---|---|
| Kill | [killer icon, NAME, assist icons, bounty] + [VICTIM NAME, victim icon] in the victim's colour | `kill` / `kill` |
| Objective | same shape; second panel starts with a round lane badge (G/B/Y), "GUARDIAN"/"WALKER" + structure icon | `objective` / `guardian`, `walker`, `objective` |
| Mid Boss killed | panel of the side that **killed** it + white "MIDBOSS" + grey/teal boss icon | `mid_boss` / `killed` |
| Rejuvenator claimed | one panel per player of the **claiming** side + gold ankh right after it | `mid_boss` / `rejuv_claimed` |
| Rejuvenator revive | panel + white "REVIVED!" + gold ankh | `other` / `revived` |
| Urn | panel + cyan urn (pick-up); "RETURNED!" + urn (delivered) | `other` / `urn`, `objective` / `urn_returned` |
| Soul bag | panel + "STOLEN!" + green "340" + "SOUL BAG" | `other` / `soul_bag_stolen` |
| Rift | panel + "RIFT SECURED!" + green ring | `objective` / `rift_secured` |

`killer_faction` is the first panel's side for every kind (killer, claimer, reviver, urn
carrier). The urn carrier's panel glows cyan; the reader counts glow toward finding the line,
never toward its side.

**Banners:** the broadcast draws no centre-screen announcement. The centre messages seen on
air ("BOON RECEIVED", "Extra Slot Unlocked", "Hold to claim Rejuvenator") are the spectated
player's own HUD (checked by eye on 11 full frames around the two Mid Boss kills of
112691800 at 974 s and 112714806 at 1072 s) and do not say which side acted. `read_banner` therefore always returns None;
the Mid Boss, Rejuvenator and walker events come from the feed.

## Method

1. Crop `FEED_BOX = (0, 200, 480, 700)`, HSV, masks for amber and sapphire panel colour.
2. Lines = runs of rows where panel colour (or urn glow) fills ≥ 28 % of x 44–150, with a
   name band (≥ 5 rows at ≥ 50 %), panel colour around the icon at the frame edge, and a first
   panel ending at x 100–330. A second panel of the other colour starting at the first one's
   end makes a two-panel line.
3. Two-panel line: a Hough circle (r 7–13 px) at the start of the second panel = lane badge →
   objective; otherwise a kill. On the development games 1 of 1,589 kill-line frames and 297
   of 355 objective-line frames showed a circle (Hough threshold chosen from 10/14/18).
4. One-panel line: colour rules on the area right of the panel (gold ankh, white text width,
   teal, cyan, light-green bounty box), see `_classify_tail`.
5. Hero icons: 40x40 crops at the killer panel's left and the victim panel's right end;
   descriptor = HOG of the 32x32 grey icon + hue x saturation histogram of non-panel pixels;
   multinomial logistic regression (`killfeed_heroes.npz`, 18 heroes + guardian / walker /
   other-structure icons) fitted on the two development games. Labels: feed lines paired
   with exactly one API death (victim hero = dead player's `hero_id`, killer hero = player of
   `killer_player_slot`), and objective lines paired with an API structure destruction
   (icon class from `objective_class`, which shares `ml.features`' id table).
   A hero the model never saw is reported as the nearest one it knows (see failure modes).
6. `FeedTracker`: a line joins an open event with the same sides and first-panel width (±12
   px) that is not lower on screen; closes after 3 s unseen. Kind and heroes are votes
   weighted by confidence. Scoring counts events seen on ≥ 2 frames (2 fps).

## Results (2 fps, whole game, every API event observed)

Mid Boss (priority 1). Truth: API `mid_boss` (`team_killed`, `team_claimed`,
`destroyed_time_s`). Delay = first frame showing the line minus `destroyed_time_s`.

| Game | Split | API time | Killed by (API → read) | Delay | Claimed by (API → read, votes) | Claim delay |
|---|---|---|---|---|---|---|
| 112691800 | dev | 974 | sapphire → sapphire | 0.5 s | amber → amber (3) | 10.0 s |
| 112691800 | dev | 1454 | sapphire → sapphire | 1.0 s | sapphire → sapphire (3) | 7.0 s |
| 112714806 | dev | 1072 | amber → amber | 0.0 s | amber → amber (5) | 4.5 s |
| 112714806 | dev | 1559 | amber → amber | 1.0 s | amber → amber (3) | 6.5 s |
| 109111762 | **held out** | 871 | amber → amber | 1.0 s | amber → amber (2 amber, 1 sapphire) | 9.0 s |
| 109111762 | **held out** | 1334 | amber → amber | 1.0 s | amber → amber (3) | 7.5 s |
| 109130915 | **held out** | 1099 | amber → amber | 0.5 s | amber → amber (4) | 6.5 s |
| 109130915 | **held out** | 1560 | amber → **not read** | — | amber → amber (3) | 7.0 s |

8 of 8 claims on the right side; 7 of 8 kill lines read, all on the right side. The missed
line (109130915 at 1560) was on screen (looked at 4 frames): the scene behind the feed is an
orange wall, so the amber panel runs into it and the line is rejected. Only one of the eight
is a steal (974: sapphire killed it, amber claimed), so "claimed ≠ killed" is tested once.
Outside the scoring windows (−3…+60 s) there were 0–1 claim lines per game, so a claim is
best believed only shortly after a Mid Boss kill line.

Kills (priority 2). A detected kill event pairs one-to-one with an API death within
−2…+6 s; the pairing cost uses **time and sides only** (same victim and killer side, then the
delay closest to 1 s). Heroes are never part of it: until review extras-r2 #9 the cost also
rewarded agreeing victim heroes, so the hero accuracy below was scored on pairs selected
with the label being scored. Sides = victim and killer side both right.

| Game | Split | API deaths | Detected | Matched | Precision | Recall | Sides right | Sides right, time-only pairing | Median delay |
|---|---|---|---|---|---|---|---|---|---|
| 112691800 | dev | 47 | 51 | 46 | 0.90 | 0.98 | 46/46 | 44/46 | 0.0 s |
| 112714806 | dev | 53 | 55 | 50 | 0.91 | 0.94 | 50/50 | 50/50 | 0.5 s |
| 109111762 | held out* | 65 | 73 | 64 | 0.88 | 0.98 | 63/63 | 59/63 | 0.5 s |
| 109130915 | held out* | 54 | 62 | 53 | 0.85 | 0.98 | 53/53 | 49/53 | 0.5 s |

\* after the badge rule; frozen numbers before it below. Removing the hero term changed no
count; only the 109111762 median delay moved (0.0 → 0.5 s). "Sides right" is conditional on
a cost that prefers agreeing sides, so it says little on its own; the time-only column pairs
by delay alone and is the fairer side figure. Both side columns count only pairs whose API
death names a killer (109111762 has one without, at 1754: its victim side is right; review
extras-r3 #5).

Hero attribution (`label_source = api`). Only **unambiguous** pairs are scored: the event
can stand for exactly one API death of the same sides inside the window and that death for
exactly one detected event. Crowded windows (another same-side death within the window) are
reported apart, because time and sides alone cannot say which line is whose death there.
Deaths whose hero is among the 18 the model knows; dev numbers are leave-one-game-out
(trained on the other development game).

| Game | Unambiguous / ambiguous pairs | Victim hero | Killer hero | Crowded windows: victim / killer |
|---|---|---|---|---|
| 112691800 (trained on 112714806) | 28 / 18 | 11/11 | 13/13 | 5/7, 7/12 |
| 112714806 (trained on 112691800) | 29 / 21 | 10/10 | 15/16 | 7/10, 13/15 |
| 109111762 held out | 37 / 27 | 17/28 | 22/25 | 8/18, 18/23 |
| 109130915 held out | 32 / 21 | 23/25 | 23/28 | 16/20, 13/18 |

Over unambiguous held-out pairs (unknown heroes included) the victim hero is right 40/69 and
the killer hero 45/68: 19 of the 24 held-out heroes are among the 18 known; the other 5 are
always wrong (reported as a known hero).

Previously published, with hero-assisted pairing and all pairs (not comparable, kept for the
record): known-hero victim / killer 17/18, 22/25 (112691800); 20/20, 30/31 (112714806); 32/46,
45/48 (109111762); 40/45, 36/46 (109130915); all held-out heroes 72/116 and 81/116. Pairing the
same events by time and sides without the ambiguity filter gives held-out known-hero victim
25/46 and 39/45, killer 40/48 and 36/46.

Revives. The engine's extra portrait deaths (`docs/reports/cv-eval.md`): a "REVIVED!" line
of the same side followed within 20 s for 3/3 (112691800), 1/5 (112714806; one at 1566 s
without a revive line, three in the last 25 s of the game or after its end), 4/8 (109111762;
the other four in the last 11 s or after the end) and 2/3 (109130915). So the feed tells
Rejuvenator revives apart from deaths the API counts. None of the unmatched feed kill lines
was followed by a revive line of its victim's side; whether a revived death also shows a kill
line was not established.

Objectives (priority 3). Each guardian/walker line pairs one-to-one with an API structure
destruction of a **compatible type** (guardian line ↔ objective ids 1–4, walker line ↔ ids
5–8; ids from `ml.features`, the training extractor) within −2…+6 s, smallest delay first;
the owner side is scored, not used for pairing (review extras-r2 #13). Base guardians,
shrines, the patron and its shield show no lane badge and are read as kills (part of the
unmatched kill events), so only guardians and walkers can pair.

| Game | Classifier | API destroyed (guardian or walker) | Lines read | Paired | Owner side right | Lines left unpaired |
|---|---|---|---|---|---|---|
| 112691800 | trained on 112714806 | 17 (10) | 15 | 8 | 8/8 | 7 |
| 112714806 | trained on 112691800 | 17 (11) | 12 | 9 | 9/9 | 3 |
| 109111762 held out | packaged | 14 (8) | 10 | 8 | 8/8 | 2 |
| 109130915 held out | packaged | 16 (9) | 11 | 8 | 8/8 | 3 |

The earlier figures (11/17, 8/17, 11/14, 10/16) searched a line for every API destruction
independently: one line could count for two destructions and a walker line for the core
(109111762: 10 lines gave 11 matches; the 1439 line matched 1436 and 1439; the 1763.5 walker
line matched the core at 1758).

**Objective 8 label fix.** `objective_class` used to call objective 8 (a Walker in the API and
in `ml.features`) "other structure" (−3). In training it relabelled 23 icon crops of the two
development games from −3 to −2 (7 in 112691800, 16 in 112714806). Retraining with the old
labels reproduces the packaged `killfeed_heroes.npz` exactly, so the packaged classifier
carries the mislabel. A retrained classifier with the fix
(`$DLNS_LIVE_DATA/killfeed/killfeed_heroes_obj8fix.npz`, leave-one-out `t_g1_obj8fix.npz`,
`t_g2_obj8fix.npz`) gives: objectives paired 9/10, 9/11 (dev, leave-one-out), 8/8, 9/9 (held
out), owner side right in all; held-out unambiguous known-hero victim 18/28 and 23/25, killer
22/25 and 23/28; dev hero numbers unchanged. It is **not** installed as the packaged model:
the engine and other evaluations read the packaged file, so swapping it is the lead's call.
Counts on held-out data after a fix motivated by a review are not a clean held-out
measurement either.

### Held-out discipline

The held-out games were scored once with the reader frozen at commit `86693f1` (objective
vs. kill decided by the icon classifier):

| Game | Precision | Recall | Sides right | Victim hero (known) | Killer hero (known) |
|---|---|---|---|---|---|
| 109111762 | 0.93 | 0.86 | 56/56 | 32/38 | 41/42 |
| 109130915 | 0.89 | 0.91 | 49/49 | 39/43 | 37/42 |

(The hero columns of this frozen run used the old hero-assisted pairing; they are not
comparable with the unambiguous-pair table above and the frozen reader was not re-run.)
Mid Boss numbers were the same as above. The misses were kill lines of heroes the classifier
had not seen called "objective" (diagnosed by looking at 6 held-out frames, and 4 more for
the missed Mid Boss line). The lane-badge
rule replaced that decision; its threshold was set on development games only (table in
Method, step 3), but it was written because of the held-out failure, so the post-badge
held-out rows are not a clean held-out measurement.

## Latency

`tools.eval_killfeed bench`, 600 full 1920x1080 frames, M1 Pro, `read_killfeed` +
`read_banner`, packaged classifier: median 2.8–3.3 ms wall, CPU time p95 5.0–6.0 ms. Wall
p95 was 35–40 ms because the machine ran at load average ~200 during the run (other agents'
ffmpeg decodes); CPU time is the figure to trust until it is re-run on an idle machine.

## Failure modes

- Scene of panel colour behind the feed (orange walls, blue skies): a panel can merge with the
  background and the line is dropped (the 1560 Mid Boss) or its width misread.
- Unseen heroes get a confident wrong id; pass `heroes=` (the game's 12 heroes, contract
  §6.1) to restrict to the faction's six, which removes impossible ids but not the error.
- Track splits: the same line seen again after a gap > 3 s (replays, cuts) or with a
  misread width becomes a second event — most of the unmatched kill events sit within 10 s
  of an API death of the same victim side. Not checked by eye beyond that.
- Late base structures and patron lines have no lane badge → counted as kills.
- Rejuvenator claim lines can be missed in busy teamfights (overlapping effects); the side
  vote uses all claim lines inside the window.
- Only the 2026 DLNS layout at 1080p was seen.

## Interface (as built)

```python
read_killfeed(image, layout=None, matcher="default", heroes=None) -> list[FeedEntry]
FeedEntry(kind, killer_faction, killer_hero_id, victim_faction, victim_hero_id, confidence, box,
          detail="", killer_hero_conf=0.0, victim_hero_conf=0.0,
          killer_icon=None, victim_icon=None, fingerprint=())
read_banner(image, layout=None) -> None          # no banners on this broadcast
FeedTracker(ttl_s=3.0, width_tol=2).update(t, entries) -> new FeedEvents; .finish()
FeedEvent: kind, detail, killer_faction, victim_faction, first_seen, last_seen, frames,
           killer_hero_id, victim_hero_id (votes)
```

`box` is in frame coordinates; `fingerprint` = (kind, detail, killer side, victim side,
killer hero, victim hero, first-panel width // 6, victim-panel width // 6) and is what the
tracker keys on (without kind and heroes). `layout.extra["killfeed"]` overrides `FEED_BOX`.

## Reproduce

```sh
export DLNS_LIVE_DATA=<lead worktree>/live-intelligence/data
uv run python -m dlns_live.tools.eval_killfeed dump  --match 112691800    # feed crops, 2 fps
uv run python -m dlns_live.tools.eval_killfeed train --match 112691800 --match 112714806 \
    --out src/dlns_live/vision/killfeed_heroes.npz
uv run python -m dlns_live.tools.eval_killfeed score --match 109111762 [--heroes] [--json f]
uv run python -m dlns_live.tools.eval_killfeed bench --match 109111762
uv run python -m dlns_live.tools.eval_killfeed verify-source --match 109111762 [--write]
```

The scores in Results are saved as `$DLNS_LIVE_DATA/killfeed/eval/r2_<match>.json` (packaged
classifier), `r2_<match>_logo.json` (dev, leave-one-game-out with `t_g1.npz` / `t_g2.npz`)
and `*_obj8fix.json` (the retrained classifiers).

`dump` needs the scan of the game (`data/scans/...`, for clock alignment and the top-bar
strips) and the recording; crops go to `data/killfeed/<match>/`, and `index.json` records the
recording's fingerprint (`source_fingerprint`). `tools.enrich --killfeed` attaches crops to a
scan only when that fingerprint equals the scan's; an index without one is refused unless
`--allow-unfingerprinted-feed` is given.

The four indexes cached before this existed were tied to their recording with
`eval_killfeed verify-source --match <id> --write`: it checks that the video on disk has the
scan's fingerprint, that the index's frame list equals the one `dump` makes from the scan's
clock alignment, and that 12 crops spread over the game re-decode from the video pixel for
pixel; then it writes the fingerprint into `data/killfeed/<match>/source.json` (index.json is
not rewritten). All four passed: frame lists equal (3,159, 2,877, 3,250, 3,168 frames), mean
absolute pixel difference at most 0.0023 grey levels per sampled crop, fingerprints
`b5f24575d72140c5` (kSoLtekXbKk) and `a78159e3ba45cdcb` (qp0mpcj7qYs).

## Corrected classifier installed (2026-12-19, review extras-r2 #13)

`vision/killfeed_heroes.npz` is now the model retrained with objective 8 labelled as a Walker
(23 icon crops relabelled, 7 in 112691800 and 16 in 112714806). Re-scored from the cached
crops, label_source api (dev games with the corrected leave-one-game-out models):

| Game | Kills matched | Sides right | Victim / killer hero (known, unambiguous) | Objective lines matched, owner right |
|---|---|---|---|---|
| 112691800 (dev) | 46 / 47 | 46 / 46 | 11/11, 13/13 | 9 / 10, 9 |
| 112714806 (dev) | 50 / 53 | 50 / 50 | 10/10, 15/16 | 9 / 11, 9 |
| 109111762 (held out) | 64 / 65 | 63 / 63 (+1 unscored) | 18/28, 22/25 | 8 / 8, 8 |
| 109130915 (held out) | 53 / 54 | 53 / 53 | 23/25, 23/28 | 9 / 9, 9 |

Changes from the previous model: objective lines 8 -> 9 of 10 and 8 -> 9 of 9 (112691800,
109130915); held-out victim heroes 17 -> 18 of 28. Nothing else moved. The label error was
found while looking at held-out results, so these held-out numbers are not a clean test.

## Compact style: week 40 (`killfeed_compact.py`, D35, 2026-12-19)

Week 40 (`dzTBAt8Ec7c`) draws a different feed, and the reader above found 1 kill line in
three games there. Each line is a compact 32 px row starting at x ≈ 70, laid out as killer
panel (name, then the killer icon), assist tiles, a white diamond-and-chevron arrow, then the
victim panel (icon, then name) in the victim's colour. Objective and urn lines have the same
shape, but their second panel (FRIENDLY GUARDIAN or WALKER, TEMPLE GUARDIAN, URN PICKED UP!)
is wider and drawn in green, white, yellow, grey or a side colour.

**Method:**
- Lines are found by matching the arrow, a fixed graphic. The template is cut from one
  frame; the match must score at least 0.72.
- A line also needs the killer side's colour in the panel's left padding (x 71–79).
- A line is a kill only when its second panel starts just after the arrow, is in the
  other side's colour, is at most 240 px wide, and does not start with the word FRIENDLY
  (D40: long player names are as wide as objective panels, which all read FRIENDLY ...).
- Every other line is `other / compact_unclassified`. Objectives and their owners are not
  read from this style, and no hero icons are read.
- "CAPTURED REJUVENATOR" lines (D46, D46a) have no arrow: the name panel, an up-chevron, a
  yellow square (26-28 x 28 px, top 2 px below the line's) and a grey panel. `capture_lines`
  finds the square on the line grid, checks the grey panel after it (164-180 px wide on its
  top or bottom edge, measured past the feed box) and the side's padding, and returns
  `mid_boss / rejuv_claimed` for that side. "SOUL URN RETURNED!" and "URN PICKED UP!" lines
  have the same square but carry the arrow or a narrower panel (147-161 px). On cached crops
  of the ten games: all 13 week-40/52 claims found on the right side, none on the finals,
  none outside the claim windows (4 urn lines before D46a). The engine gives the claim to the
  last capture of a session (`extras._capture_arrival`).
- The tracker key is the arrow's x position. The killer panel's own end jumps when the
  1–3 px gap to the first assist tile closes, which split lines into two events at first
  (dev game: precision 0.74 before the change, 0.94 after).
- `read_killfeed` tries this reader first and uses it whenever it returns a line. On week
  40 the full-panel reader read some compact lines as a claim or an objective.

**Style separation:**
- On finals-style frames the arrow's best match is at most 0.754 (2,137 frames). Rescoring
  the four finals games with this reader on and off gives the same numbers.
- Compact kill lines stay 4–5 s (53 lines), against about 9 s on the finals. The engine's
  witness capacity uses one death per 6 s for compact events (`FEED_LINE_S_COMPACT`).

**Results:** 2 fps. API deaths observed (feed box on screen at the death): 54 of 54, 59 of
60 (the death at 2018 s of 85225088 is not) and 58 of 58. Recall below is over all API
deaths; over observed deaths it is 1.00 on 85225088. 85214988 was used to tune the rules;
the other two games are near-held-out (scored after the last change to this reader, see
below), and the scorer exports them as `held_out` only to keep them out of any fit.

| Game | Split | Precision | Recall | Sides right | Median delay |
|---|---|---|---|---|---|
| 85214988 | dev | 1.00 | 0.98 | 53/53 | 1.0 s |
| 85225088 | held out | 1.00 | 0.98 | 58/58 | 1.0 s |
| 85234319 | held out | 1.00 | 0.98 | 56/56 | 1.0 s |

The held-out games were scored several times while the rules changed, though no rule was
written from looking at their frames. Treat them as near-held-out, not clean.

**Tried and dropped:**
- Requiring panel colour on both the top and bottom edge rows: recall fell to 0.88–0.93.
- Letting a frame with no measurable victim join a kill event of the same killer: recall
  0.94–0.97, engine extras 3 → 5.

For comparison, today's scorer on the finals games with the current reader gives:
- 112691800: precision 0.90, recall 0.98.
- 112714806: precision 0.91, recall 0.94.
- 109111762 (held out): precision 0.88, recall 0.98.
- 109130915 (held out): precision 0.85, recall 0.98.

The 0.93 / 0.89 in the held-out table above came from the reader frozen at `86693f1`.

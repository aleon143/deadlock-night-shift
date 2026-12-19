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
   `killer_player_slot`), and objective lines paired with an API structure destruction.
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

Kills (priority 2). A detected kill event pairs with an API death within −2…+6 s
(cost prefers same victim side and hero). Sides = victim and killer side both right.

| Game | Split | API deaths | Detected | Matched | Precision | Recall | Sides right | Median delay |
|---|---|---|---|---|---|---|---|---|
| 112691800 | dev | 47 | 51 | 46 | 0.90 | 0.98 | 46/46 | 0.0 s |
| 112714806 | dev | 53 | 55 | 50 | 0.91 | 0.94 | 50/50 | 0.5 s |
| 109111762 | held out* | 65 | 73 | 64 | 0.88 | 0.98 | 64/64 | 0.0 s |
| 109130915 | held out* | 54 | 62 | 53 | 0.85 | 0.98 | 53/53 | 0.5 s |

\* after the badge rule; frozen numbers before it below.

Hero attribution on matched kills, deaths whose hero is among the 18 the model knows
(dev numbers are leave-one-game-out: trained on the other development game):

| Game | Victim hero | Killer hero |
|---|---|---|
| 112691800 (trained on 112714806) | 17/18 | 22/25 |
| 112714806 (trained on 112691800) | 20/20 | 30/31 |
| 109111762 held out | 32/46 | 45/48 |
| 109130915 held out | 40/45 | 36/46 |

Over all matched held-out kills (unknown heroes included) the victim hero is right 72/116
and the killer hero 81/116: 19 of the 24 held-out heroes are among the 18 known; the other 5
are always wrong (reported as a known hero).

Revives. The engine's extra portrait deaths (`docs/reports/cv-eval.md`): a "REVIVED!" line
of the same side followed within 20 s for 3/3 (112691800), 1/5 (112714806; one at 1566 s
without a revive line, three in the last 25 s of the game or after its end), 4/8 (109111762;
the other four in the last 11 s or after the end) and 2/3 (109130915). So the feed tells
Rejuvenator revives apart from deaths the API counts. None of the unmatched feed kill lines
was followed by a revive line of its victim's side; whether a revived death also shows a kill
line was not established.

Objectives (priority 3): API structure destructions with an objective line within −2…+6 s
and the owner side right: 11/17, 8/17, 11/14, 10/16 (side right in every one found). Late
base structures and the patron show no lane badge and are read as kills (part of the
unmatched kill events).

### Held-out discipline

The held-out games were scored once with the reader frozen at commit `86693f1` (objective
vs. kill decided by the icon classifier):

| Game | Precision | Recall | Sides right | Victim hero (known) | Killer hero (known) |
|---|---|---|---|---|---|
| 109111762 | 0.93 | 0.86 | 56/56 | 32/38 | 41/42 |
| 109130915 | 0.89 | 0.91 | 49/49 | 39/43 | 37/42 |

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
```

`dump` needs the scan of the game (`data/scans/...`, for clock alignment and the top-bar
strips) and the recording; crops go to `data/killfeed/<match>/`.

# Week 52: a broadcast used for no fit (2026-12-20)

Week-52 NA finals VOD (`N1SiFHm7XiA`), matches 100502891, 100512229 and 100521177. Nothing in
the readers, the engine or the model was tuned on this broadcast. Truth is
`label_source = api`. DLNS match data originates from the dlns-stats community project.

How it was run: `tools.scan` at 1 fps with the vision reader and the portrait, kill-feed and
scene extras, then `tools.enrich` with no flags, so the scan's own feed and portrait readings
are kept. The scan started before the Codex week-40 fixes were merged, so its stored
kill-feed readings come from the reader without the style fix (#13). The engine replay below
uses the merged code.

## Kills one to one

`scripts/kills_one_to_one.py`: each death the engine counts as a kill is paired with an API
death of the same side within 4 s.

| Match | API deaths | Matched | Extra | Missed | Net kill error |
|---|---|---|---|---|---|
| 100502891 | 57 | 49 | 0 | 8 | 8 |
| 100512229 | 47 | 44 | 3 | 3 | 2 |
| 100521177 | 74 | 66 | 2 | 8 | 6 |
| **Total** | **178** | **159 (0.89)** | **5** | **19** | **16** |

On the broadcasts the readers were tuned on, the same score is 218 of 219 (finals) and
167 of 172 (week 40). **The gap is the honest estimate of how the kill count does on a new
broadcast: about 9 in 10 deaths, mostly misses rather than false kills.** The misses have not
been looked at by eye yet.

## Win probability (model v5)

| Match | Tier on video | Median / largest distance to API p | Log loss API / video |
|---|---|---|---|
| 100502891 | 1 on 7 of 7 | 0.032 / 0.133 | 0.660 / 0.602 |
| 100512229 | 1 on 8 of 8 | 0.029 / 0.098 | 0.390 / 0.396 |
| 100521177 | 1 on 9 of 9 | 0.052 / 0.256 | 0.688 / 0.832 |

The API side runs at tier 3, so these distances include the fallback to tier 1: on
100521177 the video side is up to 26 points away, 3 snapshots over 10 points. Every video
snapshot runs at tier 1 (souls and clock):

- **No kill counts.** Two matches are picked up at 0:19 and 0:29 of game time, past the 12 s
  late-join limit, so the engine marks their kill counts incomplete for the whole game. The
  third is picked up at 0:03, but one portrait reads dead (p 0.72) at 0:14 on its first frame,
  which also marks the count incomplete. In the API no DLNS match has a death before 36 s, so
  none of the three lost a real death to this. Changing the rule is an owner decision
  (backlog 1b).
- **No structure counts.** Week 52 uses the older, round minimap, like week 40. The D37
  guard sees base structures "lost" in the first minute (impossible: no DLNS match loses one
  before 526 s) and switches structure state off for each match. A minimap geometry for that
  map is needed (backlog).

Reproduce: `uv run python scripts/tier3_on_video.py --only-extra --extra
N1SiFHm7XiA:100502891 N1SiFHm7XiA:100512229 N1SiFHm7XiA:100521177`.

## After D38 (30 s floor plus API check, 2026-12-20)

The floor applies to all three matches, and the API check holds for each (first deaths at
150, 239 and 274 s). Kills one-to-one is unchanged (159 of 178). Tiers on video:

| Match | Before | After D38 |
|---|---|---|
| 100502891 | 1 on 7 of 7 | **2 on 6 of 7** (median distance 0.032 -> 0.024) |
| 100512229 | 1 on 8 of 8 | 1 on 8 of 8 |
| 100521177 | 1 on 9 of 9 | 2 on 2 of 9 |

The other two still lose their kill count, at 1:16 and 10:13, to false coverage breaks. The
on-screen clock ticks normally through both, but the engine distrusts it for 20 s: the scene
reader calls one stretch a replay, and a one-frame clock hiccup leaves the other unconfirmed
(backlog 1b).

## After D39 (match-ID misreads, 2026-12-20)

The two remaining breaks were match-ID misreads, not replays (D39). With them ignored:

| Match | After D38 | After D39 |
|---|---|---|
| 100502891 | 2 on 6 of 7 | same |
| 100512229 | 1 on 8 of 8 | **2 on 7 of 8** (median distance 0.029 -> 0.011) |
| 100521177 | 2 on 2 of 9 | **2 on 8 of 9** (median 0.051 -> 0.061; video log loss 0.832 -> 0.808, API 0.688) |

Kills one-to-one: 160 of 178, 6 extra, 18 missed.

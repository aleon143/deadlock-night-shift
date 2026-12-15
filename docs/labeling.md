# Labeling spec for broadcast frames

This spec says what to record for each event in a Night Shift VOD so that the frames `tools/extract_events.py` pulls out can be used to train and test the vision side of the project. It covers which team did what, where it happened, and when.

## Teams: one name per team, everywhere

| Label value | Game name | Broadcast HUD | Minimap | API (`match_player`) |
|---|---|---|---|---|
| `amber` | Hidden King | left side, orange/gold | base at the bottom | `Team0` |
| `sapphire` | Archmother | right side, blue | base at the top | `Team1` |

Checked against match 152324662 (Shift #06 APAC map 1): the left side's souls and objectives match `Team0`, and "AMBER SHRINE" falls when the API records `TitanShieldGenerator1` lost by `Team0`.

The script also accepts these aliases and stores the canonical name:

- for `amber`: `team0`, `left`, `orange`, `gold`, `yellow`, `hidden_king`
- for `sapphire`: `team1`, `right`, `blue`, `archmother`

**`team` always means the team that did the thing:** got the kill, destroyed the objective, claimed the rejuvenator, delivered the urn. The script fills in `lost_by` (the other team) itself. For example, if blue destroys amber's walker in the left lane, label it `walker, team=sapphire, lane=left`. The manifest then shows `team=sapphire, lost_by=amber, api_team=Team1`.

## Lanes

**Label the lane by where it is on the broadcast minimap, never from a team's point of view.** `lane` is `left`, `center` or `right` as you see it on screen. Use it for guardians, walkers and base guardians, and leave it empty for everything else.

Why: the minimap never rotates, but the two teams face opposite directions. With amber's base at the bottom, amber looks up the map and sapphire looks down it. So **amber's left lane and sapphire's right lane are the same physical lane** (the left side of the minimap), and vice versa. A label such as "sapphire's left guardian" is ambiguous unless you know which way the labeler was thinking. The side of the screen never is.

| Minimap side (`lane`) | Amber's view (base at the bottom) | Sapphire's view (base at the top) |
|---|---|---|
| left | left | right |
| center | center | center |
| right | right | left |

The script works out the other views itself:

- `lane_owner_view`: the lane as seen from the base of the team that **lost** the objective. Example: amber destroys the walker on the left of the minimap, so the walker was sapphire's and `lane_owner_view = right`.
- `minimap_bottom` (in `maps.csv`, default `amber`): which team's base is at the bottom. **On Night Shift broadcasts amber has always been at the bottom and sapphire at the top, so leave this empty.** It exists only as a safeguard: if a broadcast ever shows the map the other way up, set `minimap_bottom = sapphire` for that map and keep labeling by screen side; the script flips the owner views correctly.

The API numbers lanes 1, 3 and 4, and those numbers name the same physical lane for both teams. So with a fixed minimap, each screen side matches one API lane number: **lane 1 = left, lane 3 = center, lane 4 = right.** This was checked on Shift #06 map 2, where `right_guardian`, `left_walker` and `mid_guardian` (all amber's, so screen side and owner view agree) line up with API lanes 4, 1 and 3.

## Map file (`maps.csv`, one row per map)

| Column | Required | Example | Why |
|---|---|---|---|
| `map` | yes | `1` | Links events to their map |
| `match_id` | recommended | `152324662` | Read from the bottom-right corner (`MATCH: …`); used to fetch API labels |
| `amber_name` | recommended | `AUSKR` | Team names as shown on the HUD |
| `sapphire_name` | recommended | `Team Focus` | |
| `vod_start` | recommended | `00:15:49` | VOD time when the game clock reads 0:00 (or when the game first appears) |
| `vod_end` | recommended | `00:59:10` | VOD time when the map ends |
| `layout` | optional | `dlns_2026_apac` | Which broadcast layout, so screen positions can differ per event |
| `minimap_bottom` | optional | `amber` | Whose base is at the bottom of the minimap (default `amber`) |

`vod_start` and `vod_end` also mark where background frames may be sampled, which keeps out the caster desk, the draft and ads.

## Event file (one row per event)

| Column | Required | Example | Notes |
|---|---|---|---|
| `map` | yes | `1` | Must match a row in `maps.csv` if you use one |
| `timestamp` | yes | `00:31:57` | VOD time when the event happens (the kill or destruction itself) |
| `event_type` | yes | `walker` | One of the types below |
| `team` | yes | `sapphire` | The team that did it (see above) |
| `lane` | for guardian, walker, base_guardian | `left` | `left` / `center` / `right` |
| `game_clock` | recommended | `15:58` | The on-screen clock at that moment; checks alignment with the API |
| `player` | optional | `Bischu` | Who did it, as written in the kill feed |
| `note` | optional | `stolen` | Free text |

**One row per event.** A "trade" (both teams lose a guardian) or a "rift and walker" moment becomes two rows with the same timestamp. That way every row has one type and one team.

### Event types

| `event_type` | `team` is | `lane` | Ends the map? |
|---|---|---|---|
| `kill` | the killer's team | – | |
| `first_blood` | the killer's team | – | |
| `team_wipe` | the team that wiped the other | – | |
| `guardian` | the team that destroyed it | required | |
| `walker` | the team that destroyed it | required | |
| `base_guardian` | the team that destroyed it | required | |
| `shrine` | the team that destroyed it | – | |
| `patron_phase` | the team that pushed the patron into its next phase (API `Titan`) | – | |
| `patron_destroyed` | the team that destroyed it, i.e. the winner (API `Core`) | – | yes |
| `mid_boss` | the team that **claimed** the rejuvenator | – | |
| `urn` | the team that delivered it | – | |
| `rift` | the team that claimed it | – | |

For a stolen rejuvenator (one team kills the mid boss, the other claims it), label `team` as the claiming team and put `stolen` in `note`. The API records both (`mid_boss.team_killed` and `team_claimed`), so this can be checked.

### Your current labels in this format

| Old label | New row(s) |
|---|---|
| `left_outer_guardian` | `guardian, team=?, lane=left` if "left" meant the left of the minimap; if it meant a team's own left, translate it with the lane table above |
| `guardian_trade` | two `guardian` rows, one per team |
| `rift_and_guardian_trade` | `rift` + two `guardian` rows |
| `walkers_destroyed` | one `walker` row per walker |
| `final_walker_and_base_guardians` | `walker` + one `base_guardian` row per guardian |
| `amber_shrines` | `shrine, team=sapphire` (amber's shrines fell, so sapphire did it), one row per shrine |
| `rejuvenators_stolen` | `mid_boss, team=<claimer>, note=stolen` |
| `hidden_king_destroyed_map1_end` | `patron_destroyed, team=sapphire` |
| `urn_contested` | `urn` if it was delivered, otherwise just `note` it |

## What the script adds to every frame (manifest.csv)

| Column | Meaning |
|---|---|
| `path` | Image path, relative to the output folder |
| `event_id` | e.g. `m1_e007`, unique per event; **split train/test by this, by map, or by VOD, never by frame** |
| `sample_kind` | `event` or `background` (no event nearby; a negative example) |
| `map`, `match_id`, `layout` | From the map file |
| `event_type`, `team`, `lost_by`, `api_team`, `lane`, `player` | From the event row (`lost_by` and `api_team` are derived) |
| `lane_owner_view`, `minimap_bottom` | The lane from the losing team's own base, and the minimap orientation used to work it out |
| `team_name`, `lost_by_name` | HUD team names from the map file |
| `event_seconds` | VOD time of the event |
| `offset` | This frame's time relative to the event, in seconds |
| `frame_seconds` | VOD time of this frame |
| `phase` | `before` (offset < 0), `at` (offset = 0), `after` (offset > 0) |
| `game_clock` | Expected on-screen clock for this frame (event clock + offset), if `game_clock` was labeled |
| `note`, `source_video` | |

## Why a window of frames, and which one

The kill feed and on-screen announcements appear just **after** an event and stay up for several seconds. The default window is **2 s before to 6 s after, at 2 frames per second (17 frames per event)**:

- The `after` frames are positives: the kill-feed entry or announcement is visible.
- The `before` frames are hard negatives: the same scene with no event yet. This teaches the model to react to the event and not to the location.
- `--window` and `--fps` change this. More frames per event help less than more events, because frames from one event look alike.

**Background frames** (`--background N`) are random moments at least `--min-gap` seconds from every labeled event, inside `vod_start` to `vod_end`. They teach the "nothing happening" case, without which a detector fires all the time. Aim for at least as many background frames as event frames.

## Review columns (fill in after extraction, optional)

During a quick review pass, add these to the manifest for frames that are unusable:

- `hud_visible`: `n` if a replay, camera cut, caster cam or full-screen graphic hides the HUD
- `bad_label`: `y` if the event isn't actually visible in the `after` frames

## Which vision task uses which labels

| Task | Labels it needs | Where they come from |
|---|---|---|
| OCR of clock, team souls, per-player souls, respawn timers | State at regular intervals | **The API, automatically** (match ID + on-screen clock); no hand labels needed. Planned `--grid` mode. |
| Kill-feed objective detection: type, team, lane | Event frames + background frames | This spec (hand labels), checked against API objective times |
| Rejuvenator icon / mid boss | `mid_boss` event frames | This spec |
| Test set for the win-probability model | Outcome + state over time | The API, from `match_id` |

Hand labels matter most for the kill-feed and icon detectors. For everything else they are a cross-check on the automatic API labels.

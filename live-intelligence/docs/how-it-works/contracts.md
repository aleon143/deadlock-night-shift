# Experimental contracts (v1)

Owned by the lead. Agents do not change this file; they propose changes in their report.
These contracts are private to `live-intelligence/` and unrelated to the dashboard's `contracts/`.

## 1. Sides and teams

| Term | Meaning |
|---|---|
| `amber` | In-game faction Hidden King. API `Team0` / `team: 0`. On Night Shift broadcasts: left of the top bar, gold. |
| `sapphire` | In-game faction Archmother. API `Team1` / `team: 1`. Right of the top bar, blue. |
| screen position | `left` / `right` as rendered. Stored separately; mapped to a side per game by the layout profile, never assumed. |
| team | Competitive organization (registry `team_id`). Changes side between games of a series. |

All model inputs and outputs are **side-based** (`amber`, `sapphire`). Team names are attached
afterwards from per-game evidence (top-bar text, registry row for the on-screen match ID).

## 2. State features (model input)

A flat mapping `str -> float | None`. `None` means "not observed"; a consumer must never
replace it with 0. `<side>` is `amber` or `sapphire`. Everything is as of `game_time_s`; nothing
may use information from later in the game.

| Key | Unit | Tier | API source (training) | Broadcast source (live) |
|---|---|---|---|---|
| `game_time_s` | s | 0 | snapshot time | clock OCR |
| `<side>_souls` | souls | 1 | sum of `players[].stats[].net_worth` at the snapshot | team total (k) or sum of player souls |
| `<side>_kills` | count | 2 | opposing `death_details` with `game_time_s <= t` | opposing deaths seen on portraits |
| `<side>_kills_180s` | count | 2 | same, within `(t-180, t]` | same |
| `<side>_alive` | 0–6 | 2 | players not inside a death interval at `t` | portraits without a respawn timer |
| `<side>_souls_180s` | souls | 2 | souls gained since the previous snapshot scaled to 180 s | engine history, over the snapshots' span: 180 s to 15 min, 300 s after (D44) |
| `<side>_guardians_lost` | 0–3 | 3 | own Tier1 objectives destroyed by `t` | minimap |
| `<side>_walkers_lost` | 0–3 | 3 | own Tier2 objectives destroyed by `t` | minimap |
| `<side>_base_lost` | count | 3 | own base guardians + shrines destroyed by `t` | minimap / announcements |
| `<side>_mid_boss` | count | 3 | `mid_boss` entries with `team_claimed == side` by `t` | announcement / timer |

Tier `n` models use tiers `0..n`. Inference picks the highest tier whose inputs are all present
and reports which tier it used. Lane counts differ between patches (4 lanes before 2025, 3 now):
counts are capped to what the payload contains, and the patch is recorded with each match.

**Incomplete kill count (2026-12-21, [reports/kill-gap.md](../reports/kill-gap.md)).** After a gap
in coverage or a late start the engine gives `<side>_kills` as `None` for the rest of the game,
so no tier above 1 is complete. A bundle may carry models fitted without the cumulative kill
count for that state (`kills_unknown` in the manifest, v6): when neither side's `_kills` is
given, the first of these whose inputs are all present is used:

| Variant | Inputs |
|---|---|
| `structures_k180` | clock, souls, `_alive`, `_guardians_lost`, `_walkers_lost`, `_base_lost`, `_kills_180s` (whole again 180 s after the gap) |
| `structures` | the same without `_kills_180s` |

Without structure state there is no variant and tier 1 is used, as before. A given kill count
is never set aside, and nothing is filled in: the engine's features and `kills_complete` are
unchanged. A bundle without the section (v5 and older) behaves exactly as before.

## 3. Model interface

```python
from dlns_live.ml.inference import load_model, Prediction

model = load_model(path)  # directory with model files + manifest.json
pred: Prediction = model.predict(features)  # features as in §2
pred.p_amber, pred.p_sapphire  # complementary, sum to 1
pred.tier  # tier actually used
pred.model_version  # from manifest.json
pred.missing  # feature keys that forced a lower tier
pred.variant  # None, or the kills-unknown model that gave the probability (§2); tier is then 1
```

`tier` is the highest tier whose inputs are all present. With a variant it stays 1 (the kill
count is incomplete) although players alive and structures were used, so a reader of `tier`
alone never takes such a prediction for one with a complete kill count.

`predict` must be deterministic, need no network, and take under 5 ms on CPU.

## 4. Live state snapshot (engine -> service -> overlay)

JSON object, one per engine tick:

```json
{
  "schema": "dlns-live/state/1",
  "source_id": "yt:kSoLtekXbKk",
  "video_time_s": 1500.0,
  "wall_time": "2026-12-19T09:00:00Z",
  "phase": "in_game",
  "match_id": 112691800,
  "game_time_s": 572,
  "sides": {
    "amber": {"team_name": "NEW LEGACY", "team_id": "new-legacy", "screen": "left",
              "souls": 38000, "kills": 5, "alive": 6},
    "sapphire": {"team_name": "MELEE CREEPS", "team_id": "cloud9", "screen": "right",
                 "souls": 48000, "kills": 9, "alive": 5}
  },
  "win_probability": {"amber": 0.31, "sapphire": 0.69, "tier": 2, "model_version": "..."},
  "confidence": {"clock": 0.99, "souls": 0.97, "match_id": 1.0},
  "health": {"status": "live", "stale_s": 0.4, "fps": 4.0, "reason": null},
  "recent_events": [
    {"event_id": "...", "type": "kill", "game_time_s": 561, "side": "sapphire",
     "victim_side": "amber", "confidence": 0.93}
  ]
}
```

- `phase`: `in_game`, `draft`, `desk`, `post_game`, `replay`, `paused`, `unknown`, `finished` (the end of a recording: one last state after the deaths decided only then, no game clock).
- `health.status`: `live`, `stale` (no trusted frame for > 5 s; overlay must grey out and say
  so), `unreliable` (state failed consistency checks), `idle` (no game on screen).
- Any field may be `null` when not observed. `win_probability` is `null` outside `in_game` or
  when `health.status` is not `live`.
- `win_probability.variant` (`structures` or `structures_k180`) is present only when a
  kills-unknown model gave the probability (§2, §3); `sides.<side>.kills_complete` is then
  false and `tier` is 1. The key is absent otherwise.

## 5. Label provenance

Every label or evaluation row carries `label_source`: `api` (from the match payload, aligned by
on-screen match ID and clock), `manual` (typed by a person), `synthetic` (rendered fixtures),
`weak` (inferred by the pipeline itself), `registry` (the league's own records in
`data/nightshift/`, such as `drafts.csv` from SLMN.GG; read only, added 2026-12-19, D26). They
are never mixed in one reported metric.

## 6. Extensions (2026-12-19, second iteration)

Added after the first model review. Everything here is optional: a consumer must work when
any of it is missing, and the model must fall back exactly as it does for §2 keys.

### 6.1 Pre-game context (known before the game starts)

Passed to the model beside the §2 features as `context`, a mapping that may be empty:

| Key | Type | Training source | Live source |
|---|---|---|---|
| `amber_team`, `sapphire_team` | registry `team_id` or None | `games.csv` | team names on the top bar via aliases |
| `amber_heroes`, `sapphire_heroes` | list of API `hero_id` (6) or None | `drafts.csv` picks | draft screen reader (§6.3) or portrait hero reader |
| `amber_bans`, `sapphire_bans` | list of `hero_id` or None | `drafts.csv` bans | draft screen reader |
| `match_start_utc` | int seconds | match payload | wall clock |

A team rating is computed inside the model bundle from league results of games that
**ended** strictly before `match_start_utc` (start + duration; Codex extras r2 #2); it is never
an input supplied by the caller.

`model.predict(features, context=None, max_tier=None)`; `Prediction` gains
`used_context: tuple[str, ...]`. The shipped model (v5 since 2026-12-19) reads no context (D32); v4 and v3 read only `amber_team`,
`sapphire_team` and `match_start_utc`; heroes and bans were measured and gave no gain
(`docs/reports/model-eval-ablation.md`), so they are passed but unused. The pipeline passes
teams only when the start time is known (archived start of the identified match, or the wall
time of a live capture) and the sides are not in conflict.

### 6.2 New state features (same rules as §2: None = not observed, never 0)

| Key | Unit | API source (training) | Broadcast source (live) |
|---|---|---|---|
| `<side>_souls_top_share` | 0–1 | max player net worth / team net worth at the snapshot | six player soul boxes |
| `<side>_souls_spread` | souls | standard deviation of the six player net worths | six player soul boxes |
| `<side>_dead_s` | s | sum over dead players of respawn seconds remaining at `t` (`death_details`) | respawn countdown on portraits (§6.3) |
| `<side>_rejuv_active` | 0/1 | Rejuvenator buff active at `t`, from `mid_boss` claims and the buff duration | glow on portraits / kill feed (§6.3) |

None of them is used by a shipped tier: each was measured on DLNS validation and gave no
gain (`docs/reports/model-eval-ablation.md`). The engine still computes them, and the video
comparison checks them against the API (`docs/reports/model-on-video.md`). The Rejuvenator
is read from the credit icons under the soul totals, not from a portrait glow.

### 6.3 New observation fields (vision -> engine)

Each reader is its own module and returns plain data; the engine decides what to believe.

```python
# vision/portrait_state.py
read_portrait_state(image, layout) -> {screen: [PortraitState] * 6}
PortraitState(hero_id: int | None, hero_conf: float, respawn_s: int | None,
              respawn_conf: float, rejuv: bool | None, rejuv_conf: float,
              badge: bool = False)   # status badge across the portrait (engine BADGE_HOLD_MAX_S)

# vision/killfeed.py
read_killfeed(image, layout) -> list[FeedEntry]   # entries visible on this frame, top to bottom
FeedEntry(kind: "kill" | "mid_boss" | "objective" | "other", killer_faction, killer_hero_id,
          victim_faction, victim_hero_id, confidence, box)
read_banner(image, layout) -> Banner | None       # centre-screen announcements
Banner(kind: "mid_boss" | "rejuvenator" | "walker" | "patron" | "other", faction, confidence)

# vision/draft.py
read_draft(image, layout) -> DraftState | None    # None when the draft screen is not shown
DraftState(picks={"amber": [hero_id|None]*6, "sapphire": [...]}, bans={...}, confidence,
           screen_picks, screen_bans, faction_of_screen, slot_scores)
# picks/bans are {} when the panel shows no faction colour; the engine then ignores the draft.

# vision/scene.py
classify_scene(image) -> (label, confidence)
# label: in_game | replay | desk | draft | post_game | other
# in-game footage is "replay" only when the replay banner scores >= 0.6; the engine keeps such
# a frame off the live game (D27). Reruns without the banner are left to the clock rules.

# vision/layout.py
detect_layout(image) -> (name | None, score)   # dlns_2026, dlns_2026_01, dlns_2025_08
```

`HudObservation` gains `portraits`, `killfeed`, `banner`, `draft`, `scene` (all default None);
only the lead edits `vision/hud.py`, `engine/` and `pipeline.py`.

## 7. Sessions and restarts (2026-12-21)

A **source ID** names one timeline of stored frames (`observations`, keyed by source ID and
`video_time_ms`).

| Source | ID | A second run |
|---|---|---|
| video file | `file:<content fingerprint>` | resumes after the stored frames (`--fresh` discards them) |
| device | `device:<n>@<session>` | a new session with its own ID, unless `--resume` |
| stream URL | `url:<digest of the address without its query>@<session>` | the same |

`run --resume` (device or stream only) continues a stored session instead of starting one:

- **Which session.** Without `--source-id`: the session of the same device, or of the same stream
  address, whose last frame is the newest. With `--source-id <id>`: that session; it must be of
  the same kind and, for a device, of the same device. A stream named this way may come from
  another address (live addresses are signed anew each time); the run prints a note.
- **Refused**, with the reason and nothing changed: no stored session; another source; `--fresh`
  given too; a video file; a last frame more than 30 minutes old (`RESUME_MAX_GAP_S`); a last
  frame dated after the present with no monotonic clock to measure by.
- **Timeline.** A new capture counts its own time from zero. Its frames are stored at
  `last stored video time + gap + own time since its first frame`, where the gap is the real
  time between the capture of the last stored frame and of the first new one. `video_time_s` in
  snapshots and events of a resumed session is therefore session time, monotonic across
  restarts, and the engine's gap rules (`GAP_BREAKS_KILLS_S` and the others) see the true gap.
  The gap is never less than one frame period, so a new frame never overwrites a stored one.
- **Streams.** A segmented stream can start again with seconds already stored. Its frames are
  left out until the game clock on screen has passed the last stored game second; the rest
  follow by game time, and the state says `idle` meanwhile. Without a game or a readable clock
  the measured gap is used.
- **Clocks.** Each stored frame of a device or stream session updates
  `meta['capture_clock:<source_id>']` = `{video_time_s, wall_s, mono_s}`: the wall clock and
  `time.monotonic()` when the process received the frame (`Frame.captured`). The gap is the
  larger of the two clocks' differences, counting only positive ones (a wall clock set back is
  corrected by the monotonic clock on the same boot; a monotonic clock that started over at a
  reboot is ignored). A session stored before this existed has no such row: the `processed_at`
  of its last frame is used.
- **Origin.** `meta['origin:<source_id>']` = `device:<n>` or `url:<digest>`: what the session
  was recorded from. Missing for older sessions; then the part of the ID before `@`.
- **What is carried over** is what the engine rebuilds from the stored frames, by the same
  replay a file resume uses: matches, kills, events, structures, Mid Boss claims, and the
  probability history of the running match (`StateBus.restore`, sent to no subscriber). Nothing
  is added for the gap. A gap of 12 s or more marks the kill count incomplete as always (§2,
  D49); a game with another match ID, or with a clock that started over, is a new match with
  nothing inherited.
- **Saved state.** Every 20 frames a live session saves the analyzer's state (`checkpoints`, one
  row per session). `--resume` continues from it and the frames stored after it; the result is
  the same as a replay of all frames. It is ignored, and the session replayed in full, when the
  code, registry, corrections, model or settings changed, or when the session had ended.
- **Frames during start-up.** With `--resume` the capture is opened before the readers and
  the model load, and its frames wait in order (`LiveBuffer`, at most 90 frames, about 560 MB;
  beyond that the oldest is dropped and counted). They are processed first, then the newest
  frame only, as on any live source.

Every frame is committed when it is processed (`run.COMMIT_EVERY = 1`, files included): a killed
process loses the frame it was working on and no stored one.

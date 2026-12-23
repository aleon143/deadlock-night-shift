# Agent report: draft reader, scene classifier, older layouts

Branch `research/li-draft`. The details are in [draft.md](../readers/draft.md), [scene.md](../readers/scene.md) and
[layouts.md](../readers/layouts.md). Every number below comes from a command that was run. Provenance
follows contracts §5. Hero card art is from the deadlock-api assets.

## Interfaces as built

- `vision.draft.read_draft(image, layout="dlns_2026", *, matcher=None, min_presence=0.5) -> DraftState | None`
  - `DraftState` fields:
    - `picks` / `bans`: `{faction: [hero_id|None]}`, empty when factions are unknown
    - `screen_picks` / `screen_bans`: `{"left"|"right": [...]}`
    - `faction_of_screen`
    - `slot_scores`
    - `confidence`
    - `complete`
  - `draft_to_dict()` serialises a `DraftState`.
- `vision.scene.classify_scene(image, model=None) -> (label, confidence)`. `features()` is
  public.
- In `vision.layout`:
  - `LAYOUTS` / `PROFILES` registry with `dlns_2026`, `dlns_2026_01` and `dlns_2025_08`
  - `detect_layout(image)`
  - `bar_faction(image, layout)`
  - `LayoutProfile.faction_hsv`

## Changes the lead must make (files I may not edit)

- **hud.py**
  - `bar_faction` should use `layout.bar_faction(image, layout)`, or read
    `layout.faction_hsv`. Without this, amber is missed on older layouts.
    `tools/measure_layout.py scan` monkeypatches it in the meantime.
  - `HudObservation` should gain optional `scene: {label, confidence}` and `draft` fields.
- **scan.py**: `--layout` already resolves the new profiles through `PROFILES`. It needs the
  faction rule above, and optionally `--layout auto` via `detect_layout` on the first HUD
  frames.
- **run.py / pipeline**
  - Call `classify_scene` on every frame (about 4 ms).
  - Call `read_draft` only on non-HUD frames, every 5–10 s (about 3 s each under load,
    0.2 ms when no panel is shown).
  - Keep the last complete draft as `context.*_heroes` / `*_bans`.
  - When the tiles give no faction, map the panels to teams with top-bar team-name OCR.
- **engine**: keep the rerun detection. The classifier calls the rerun of game 2 in_game,
  because it has no banner. Highlights with a banner are a safe extra replay signal.
  Banner score ≥ 0.6 on dev was 66/66 replay frames and 0 of 139 live frames.

## Not done

- No clean single-process latency: the machine had a load average of 86–160 throughout.
- The layout scans were cut short: 403 and 333 live frames instead of full games.
- Week 40 draft validation and dev g2 draft were not run.
- The second replay banner variant is not covered (see scene.md).
- The draft reader cannot read pre-2026 hero art (week 01), nor week 20 bans.

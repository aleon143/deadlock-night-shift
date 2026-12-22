# Build

`build` turns the reviewed registry, the raw match archive and the pinned assets into the DuckDB
analytics database described in [schema.md](schema.md). It is a pure, offline function: the same
inputs give the same tables, and it never opens a network connection (plan §10).

```sh
uv run python -m dlns.build \
    --registry data/nightshift --archive data/archive \
    --heroes data/assets/heroes.json --out data/dlns.duckdb
```

The values shown are the defaults. From Python: `dlns.build.build_database(output,
registry_dir=…, archive_dir=…, heroes_path=…)` returns a `BuildReport`; `dlns.build.main(argv)`
is the command line (exit code 0, or 1 with the reason on stderr).

## Inputs

| Input | Where | Written by |
|---|---|---|
| Registry | `data/nightshift/*.csv` | People, `discover`, `sync` (see [registry.md](registry.md)) |
| Raw archive | `<archive>/<match_id>.json.gz`: the gzipped body of `GET /v1/matches/{id}/metadata` | `sync`; immutable, not in git |
| Heroes | `data/assets/heroes.json` | `tools/refresh_assets.py heroes` |
| Patches | `data/nightshift/patches.csv` | `tools/refresh_assets.py patches`, then a person |
| Steam names (optional, export only) | `data/assets/steam_names.json` | `tools/refresh_assets.py steam-names` |
| Team logos (optional, export only) | `data/assets/teams/` (list: `data/nightshift/team_logos.csv`) | `tools/refresh_assets.py team-logos` |

## Steps

1. Load and validate the registry. Any validation error stops the build.
2. Create an empty database next to the target (`.<name>.building`) from `schema.sql`.
3. Insert the curated tables, `objective_kind` (from `dlns.domain.objectives`) and `hero`.
4. For every game with status `eligible` or `eligible_no_sides`, in match-id order, read its
   archived payload and build the final rows of `match`, `match_side`, `player_match`,
   `snapshot`, `objective`, `mid_boss`, `death` and `pause`.
5. Insert whole tables, parents first. Rows are never updated (DuckDB refuses to update a row
   that a foreign key references).
6. Derive `roster_spell` from the inserted appearances.
7. Close the database and rename it over the target. A failed build removes the scratch file
   and leaves the previous database as it was.

Games with any other status are not read; their archive file may be absent.

## What stops a build

Each message names the game and the file to look at. Nothing is written.

| Problem | Why it is fatal |
|---|---|
| Registry validation error | The registry is the source of truth for what counts |
| Archive file of a counted game is missing (`MissingArchiveError`) | A previously archived match must never silently drop out of the statistics |
| Archive file unreadable, not matching the payload model, or holding another match id | Numbers would be attached to the wrong game |
| Not 6 players per side | Team facts assume it |
| A hero or an account twice in one match | Hero facts are "one row per pick"; a duplicate would double-count |
| Hero id not in `heroes.json` | Refresh the pinned heroes instead of showing a nameless hero |
| Objective id outside the frozen table | An unknown objective could be a guardian; "first guardian" would be wrong |
| Any constraint of `schema.sql` | The schema encodes the remaining assumptions |

## Field rules

`schema.md` lists the source of every column. Rules that are easy to get wrong:

- **K/D/A, souls, last hits, denies, level**: top-level player values, never a stats sample.
- **Damage, healing**: `player_damage` / `player_healing` of the latest stats sample; NULL when
  the player has no sample.
- **Sentinels become NULL**: `abandon_match_time_s` 0 or null, `destroyed_time_s` 0,
  `first_damage_time_s` 0, `time_to_kill_s` −1.
- **Lane**: observed from positions in seconds 60–300 (`dlns.domain.lane_geometry`); NULL when
  no lane holds 60% of that window or the match has no position trail. `raw_assigned_lane` is
  stored for reference and never used.
- **Teams**: `match_side.team_id` and `player_match.team_id` come from the game row for
  `eligible` games and are NULL for `eligible_no_sides` games, which therefore never reach
  `v_team_match_facts`.
- **Snapshots**: one row per sample time; `last_hits` is NULL (no such field in a sample).
- **Indexes**: `death_index` and `kill_index` follow time order; `pause_index` follows payload
  order, because an unpause event shares its second with the pause it ends.

The build prints how many player rows have no observed lane. On the three fixture matches it is
0 of 36; plan §9 asks for this number on the full dataset as the check of the lane method.

## Patches

`patches.csv` is curated. `tools/refresh_assets.py patches` proposes rows and **only appends**:
a row already in the file is never changed, so a person's correction survives every refresh.

How a row is derived (`dlns.build.patch_history`):

- `effective_utc` and `build_id` come from the game's build history
  (`GET /v1/assets/steam-info/all`), not from the patch-note date. Forum threads report the time
  of their last edit, which can be weeks late.
- **Build times are US Pacific wall-clock time.** `version_datetime` has no zone. Read as Pacific
  time, the first build of a major patch day falls within minutes of the UTC timestamp that
  `GET /v1/patches/big-days` gives for the same patch, and Steam news posts follow their build
  by 7–20 minutes. Checked on six big days:

  | Patch | First build of the day (local) | As UTC | Big-day stamp |
  |---|---|---|---|
  | 07-29-2025 | 5706, 15:19:33 | 22:19:33Z | 22:22:52Z |
  | 08-18-2025 | 5747, 13:20:53 | 20:20:53Z | 20:43:52Z |
  | 03-06-2026 | 6359, 13:30:44 | 21:30:44Z | 21:37:00Z |
  | 04-30-2026 | 6468, 16:40:09 | 23:40:09Z | 23:45:43Z |
  | 05-22-2026 | 6514, 14:44:16 | 21:44:16Z | 21:51:02Z |
  | 09-29-2026 | 6712, 13:26:28 | 20:26:28Z | 20:25:11Z |

  Read as UTC, every build would be 7–8 hours early. Consequence for the fixture: build 6913
  went live 2026-12-12 04:14:24Z, about 18 hours after match 152324662, which ran on build 6909.
- A patch note (`GET /v2/patches`) published on the day its title names, or without a day in
  its title, maps to the latest build of that day made before the publication. Otherwise only
  the day in the title is trusted and the first build of that day is taken.
- `patch_id` is `<build day>-<build id>`, e.g. `2026-11-30-6890`.
- A big day without a note inside the period the notes cover becomes a gameplay row without a
  link (today: 2026-01-22). Big days before the oldest note are left out.
- `is_gameplay` starts as a guess (title names a date or says "update") and must be reviewed.
  Decisions made by hand so far: the hero releases "Paint the Town" (Violet) and "Shh... This
  Won't Hurt a Bit." (Nurse Harrow) are gameplay; "Ranked - Beta Season 2" and "Holiday
  Greetings from NYC" are not, nor is the "Street Brawl Hotfix" of 12-19-2026 (no league mode).

**Patch of a match** = the latest row with `is_gameplay` and `effective_utc ≤ start_time`
(a patch counts from its own second on). A match before the first gameplay row has
`patch_id` NULL, which means unknown.

Known limits: the notes feed holds only the latest 30 entries, so small updates between two
listed patches may be missing, and a build time is when the build was made, a few minutes
before players had it. A match that starts within those minutes is attributed to the new patch.

## Heroes

`data/assets/heroes.json` pins, for every hero the assets API lists (disabled and unreleased
ones included: old matches can feature them): `id`, `name`, `class_name`, the upstream addresses
of its official art (`image_small_source_url`, `image_card_source_url`,
`image_background_source_url`, from `images.icon_image_small_webp`, `icon_hero_card_webp` and
`background_image_webp`) and its colour `accent_hex` (`colors.style_hex`, `#RRGGBB`). Each of the
last four is `null` when the API has none.

`tools/refresh_assets.py hero-images` downloads that art into `data/assets/heroes/<hero_id>/`
(owner decision 2026-12-18: official deadlock-api assets only, pinned in the repository):

| File | Source | Treatment |
|---|---|---|
| `portrait.webp` | `image_small_source_url` | as served (128 × 128, about 9 KB) |
| `card.webp` | `image_card_source_url` | as served (280 × 380, about 46 KB) |
| `background.webp` | `image_background_source_url` | scaled to 1280 px on the longest side and re-encoded as WebP (quality 62, stepping down to 40 if a file would pass 150 KB; about 25 KB each, from about 1.3 MB) |

`data/assets/heroes/manifest.json` records, per file, the source address, `fetched_at`, SHA-256,
size in bytes and pixel size (for a background also the SHA-256 and size of the upstream file).
A test checks the committed images against it. The tool is sequential and polite, skips a file
whose pinned copy still matches the manifest (`--force` fetches everything again), never deletes
anything, and on a failed download keeps the old file, reports it and exits non-zero. Re-encoding
needs Pillow, a development dependency only; its version is locked in `uv.lock`.

Neither the build nor the export fetches art. The database does not record it either
(`hero.image_small_url` stays NULL): the export checks which pinned files exist, writes their
paths into the documents and copies them ([schema.md](schema.md), "Hero art").

## Player display names

The match payload has no names. `GET /v1/players/steam?account_ids=…` (up to 1000 ids per call)
returns the *current* Steam persona name of each account. `tools/refresh_assets.py steam-names`
pins them for every account in `players.csv` and in every archived registry match:

```json
{
  "source": "https://api.deadlock-api.com/v1/players/steam",
  "fetched_at": "2026-12-16T05:36:56Z",
  "names": { "24362522": "ExampleName", "446919781": "another name" }
}
```

Only `personaname` is kept. The endpoint also returns real names, country codes, avatars and
friend lists; these are personal data and are not stored.

The export step reads the file with `dlns.build.load_steam_names(path)` (`dict[int, str]`; an
absent file gives an empty mapping) and resolves a display name in this order, matching
`player_ref.name_source` in the contracts:

1. `curated`: `player.handle` from `players.csv`;
2. `steam`: the pinned Steam name;
3. `account_id`: the account id as text.

Steam names are not in the database: they are decoration, change at any time, and must not take
part in any join.

## Refreshing pinned inputs

```sh
uv run python tools/refresh_assets.py patches      # appends to data/nightshift/patches.csv
uv run python tools/refresh_assets.py heroes       # rewrites data/assets/heroes.json
uv run python tools/refresh_assets.py steam-names  # rewrites data/assets/steam_names.json
uv run python tools/refresh_assets.py hero-images  # downloads data/assets/heroes/<id>/*.webp
uv run python tools/refresh_assets.py team-logos   # downloads data/assets/teams/<team_id>.webp
```

The tool needs the network, sends no key and no personal data, and is never run by CI. Review
the diff before committing.

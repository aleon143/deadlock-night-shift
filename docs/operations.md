# Operations

How to keep Night Shift Stats running: the weekly routine, adding and correcting games, and
what to do when something fails. Written for a maintainer with write access to the repository.
The details behind each step are in [registry.md](registry.md) (the CSV files),
[ingest.md](ingest.md) (fetching and sides), [build.md](build.md) and [export.md](export.md).

Nothing here needs a secret. The workflows use the repository's own `GITHUB_TOKEN`;
deadlock-api and dlns-stats need no key. Locally you need `uv`, Node, and the GitHub CLI signed
in (`gh auth login`) for the archive.

## The weekly routine

Night Shift plays on Wednesday evenings. The site updates itself on Thursday, but only for
games the registry already lists, so a person adds the week's games first.

| When | Who | What |
|---|---|---|
| Wednesday night or Thursday | Maintainer | Run discovery, review and merge its pull request (below) |
| On that merge | [Sync and deploy](../.github/workflows/deploy.yml) | Fetches the **new** games only (`sync --new-only`), settles sides, rebuilds and deploys |
| Thursday 06:00 UTC (cron `0 6 * * 4`) | Sync and deploy | Retries every game that is due (`sync`), settles sides, rebuilds and deploys |
| After either run, if the registry changed | Maintainer | Review and merge the bot's `Sync: registry update` pull request |

A push to `main` that changes only code or docs rebuilds and deploys without calling the API.
The workflow can also be started by hand: Actions → Sync and deploy → Run workflow (a full
`sync`).

### 1. Add the week's games (discovery)

```sh
git switch main && git pull && git switch -c registry/week-NN
uv run python -m dlns.discover            # pinned feed + the last four week pages
```

Read the summary it prints ([registry.md, "Reading the summary"](registry.md#reading-the-summary)):

- **New teams**: is each one really new, or a rename or a spelling of an existing team? If it
  exists, point an alias row at the existing `team_id` instead (and fix the new series and
  game rows).
- **Conflicts**: the registry is kept. Edit the row only if you are sure the source is right.
- **Held back**: usually an event without dates, or a team name the aliases do not cover on
  that date.

Then run the checks (`uv run pytest tests/registry` is the quick one: it validates the
committed registry), commit `data/nightshift/`, and open a pull request with the summary in
its description. CI lists every registry problem as `file:line: error: message`. Merging starts
the sync of the new games.

### 1b. Refresh the SLMN.GG drafts

Drafts need the new games in your local archive and registry, so do this after the sync pull
request (section 2) has merged, not in the discovery pull request:

```sh
git checkout main && git pull               # updated main (or check out the sync branch)
tools/archive_release.sh pull               # the archive the sync just published
uv run python tools/fetch_drafts.py         # rewrites data/nightshift/drafts.csv in full
git diff data/nightshift/drafts.csv         # review: new drafts, and any game that dropped out
```

Commit `drafts.csv` on its own branch and open a pull request for the diff. Games not yet
synced or archived are skipped and named in the report. The tool exits non-zero and leaves
`drafts.csv` untouched when SLMN.GG returns an incomplete response (missing games or heroes);
rerun it later. If a match drafted in the current `drafts.csv` (and still counted) has no draft
in the new run, the tool names it, exits 1 and leaves the file untouched; check why, and pass
`--allow-drop` only when the loss is expected (a corrected draft, say). The build refuses a draft whose picks differ from the match heroes, and
registry validation refuses a draft for a forfeit, unavailable or rejected game or with draft
steps other than 1..N; both name the match, and rerunning the tool settles them.

### 2. What the sync pull request contains

When a sync changes the registry, the workflow pushes a branch `sync/<run id>` and opens a pull
request titled `Sync: registry update from run <id>`. It touches only two files:

- `data/nightshift/games.csv`: status changes (`pending_api` → `eligible`,
  `eligible_no_sides`, `rejected` or, after four failed weeks, `unavailable`), and `note`
  entries the robot appends: `sides inferred from rosters: 9 vs 1 known players`,
  `sides swapped from source: 11 vs 0 known players`, `rejected: <reason>`.
- `data/nightshift/fetch_state.csv`: attempts, failure streaks, next retry week, last error.

Review it like this:

1. Open the run's **job summary** (Actions → the run → Summary). It lists fetched, deferred,
   rejected and failed games, side flags, inferred and swapped sides.
2. Every `rejected` game: read the reason. A wrong match id in the registry is the usual cause;
   fix the row in a separate pull request.
3. Every `sides swapped` or `sides inferred` row: open the match page on dlns-stats or the VOD
   if in doubt (see [Fixing sides and teams](#fixing-sides-and-teams)).
4. Merge. The payloads are already in the archive release; the merge's own run finds no new
   game to fetch and just rebuilds and redeploys.

If the repository setting "Allow GitHub Actions to create and approve pull requests" is off,
the branch is pushed but no pull request opens; the job summary says so. Open the pull request
from the branch by hand.

### 3. After the deploy

Open the live site and check the home page shows the new series, and the
[coverage page](https://aleon143.github.io/deadlock-night-shift/coverage/) for games that were
not counted and why.

## Adding a match by hand

For a game dlns-stats does not list (an organizer's message, a VOD, SLMN.GG), add the rows yourself in
the GitHub web editor or locally:

1. `events.csv` and `series.csv`: add the event and series if they are new (ids are lower-case
   with hyphens and never change).
2. `games.csv`: one row per game, status `pending_api`, source `manual`, the `match_id` (shown
   in game as `MATCH: ...`), both team cells if you know the sides, and in `source_ref` where it
   came from (`broadcast VOD 1:23:45`, a message link). Example in
   [registry.md](registry.md#game-status).
3. Open a pull request. CI validates the files; merging fetches the new games.

**When dlns-stats is behind**, SLMN.GG (the source of the drafts) usually has the week: every
match with its teams, round, best-of and score, and the match id of each game as
`replay_code`. Discovery does not read it. (dlns-stats' match list also shows APAC games that its week pages,
which discovery reads, do not.) On 2026-12-21 dlns-stats ended at 2026-12-11, and week 69, APAC shifts 01 to 05 and 07 and some qualifiers came from SLMN.GG by hand (source
`manual`, `source_ref` `SLMN.GG match <record id>`). Rosters settle the sides of known teams;
for teams new to the registry, compare the six picks SLMN.GG lists per team with the heroes of
each side in the archived match, and the recorded winner with the match result. Leave out Street
Brawl show matches, and series listed without match ids.

A game that was forfeited gets status `forfeit` with no `match_id`, and the series gets
`awarded_winner`. A game that was played but has no data gets `unavailable` with a `note`.

## Fixing sides and teams

The API knows which six accounts played on amber and on sapphire, but not which team they
were. The registry names the teams; mistakes in the sources show up as a team "playing" with
another team's players.

**Roster check.** For a game you doubt, compare the twelve accounts on the match page
(`/match/<id>/`) with each team's players in the surrounding weeks (the team pages' roster
history). If the six amber accounts play for the sapphire team elsewhere, the sides are
reversed. `uv run python -m dlns.ingest reenrich` does the same count for every game and lists
**Side flags** in its summary; it swaps sides on its own only when the evidence is clear-cut
(at least 6 to 1, [ingest.md, "Side rules"](ingest.md#side-rules)).

To correct a game:

1. In `games.csv`, exchange `amber_team` and `sapphire_team` (or replace the wrong team id).
   Never change `game_key`.
2. Put `sides confirmed` in the row's `note` with how you checked
   (`sides confirmed on the VOD, 2026-12-20`). Without it the next `reenrich` may swap the row
   back; with it the robot never touches that game's sides.
3. Both teams of a game must be the two teams of its series. If the correction brings in a team
   that is not `team_a` or `team_b` of the game's row in `series.csv`, the registry fails with
   `team-not-in-series`. Fix the series participants in `series.csv` in the same pull request,
   then every other game of that series, and `awarded_winner` if the league awarded the series
   (it must be one of the two teams, and a forfeit's winner must follow the corrected teams).
4. If an outside source (dlns-stats) shows the game differently and ours is right, add a row
   to `source_notes.csv` so the match page and the coverage page say so (wording in
   [registry.md](registry.md#source_notescsv-optional)). A new row also breaks
   `tests/registry/test_registry_source_notes.py`, which pins the exact set of 17 audited
   match ids (`CROSS_CHECK_FULL`) and the three team-naming notes. Update the test's expected
   set in the same pull request, and only for a note you have verified with roster evidence.
5. Run the checks and open a pull request. The series result, standings and ratings follow
   from the corrected row on the next build.

The current list of games where dlns-stats differs, with the roster evidence, is in
[research/cross-check-full.md](research/cross-check-full.md).

## Restoring the raw archive

The raw match payloads (`data/archive/<match_id>.json.gz`) are not in git. Their only durable
copy is the assets of the `match-archive` GitHub Release.

```sh
tools/archive_release.sh pull   # download every asset missing locally
tools/archive_release.sh push   # upload local files the release lacks
```

- **New machine or lost directory**: `pull`. Then `uv run python -m dlns.build` and
  `uv run python -m dlns.export --db data/dlns.duckdb` rebuild everything offline.
- **After any fetch on your own machine** (`dlns.ingest sync`): `push` straight away, or the
  payloads exist only on that machine. This has already cost a set of payloads once.
- Neither direction overwrites an existing file or asset. **Replacing a bad payload** is
  risky, because the release holds the only durable copy:
  1. Never delete the release asset first. Copy the local `data/archive/<id>.json.gz` and
     download the release asset to a backup place.
  2. Get the replacement payload and check it before replacing anything: it must be gzip of
     valid JSON for the same match id, and the match must still build (`uv run python -m
     dlns.build` on a copy of the archive).
  3. Only then replace the local file, upload the new asset (delete the old asset right before
     the upload), and run `tools/archive_release.sh push`.
  - A fresh API fetch does **not** happen on its own. `sync` selects only games whose status is
    `pending_api` (`due_games`); an `eligible` game is never refetched, `reenrich` skips a game
    whose payload is missing, and `build` then fails. To refetch, the game must first be
    `pending_api` in `games.csv` and due in `fetch_state.csv`: clear `last_attempt_week` and
    `next_retry_utc` and set `consecutive_failed_weeks` to 0 (keep `attempts` and `last_error`
    as history), remove the local payload, and run `uv run python -m dlns.ingest sync`. A game
    that is `unavailable` is reset with `uv run python -m dlns.ingest reset <game_key>`
    instead. A fetched payload replaces nothing on the release (`push` never overwrites), so
    delete the old asset only after the backup and the check in steps 1 and 2, then run
    `tools/archive_release.sh push` straight away.
- A release holds up to 1000 assets; at about 560 matches there is room. When it fills, use a
  second tag (`ARCHIVE_TAG`).

## Refreshing Steam names, heroes and patches

These inputs are pinned in the repository and refreshed by hand, never by CI:

```sh
uv run python tools/refresh_assets.py steam-names  # data/assets/steam_names.json
uv run python tools/refresh_assets.py heroes       # data/assets/heroes.json
uv run python tools/refresh_assets.py hero-images  # data/assets/heroes/<id>/*.webp
uv run python tools/refresh_assets.py team-logos   # data/assets/teams/<team_id>.webp
uv run python tools/refresh_assets.py patches      # appends to data/nightshift/patches.csv
```

- **Steam names** (do it after adding new players, or monthly): run `tools/archive_release.sh
  pull` first, because the accounts come from the archived payloads. The command refuses, and
  writes nothing, when it finds no account, when a pinned account is no longer found, or when
  the API's answer would leave a pinned account without a name (an empty or partial response).
  Pass `--allow-shrink` only after checking why names went missing. Only the display name is
  kept. Check the diff contains nothing but `"<account_id>": "<name>"` pairs; real names, countries
  and avatars must never be committed. A curated handle in `players.csv` always wins over the
  Steam name: use it for a player who asks to be shown differently.
- **Team logos** (a new team, or a team that rebrands): add or change its row in
  `data/nightshift/team_logos.csv` (`team_id,source_url,page_url,credit`; only logos with a
  clear source and the right to show them, never a guess), run `team-logos`, look at the image
  (white or grey marks are fine: the site backs them with a raised surface), and commit the row,
  the `.webp` and `manifest.json`. An unchanged logo is not fetched again (`--force` does); a
  failed download keeps the old file and exits non-zero. Then rerun `tools/make_site_fixture.py`
  if a fixture team changed.
- **Heroes and hero art** (after a game update adds or renames a hero): run `heroes`, then
  `hero-images`, which downloads only what is new or changed. Look at the new images before
  committing, and rerun `tools/make_site_fixture.py` if a hero of the fixture changed.
  `hero-images` never deletes anything and exits non-zero in two cases:
  - `failed <file>`: a download failed or was not the image expected (a bad address, an error
    page, a format other than WebP). The file and its manifest entry were kept as they were;
    run it again later.
  - `retired <file>`: `manifest.json` still lists an image whose hero no longer has that
    address in `heroes.json` (upstream removed that piece of art). A hero the API stops listing
    is never dropped: `heroes` keeps it pinned with its art, because counted matches still name
    it. The file and its entry were kept, so the manifest disagrees with the pin and
    `tests/build/test_pinned_inputs.py` fails until a person reconciles them. Read the
    `heroes.json` diff first, then one of:
    - **The address vanished by mistake** (a partial API answer): restore every pinned hero input
      together, because the same run may already have replaced other images and their manifest
      entries, and may have downloaded images that were not pinned before:
      `git restore data/assets/heroes.json data/assets/heroes/`, then list what is left that git
      does not track with `git clean -n data/assets/heroes/` and remove it with
      `git clean -f data/assets/heroes/` (only that folder). `git status` must then show nothing
      under `data/assets/`. Run `heroes` and `hero-images` again later. The export publishes
      only images `manifest.json` lists, and `tests/build/test_pinned_inputs.py` requires the
      files on disk, the manifest and `heroes.json` to agree exactly.
    - **The art is really gone**: `git rm` the named file under `data/assets/heroes/`, delete its
      entry from `data/assets/heroes/manifest.json`, and run `hero-images` again: it must exit 0.
  - Either way, finish with `uv run pytest -m "not network"` (a pinned-input test names a few
    images, e.g. Infernus's card: update it only if that art is really gone), the build and the
    export, and `tools/make_site_fixture.py` if a fixture hero changed. The site then shows that
    hero's name without the missing image.
- **Patches**: check `is_gameplay` on every new row, and that `effective_utc` is when the patch
  went live, not when the notes were posted.
- Commit the diff in a pull request; the merge redeploys.

## Rotating credentials

There is nothing to rotate in the repository: no API key and no deploy key. The workflows use
the per-run `GITHUB_TOKEN` (permissions are set in `deploy.yml`). Things that can expire live
with the person:

- `gh auth login` (archive pull and push) and `codex login` (reviews) on a maintainer's
  machine. Sign in again if a command says the token is invalid.
- If a deadlock-api key is ever added for higher rate limits, store it as an Actions secret,
  pass it in the sync step's environment, and never commit it.

## When something fails

Failed runs send the usual GitHub Actions e-mail. The live site keeps serving the last good
deploy until a new one succeeds, so nothing breaks for visitors.

| Symptom | Likely cause | What to do |
|---|---|---|
| "Pull the raw archive" fails | `gh` could not reach the release (GitHub outage, token permissions) | Re-run the job. Check the workflow still has `contents: write` |
| Sync step fails with exit code 2 | The registry has structural errors (listed in the log) | Fix the CSVs in a pull request; CI shows the same errors |
| Sync succeeds but games are deferred | deadlock-api asked the run to wait longer than allowed (rate limit) | Nothing: they stay due and the next run fetches them |
| Games stay `pending_api` for weeks | The API does not have the match yet (404) | Nothing until four failed weeks; then the game becomes `unavailable`. If the match appears later: `uv run python -m dlns.ingest reset <game_key>` in a pull request |
| A game becomes `rejected` | Not a 6 vs 6 private lobby, or a duplicate hero or account | Read `note`. Usually a wrong `match_id`: correct the row, set it back to `pending_api`, remove the `rejected:` note |
| "Build the database and export" fails | A build rule caught a problem (the message names the game) or a contract check failed (names the file and JSON pointer) | Reproduce locally: `tools/archive_release.sh pull`, then the build and export commands. Fix the data or the code in a pull request |
| "Build the site" fails | A page cannot render the new data | Build locally with the full export (`cd site && npm run build`) to see the error |
| Deploy job fails | GitHub Pages outage, or Pages not set to "GitHub Actions" in the repository settings | Check Settings → Pages; re-run the deploy job |
| No bot pull request after a sync | Actions may not create pull requests in this repository | Open one from the pushed `sync/<run id>` branch |

Payloads are pushed to the archive release even when the sync step fails afterwards, so a
re-run never fetches them twice. To re-run everything: Actions → Sync and deploy → Run workflow.

## Local commands at a glance

```sh
tools/archive_release.sh pull                      # raw archive from the GitHub Release
uv run python -m dlns.discover                     # propose registry rows (review the diff)
uv run python -m dlns.ingest sync                  # fetch due matches into data/archive/
uv run python -m dlns.ingest reenrich              # offline: settle sides
uv run python tools/fetch_drafts.py                 # SLMN.GG drafts -> data/nightshift/drafts.csv (review the diff)
uv run python -m dlns.build                        # registry + archive -> data/dlns.duckdb
uv run python -m dlns.export --db data/dlns.duckdb # -> site/public/data/
tools/archive_release.sh push                      # after any new fetch
```

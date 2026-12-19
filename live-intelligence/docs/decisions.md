# Decision log

Decisions taken during the autonomous run of 2026-12-19. Each can be revisited; none touches
the dashboard. Sources in brackets are keys in [research/bibliography.md](research/bibliography.md).

| # | Decision | Why | Alternatives considered |
|---|---|---|---|
| D1 | Everything lives in `live-intelligence/` with its own `pyproject.toml`, virtualenv, database and tests | Isolation from the dashboard was the first requirement; the root `ruff check` still lints this folder, so it is kept clean under its own config | A separate repository (loses read access to the registry and archive paths) |
| D2 | Decode with the ffmpeg binary from `imageio-ffmpeg`, sampled inside ffmpeg (`fps=2`), frames piped as raw BGR | No system ffmpeg on this machine; sampling in ffmpeg makes a 60 fps source cost the same as a 2 fps one; the same code reads files, HTTP and HLS | OpenCV `VideoCapture` (decodes every frame; kept for capture devices only) |
| D3 | Fixed regions from a versioned layout profile, frames letterboxed to 1920x1080 first | The HUD is drawn at fixed positions; published HUD readers do the same [Wutti18][Harris24]; one profile then serves every resolution | Learned HUD localisation (no need shown) |
| D4 | In-game detection by the colours of the two soul bars | The colours were constant to within a few HSV units on every in-game frame inspected and absent on every other screen type; it also gives the faction of each screen side | A scene classifier (more data, no gain) |
| D5 | Two text readers behind one interface: Apple Vision (teacher, free text) and a small glyph classifier distilled from it (numeric fields) | Vision reads the HUD font well but costs about 170 to 230 ms per frame and exists only on macOS; the research review advises against general OCR per frame [ocrmac][Q3Vision] | Tesseract (not installed, weak on small light-on-dark text [Tesseract]); a CNN with PyTorch (heavier than needed) |
| D6 | Death detection from portrait colour statistics with small boosted trees, labelled automatically from API death intervals | The match ID on screen links footage to the API payload, so thousands of labelled portraits cost nothing [Shah21]; a logistic model confused the red "CRITICAL" state with death, trees did not | Reading the kill feed (gives the killer too, but rows are short-lived and need hero-icon matching: backlog) |
| D7 | Kills are counted as deaths of the other side | It is what the HUD shows reliably, and the training features are built the same way from `death_details` | Kill feed |
| D8 | The game clock decides what is live: readings must continue the live track; a backward jump opens a separate replay track and changes nothing | Replays and highlights reuse the live HUD; the clock is the one signal that separates them [SoccerNetV2] | Detecting the replay banner or transition stinger (layout-specific; can be added as a second signal) |
| D9 | Match identity needs three agreeing reads of the on-screen ID and, when the registry is present, a registry hit; unknown IDs need five reads at 80% agreement | A misread ID (digits dropped by OCR were seen on 7 of 70 reads) must not name a different match | Trusting single reads |
| D10 | Team attribution: the name drawn next to a bar is primary evidence, the registry row for the match ID is the cross-check, and a disagreement is reported as `conflict` instead of being resolved silently | The registry is curated but has had side corrections; the screen is what the viewer sees | Registry first |
| D11 | Unknown stays unknown: a feature that was not observed is `None`, kills become `None` after an unobserved stretch of 12 s or more, and the model falls back to a lower tier | A zero would be an invented observation | Imputation |
| D12 | SQLite (WAL) for the live store; Parquet and DuckDB for training data | The live path is many small keyed writes with a concurrent reader; training is analytical scans | DuckDB for both (single writer, poorer at small upserts), PostgreSQL (a server to run for no gain) |
| D13 | Event IDs are a hash of match, type, subject and ordinal; a restart replays stored observations through a fresh engine before continuing | Makes reprocessing idempotent and recovery deterministic | Timestamps in the ID (shift by a frame between runs) |
| D14 | Model family, tiers, calibration | See [model.md](model.md) | |
| D15 | Overlay served by a local aiohttp service over Server-Sent Events; the service, not the pipeline, decides staleness | A browser source needs only a URL; the watchdog must work when the pipeline itself hangs [OBSBrowser] | An OBS plugin; WebSocket |
| D16 | More than three agents at once (five at peak) | The owner lifted the limit during the run; the extra two (glyph reader, minimap) had no dependency on the others | |
| D17 | Event IDs hang off the segment (source and first frame of the game), not the match key (amends D13) | The key changes when the match ID is confirmed late or corrected; an ID derived from it changed too, so a voided event came back (Codex r1 #10) | |
| D18 | A file source is identified by its content (size plus first and last mebibyte); a device or stream gets a new ID per session unless `--source-id` is given | Two files named alike shared stored observations, and two captures from the same device overwrote each other (Codex r1 #2) | File stem; device index |
| D19 | No probability while the game is paused or when no clock has been trusted for 5 s (`stale`) | Contract section 4 as written; the overlay keeps showing the state and says why the number is gone | Publishing the last value through a pause |
| D20 | A game shown again in the same source with the ID of a game already finished is treated as a replay from start to end | The NA finals VOD airs game 2 a second time (video 7,116 s onward, same on-screen match ID). Without this, highlights of a finished game changed the current game's state (Codex r1 #4). Cost: a full rerun gets no live state; processed as its own source it evaluates normally | Starting a second match with the same ID |
| D21 | Every output path given on a command line must resolve inside the project, its data or model folders, or the temp folder | The isolation rule of this initiative, enforced in code (Codex r1 #20) | |

## Open questions for the owner

See [blockers.md](blockers.md).

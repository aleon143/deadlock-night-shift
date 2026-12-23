-- Live-intelligence store (SQLite). Independent of the dashboard's DuckDB database.
-- Three clocks are kept apart everywhere: video_time (position in the source), game_time
-- (the in-game clock) and processing time (wall clock when this project handled the row).

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sources (          -- a broadcast, VOD file or capture device
    source_id   TEXT PRIMARY KEY,             -- e.g. yt:kSoLtekXbKk, file:<sha>, device:0
    kind        TEXT NOT NULL,                -- vod | file | live | device
    uri         TEXT,
    title       TEXT,
    added_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (             -- one processing run: provenance for every row
    run_id        TEXT PRIMARY KEY,
    source_id     TEXT NOT NULL REFERENCES sources(source_id),
    started_at    TEXT NOT NULL,
    code_version  TEXT,
    layout        TEXT,
    reader        TEXT,
    model_version TEXT,
    params        TEXT                        -- JSON
);

-- Reference data, copied read-only from the dashboard registry (credit: dlns-stats).
CREATE TABLE IF NOT EXISTS teams (team_id TEXT PRIMARY KEY, display_name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS team_aliases (alias_key TEXT PRIMARY KEY, team_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS heroes (hero_id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS patches (
    patch_id TEXT PRIMARY KEY, label TEXT, effective_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS series (
    series_id TEXT PRIMARY KEY, event_id TEXT, team_a TEXT, team_b TEXT, format TEXT
);
CREATE TABLE IF NOT EXISTS registry_games (   -- known matches: ID -> series and sides
    match_id      INTEGER PRIMARY KEY,
    series_id     TEXT,
    game_number   INTEGER,
    amber_team    TEXT,
    sapphire_team TEXT,
    status        TEXT
);
CREATE TABLE IF NOT EXISTS players (          -- on-screen handles only; no Steam data
    player_key TEXT PRIMARY KEY,              -- normalised handle
    handle     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (          -- one game as seen in one source
    match_key        TEXT PRIMARY KEY,        -- <source_id>#<match_id> or <source_id>#u<n>
    source_id        TEXT NOT NULL REFERENCES sources(source_id),
    match_id         INTEGER,                 -- NULL until read and confirmed on screen
    series_id        TEXT,
    game_number      INTEGER,
    patch_id         TEXT,
    amber_team_id    TEXT,
    sapphire_team_id TEXT,
    amber_name       TEXT,                    -- as read from the top bar
    sapphire_name    TEXT,
    amber_screen     TEXT,                    -- left | right: where amber was drawn
    side_status      TEXT,                    -- confirmed | conflict | unverified
    side_evidence    TEXT,                    -- JSON: what supports the assignment
    first_video_time_s REAL,
    last_video_time_s  REAL
);

CREATE TABLE IF NOT EXISTS observations (     -- what one frame showed, before any judgement
    source_id     TEXT NOT NULL,
    video_time_ms INTEGER NOT NULL,
    run_id        TEXT NOT NULL,
    processed_at  TEXT NOT NULL,
    match_key     TEXT,
    in_game       INTEGER NOT NULL,
    clock_status  TEXT,                       -- live | paused | replay | pending | no_reading
    game_time_s   INTEGER,                    -- only when the clock tracker accepted it
    payload       TEXT NOT NULL,              -- JSON HudObservation (raw text + confidence)
    PRIMARY KEY (source_id, video_time_ms)
);

CREATE TABLE IF NOT EXISTS events (
    event_id      TEXT PRIMARY KEY,           -- deterministic: same footage -> same ID
    match_key     TEXT NOT NULL REFERENCES matches(match_key) DEFERRABLE INITIALLY DEFERRED,
    run_id        TEXT NOT NULL,
    type          TEXT NOT NULL,              -- death | objective | mid_boss | match_start | ...
    status        TEXT NOT NULL,              -- confirmed | uncertain | voided
    game_time_s   INTEGER,
    video_time_s  REAL NOT NULL,
    processed_at  TEXT NOT NULL,
    side          TEXT,                       -- faction that benefited
    affected_side TEXT,                       -- faction that lost the hero or structure
    team_id       TEXT,                       -- organisation that benefited, if known
    affected_team_id TEXT,
    subject       TEXT,                       -- e.g. slot:left:3, walker:center
    player        TEXT,                       -- on-screen handle of the affected player
    hero_id       INTEGER,
    confidence    REAL NOT NULL,
    evidence      TEXT NOT NULL,              -- JSON: frames and readings behind the event
    label_source  TEXT NOT NULL DEFAULT 'weak'
);
CREATE INDEX IF NOT EXISTS events_match ON events(match_key, game_time_s);

CREATE TABLE IF NOT EXISTS snapshots (        -- reconstructed state per tick + model features
    match_key     TEXT NOT NULL,
    video_time_ms INTEGER NOT NULL,
    run_id        TEXT NOT NULL,
    game_time_s   INTEGER,
    state         TEXT NOT NULL,              -- JSON, contract section 4
    features      TEXT,                       -- JSON, contract section 2
    PRIMARY KEY (match_key, video_time_ms)
);

CREATE TABLE IF NOT EXISTS predictions (
    match_key     TEXT NOT NULL,
    video_time_ms INTEGER NOT NULL,
    model_version TEXT NOT NULL,
    tier          INTEGER,
    p_amber       REAL NOT NULL,
    PRIMARY KEY (match_key, video_time_ms, model_version)
);

CREATE TABLE IF NOT EXISTS model_versions (
    model_version TEXT PRIMARY KEY, path TEXT, manifest TEXT, registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outcomes (         -- ground truth, with where it came from
    match_id     INTEGER NOT NULL,
    winner_side  TEXT NOT NULL,
    duration_s   INTEGER,
    label_source TEXT NOT NULL,               -- api | manual | broadcast (scoreboard)
    PRIMARY KEY (match_id, label_source)
);

CREATE TABLE IF NOT EXISTS corrections (      -- manual overrides, applied on rebuild
    correction_id TEXT PRIMARY KEY,
    source_id     TEXT NOT NULL,
    kind          TEXT NOT NULL,              -- set_match_id | set_sides | void_event | add_event
    payload       TEXT NOT NULL,              -- JSON
    author        TEXT,
    created_at    TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS evaluation_results (
    eval_id      TEXT NOT NULL,
    run_at       TEXT NOT NULL,
    scope        TEXT NOT NULL,               -- e.g. yt:kSoLtekXbKk#112691800
    metric       TEXT NOT NULL,
    value        REAL,
    n            INTEGER,
    label_source TEXT NOT NULL,               -- api | manual | synthetic
    details      TEXT,
    PRIMARY KEY (eval_id, scope, metric)
);

-- The analyzer's state of a live session after one frame, so that `run --resume` replays only
-- the frames after it. A shortcut: dropping a row costs time, never data.
CREATE TABLE IF NOT EXISTS checkpoints (
    source_id     TEXT PRIMARY KEY,
    video_time_ms INTEGER NOT NULL,
    key           TEXT NOT NULL,              -- code, registry, corrections, settings
    state         BLOB NOT NULL
);

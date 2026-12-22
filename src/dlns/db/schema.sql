-- Deadlock Night Shift analytics database (DuckDB).
--
-- Two layers, see docs/schema.md and docs/implementation-plan.md section 9:
--   * curated tables, loaded verbatim from the reviewed registry CSVs (data/nightshift/*.csv);
--   * derived tables, rebuilt from the raw match archive on every `build`.
-- On top of them sit the additive fact views (section 7, "Filtering model"): one row per
-- entity per eligible match, holding only counts, sums and scope keys. Ratios, intervals and
-- percentiles are NOT computed here; they live once in site/src/lib/metrics.ts.
--
-- Conventions
--   * side is always 'amber' (API Team0) or 'sapphire' (API Team1); the raw value is kept.
--   * lanes are canonical 'left' | 'center' | 'right' (broadcast minimap, amber at the bottom);
--     raw lane numbers are kept next to them.
--   * NULL means "not known / not recorded", never zero. Raw sentinel zeros from the API
--     (destroyed_time_s = 0, abandon_match_time_s = 0) are stored as NULL.
--   * times inside a match are whole seconds from the start of the match (suffix _s).

------------------------------------------------------------------------------------------------
-- Curated layer
------------------------------------------------------------------------------------------------

CREATE TABLE event (
    event_id    VARCHAR PRIMARY KEY,
    name        VARCHAR NOT NULL,
    kind        VARCHAR NOT NULL CHECK (kind IN ('week', 'shift', 'open', 'other')),
    regions     VARCHAR[] NOT NULL,
    start_date  DATE NOT NULL,
    end_date    DATE,
    CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE team (
    team_id       VARCHAR PRIMARY KEY CHECK (regexp_full_match(team_id, '[a-z0-9]+(-[a-z0-9]+)*')),
    display_name  VARCHAR NOT NULL
);

CREATE TABLE team_alias (
    alias       VARCHAR NOT NULL,
    team_id     VARCHAR NOT NULL REFERENCES team (team_id),
    valid_from  DATE,
    valid_to    DATE,
    UNIQUE (alias, team_id, valid_from),  -- not a primary key: open-ended bounds are NULL
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE player (
    account_id  BIGINT PRIMARY KEY CHECK (account_id > 0),
    handle      VARCHAR  -- curated display name; NULL falls back to Steam name, then account id
);

CREATE TABLE patch (
    patch_id       VARCHAR PRIMARY KEY,
    label          VARCHAR NOT NULL,
    effective_utc  TIMESTAMPTZ NOT NULL,
    build_id       INTEGER,
    notes_url      VARCHAR,
    is_gameplay    BOOLEAN NOT NULL
);

CREATE TABLE series (
    series_id       VARCHAR PRIMARY KEY,
    event_id        VARCHAR NOT NULL REFERENCES event (event_id),
    region          VARCHAR CHECK (region IN ('EU', 'NA', 'APAC', 'SA', 'GLOBAL')),
    stage           VARCHAR NOT NULL CHECK (
        stage IN (
            'qualifier', 'group_stage', 'challenger', 'on_stream', 'playoffs', 'finals', 'other'
        )
    ),
    team_a          VARCHAR NOT NULL REFERENCES team (team_id),
    team_b          VARCHAR NOT NULL REFERENCES team (team_id),
    format          VARCHAR NOT NULL CHECK (format IN ('bo1', 'bo3', 'bo5', 'unknown')),
    status          VARCHAR NOT NULL CHECK (
        status IN ('scheduled', 'in_progress', 'completed', 'unresolved')
    ),
    awarded_winner  VARCHAR REFERENCES team (team_id),
    vod_url         VARCHAR,
    CHECK (team_a <> team_b),
    CHECK (awarded_winner IS NULL OR awarded_winner IN (team_a, team_b))
);

CREATE TABLE game (
    game_key          VARCHAR PRIMARY KEY,
    event_id          VARCHAR NOT NULL REFERENCES event (event_id),
    series_id         VARCHAR REFERENCES series (series_id),
    game_number       SMALLINT CHECK (game_number BETWEEN 1 AND 99),
    match_id          BIGINT UNIQUE CHECK (match_id > 0),
    amber_team_id     VARCHAR REFERENCES team (team_id),
    sapphire_team_id  VARCHAR REFERENCES team (team_id),
    status            VARCHAR NOT NULL CHECK (status IN (
        'pending_api', 'eligible', 'eligible_no_sides', 'forfeit', 'unavailable', 'rejected'
    )),
    note              VARCHAR,
    source            VARCHAR NOT NULL,
    source_ref        VARCHAR,
    vod_url           VARCHAR,
    reported_winner   VARCHAR CHECK (reported_winner IN ('amber', 'sapphire')),  -- by the source
    last_fetch_error  VARCHAR,  -- from fetch_state.csv: why the API data is still missing
    UNIQUE (series_id, game_number),
    -- Ungrouped games (no series) carry no game number.
    CHECK (series_id IS NOT NULL OR game_number IS NULL),
    CHECK (amber_team_id IS NULL OR sapphire_team_id IS NULL OR amber_team_id <> sapphire_team_id),
    -- Statuses that need API data need a match id; a forfeit never has one.
    CHECK (status NOT IN ('pending_api', 'eligible', 'eligible_no_sides') OR match_id IS NOT NULL),
    CHECK (status <> 'forfeit' OR match_id IS NULL),
    -- Fully eligible games have both teams resolved.
    CHECK (status <> 'eligible' OR (amber_team_id IS NOT NULL AND sapphire_team_id IS NOT NULL)),
    -- The other statuses explain themselves; a rejection needs a person's or the robot's reason.
    CHECK (status <> 'rejected' OR note IS NOT NULL)
);

-- Where an outside source disagrees with the registry about a match (source_notes.csv).
CREATE TABLE source_note (
    match_id  BIGINT NOT NULL REFERENCES game (match_id),
    source    VARCHAR NOT NULL CHECK (source IN ('dlns-stats')),
    note      VARCHAR NOT NULL,
    PRIMARY KEY (match_id, source)
);

-- Hero bans and picks per game from SLMN.GG (drafts.csv). draft_order is NULL when SLMN.GG gave
-- no order; it is then NULL for every row of the match. A hero appears once per match.
CREATE TABLE draft (
    match_id     BIGINT NOT NULL REFERENCES game (match_id),
    draft_order  SMALLINT CHECK (draft_order >= 1),
    side         VARCHAR NOT NULL CHECK (side IN ('amber', 'sapphire')),
    kind         VARCHAR NOT NULL CHECK (kind IN ('ban', 'pick')),
    hero_id      INTEGER NOT NULL,
    UNIQUE (match_id, hero_id),
    UNIQUE (match_id, draft_order)
);

CREATE TABLE objective_kind (
    raw_objective_id    SMALLINT PRIMARY KEY CHECK (raw_objective_id BETWEEN 0 AND 63),
    name                VARCHAR NOT NULL UNIQUE,  -- bulk-endpoint name, e.g. 'Tier1Lane1', 'Core'
    kind                VARCHAR NOT NULL CHECK (kind IN (
        'guardian', 'walker', 'base_guardian', 'shrine', 'patron_phase', 'patron'
    )),
    raw_objective_lane  SMALLINT CHECK (raw_objective_lane IN (1, 3, 4))
);

------------------------------------------------------------------------------------------------
-- Derived layer (rebuilt from the raw archive)
------------------------------------------------------------------------------------------------

CREATE TABLE hero (
    hero_id          INTEGER PRIMARY KEY,
    name             VARCHAR NOT NULL,
    class_name       VARCHAR NOT NULL,
    image_small_url  VARCHAR  -- unused, always NULL: the export sets portrait paths (hero_art.py)
);

CREATE TABLE match (
    match_id          BIGINT PRIMARY KEY CHECK (match_id > 0),
    start_time        TIMESTAMPTZ NOT NULL,
    duration_s        INTEGER NOT NULL CHECK (duration_s > 0),
    raw_winning_team  SMALLINT NOT NULL CHECK (raw_winning_team IN (0, 1)),
    winning_side      VARCHAR NOT NULL CHECK (winning_side IN ('amber', 'sapphire')),
    match_mode        SMALLINT NOT NULL,
    game_mode         SMALLINT NOT NULL,
    patch_id          VARCHAR REFERENCES patch (patch_id),  -- NULL = before the first known patch
    has_pauses        BOOLEAN NOT NULL,
    CHECK (winning_side = CASE raw_winning_team WHEN 0 THEN 'amber' ELSE 'sapphire' END)
);

CREATE TABLE match_side (
    match_id  BIGINT NOT NULL REFERENCES match (match_id),
    side      VARCHAR NOT NULL CHECK (side IN ('amber', 'sapphire')),
    raw_team  SMALLINT NOT NULL CHECK (raw_team IN (0, 1)),
    team_id   VARCHAR REFERENCES team (team_id),  -- NULL for eligible_no_sides games
    PRIMARY KEY (match_id, side),
    CHECK (side = CASE raw_team WHEN 0 THEN 'amber' ELSE 'sapphire' END)
);

CREATE TABLE player_match (
    match_id           BIGINT NOT NULL REFERENCES match (match_id),
    account_id         BIGINT NOT NULL CHECK (account_id > 0),
    player_slot        SMALLINT NOT NULL CHECK (player_slot BETWEEN 1 AND 12),
    raw_team           SMALLINT NOT NULL CHECK (raw_team IN (0, 1)),
    side               VARCHAR NOT NULL CHECK (side IN ('amber', 'sapphire')),
    team_id            VARCHAR REFERENCES team (team_id),
    hero_id            INTEGER NOT NULL REFERENCES hero (hero_id),
    raw_assigned_lane  SMALLINT,  -- reference only: does not predict the played lane
    lane               VARCHAR CHECK (lane IN ('left', 'center', 'right')),  -- observed, NULL if unclear
    kills              INTEGER NOT NULL CHECK (kills >= 0),
    deaths             INTEGER NOT NULL CHECK (deaths >= 0),
    assists            INTEGER NOT NULL CHECK (assists >= 0),
    net_worth          INTEGER NOT NULL CHECK (net_worth >= 0),
    last_hits          INTEGER NOT NULL CHECK (last_hits >= 0),
    denies             INTEGER NOT NULL CHECK (denies >= 0),
    level              SMALLINT NOT NULL CHECK (level >= 0),
    damage             BIGINT CHECK (damage >= 0),   -- last snapshot player_damage
    healing            BIGINT CHECK (healing >= 0),  -- last snapshot player_healing
    abandoned_s        INTEGER CHECK (abandoned_s > 0),  -- raw 0 (did not abandon) -> NULL
    mvp_rank           SMALLINT CHECK (mvp_rank BETWEEN 1 AND 3),  -- the game's MVP (1) and next two; NULL before 2026
    PRIMARY KEY (match_id, account_id),
    UNIQUE (match_id, player_slot),
    UNIQUE (match_id, hero_id),
    CHECK (side = CASE raw_team WHEN 0 THEN 'amber' ELSE 'sapphire' END)
);

CREATE TABLE snapshot (
    match_id        BIGINT NOT NULL,
    account_id      BIGINT NOT NULL,
    t_s             INTEGER NOT NULL CHECK (t_s >= 0),
    net_worth       INTEGER NOT NULL CHECK (net_worth >= 0),
    kills           INTEGER NOT NULL CHECK (kills >= 0),
    deaths          INTEGER NOT NULL CHECK (deaths >= 0),
    assists         INTEGER NOT NULL CHECK (assists >= 0),
    last_hits       INTEGER CHECK (last_hits >= 0),
    denies          INTEGER CHECK (denies >= 0),
    level           SMALLINT CHECK (level >= 0),
    player_damage   BIGINT CHECK (player_damage >= 0),
    player_healing  BIGINT CHECK (player_healing >= 0),
    boss_damage     BIGINT CHECK (boss_damage >= 0),  -- withheld from exports (plan section 4)
    PRIMARY KEY (match_id, account_id, t_s),
    FOREIGN KEY (match_id, account_id) REFERENCES player_match (match_id, account_id)
);

CREATE TABLE objective (
    match_id            BIGINT NOT NULL REFERENCES match (match_id),
    raw_objective_id    SMALLINT NOT NULL REFERENCES objective_kind (raw_objective_id),
    raw_team            SMALLINT NOT NULL CHECK (raw_team IN (0, 1)),  -- API team = owner = loser
    lost_by_side        VARCHAR NOT NULL CHECK (lost_by_side IN ('amber', 'sapphire')),
    taken_by_side       VARCHAR NOT NULL CHECK (taken_by_side IN ('amber', 'sapphire')),
    kind                VARCHAR NOT NULL CHECK (kind IN (
        'guardian', 'walker', 'base_guardian', 'shrine', 'patron_phase', 'patron'
    )),
    raw_objective_lane  SMALLINT CHECK (raw_objective_lane IN (1, 3, 4)),
    lane                VARCHAR CHECK (lane IN ('left', 'center', 'right')),
    destroyed_s         INTEGER CHECK (destroyed_s > 0),     -- raw 0 (never destroyed) -> NULL
    first_damage_s      INTEGER CHECK (first_damage_s > 0),  -- raw 0 (never damaged) -> NULL
    player_damage       BIGINT NOT NULL CHECK (player_damage >= 0),  -- objective grain only
    creep_damage        BIGINT NOT NULL CHECK (creep_damage >= 0),
    PRIMARY KEY (match_id, raw_team, raw_objective_id),
    CHECK (lost_by_side = CASE raw_team WHEN 0 THEN 'amber' ELSE 'sapphire' END),
    CHECK (taken_by_side <> lost_by_side),
    -- Objective lane numbering 1/3/4 maps to left/center/right (plan section 9).
    -- IS NOT DISTINCT FROM, because a CHECK that evaluates to NULL would pass.
    CHECK (
        lane IS NOT DISTINCT FROM
        CASE raw_objective_lane WHEN 1 THEN 'left' WHEN 3 THEN 'center' WHEN 4 THEN 'right' END
    )
);

CREATE TABLE mid_boss (
    match_id          BIGINT NOT NULL REFERENCES match (match_id),
    kill_index        SMALLINT NOT NULL CHECK (kill_index >= 1),  -- 1-based, in time order
    t_s               INTEGER NOT NULL CHECK (t_s > 0),
    raw_team_killed   SMALLINT NOT NULL CHECK (raw_team_killed IN (0, 1)),
    raw_team_claimed  SMALLINT NOT NULL CHECK (raw_team_claimed IN (0, 1)),
    killed_by_side    VARCHAR NOT NULL CHECK (killed_by_side IN ('amber', 'sapphire')),
    claimed_by_side   VARCHAR NOT NULL CHECK (claimed_by_side IN ('amber', 'sapphire')),
    PRIMARY KEY (match_id, kill_index),
    CHECK (killed_by_side = CASE raw_team_killed WHEN 0 THEN 'amber' ELSE 'sapphire' END),
    CHECK (claimed_by_side = CASE raw_team_claimed WHEN 0 THEN 'amber' ELSE 'sapphire' END)
);

CREATE TABLE death (
    match_id           BIGINT NOT NULL,
    account_id         BIGINT NOT NULL,
    death_index        SMALLINT NOT NULL CHECK (death_index >= 1),  -- per player, time order
    t_s                INTEGER NOT NULL CHECK (t_s >= 0),
    killer_slot        SMALLINT CHECK (killer_slot BETWEEN 0 AND 12),  -- 0 = non-hero unit
    time_to_kill_s     REAL CHECK (time_to_kill_s >= 0),
    death_duration_s   INTEGER CHECK (death_duration_s >= 0),
    pos_x              REAL,
    pos_y              REAL,
    pos_z              REAL,
    PRIMARY KEY (match_id, account_id, death_index),
    FOREIGN KEY (match_id, account_id) REFERENCES player_match (match_id, account_id)
);

CREATE TABLE pause (
    match_id     BIGINT NOT NULL REFERENCES match (match_id),
    pause_index  SMALLINT NOT NULL CHECK (pause_index >= 1),
    t_s          INTEGER NOT NULL CHECK (t_s >= 0),
    duration_s   INTEGER NOT NULL CHECK (duration_s >= 0),  -- 0 = unpause/ready event
    player_slot  SMALLINT CHECK (player_slot BETWEEN 1 AND 12),
    PRIMARY KEY (match_id, pause_index)
);

CREATE TABLE roster_spell (
    team_id         VARCHAR NOT NULL REFERENCES team (team_id),
    account_id      BIGINT NOT NULL CHECK (account_id > 0),
    first_match_id  BIGINT NOT NULL REFERENCES match (match_id),
    last_match_id   BIGINT NOT NULL REFERENCES match (match_id),
    first_start     TIMESTAMPTZ NOT NULL,
    last_start      TIMESTAMPTZ NOT NULL,
    games           INTEGER NOT NULL CHECK (games >= 1),
    PRIMARY KEY (team_id, account_id, first_match_id),
    CHECK (last_start >= first_start)
);

------------------------------------------------------------------------------------------------
-- Scope view: one row per match that counts in any statistic, with its scope keys.
-- region and stage come from the series; an ungrouped game takes its event's region when the
-- event has exactly one, otherwise NULL. Stage is NULL for ungrouped games.
------------------------------------------------------------------------------------------------

CREATE VIEW v_match_scope AS
SELECT
    m.match_id,
    g.game_key,
    g.status,
    g.event_id,
    COALESCE(s.region, CASE WHEN len(e.regions) = 1 THEN e.regions[1] END) AS region,
    s.stage,
    g.series_id,
    m.patch_id,
    m.start_time,
    m.duration_s,
    m.winning_side,
    -- 1 when drafts.csv holds this match's draft (the denominator of ban rate).
    CAST(EXISTS (SELECT 1 FROM draft AS d WHERE d.match_id = m.match_id) AS INTEGER) AS drafted
FROM match AS m
JOIN game AS g ON g.match_id = m.match_id
JOIN event AS e ON e.event_id = g.event_id
LEFT JOIN series AS s ON s.series_id = g.series_id
WHERE g.status IN ('eligible', 'eligible_no_sides');

------------------------------------------------------------------------------------------------
-- Additive facts. Every non-key column is a count or a sum: summing it over any set of rows is
-- meaningful. NULL values mean "not recorded for this row" and must be excluded from both the
-- numerator and the denominator of any rate (plan section 11, "Missing values").
------------------------------------------------------------------------------------------------

-- The MVP of every counted match, one row each. The game's own pick (mvp_rank 1) when it made
-- one, else an estimate: the winning side's player with the most MVP points,
--   kills + assists / 2 - 3/4 deaths + souls / 4000,
-- fitted to the game's picks (docs/metrics.md, "MVP"; tools/mvp_agreement.py measures it).
-- Ties: more kills, then more souls, then the lower slot. Points are compared times 4000, so in
-- whole numbers.
CREATE VIEW v_match_mvp AS
SELECT
    match_id,
    account_id,
    hero_id,
    side,
    team_id,
    CASE WHEN mvp_rank = 1 THEN 'game' ELSE 'estimated' END AS source
FROM (
    SELECT
        pm.*,
        ROW_NUMBER() OVER (
            PARTITION BY pm.match_id
            ORDER BY
                COALESCE(pm.mvp_rank = 1, FALSE) DESC,
                pm.side = sc.winning_side DESC,
                4000 * pm.kills + 2000 * pm.assists - 3000 * pm.deaths + pm.net_worth DESC,
                pm.kills DESC,
                pm.net_worth DESC,
                pm.player_slot
        ) AS place
    FROM v_match_scope AS sc
    JOIN player_match AS pm ON pm.match_id = sc.match_id
)
WHERE place = 1;

-- One row per player per eligible or eligible_no_sides match.
CREATE VIEW v_player_match_facts AS
SELECT
    sc.match_id,
    pm.account_id,
    pm.hero_id,
    pm.team_id,
    pm.side,
    sc.status,
    sc.event_id,
    sc.region,
    sc.stage,
    sc.series_id,
    sc.patch_id,
    1 AS games,
    CAST(pm.side = sc.winning_side AS INTEGER) AS wins,
    pm.kills,
    pm.deaths,
    pm.assists,
    pm.net_worth,
    pm.last_hits,
    pm.denies,
    pm.damage,
    pm.healing,
    sc.duration_s,
    -- Abandoned players stay in results but are excluded from per-minute rates (section 11).
    CAST(pm.abandoned_s IS NOT NULL AS INTEGER) AS abandoned,
    -- 1 for the match's MVP (v_match_mvp); mvp_estimated = 1 when that is our estimate.
    CAST(mvp.account_id IS NOT NULL AS INTEGER) AS mvp,
    CAST(COALESCE(mvp.source = 'estimated', FALSE) AS INTEGER) AS mvp_estimated
FROM v_match_scope AS sc
JOIN player_match AS pm ON pm.match_id = sc.match_id
LEFT JOIN v_match_mvp AS mvp ON mvp.match_id = pm.match_id AND mvp.account_id = pm.account_id;

-- One row per hero per side per eligible or eligible_no_sides match (a hero appears at most
-- once per match, so this is also one row per hero per match).
CREATE VIEW v_hero_match_facts AS
SELECT
    sc.match_id,
    pm.hero_id,
    pm.side,
    sc.status,
    sc.event_id,
    sc.region,
    sc.stage,
    sc.series_id,
    sc.patch_id,
    1 AS picks,
    CAST(pm.side = sc.winning_side AS INTEGER) AS wins,
    pm.kills,
    pm.deaths,
    pm.assists,
    pm.net_worth,
    pm.damage,
    pm.healing,
    sc.duration_s,
    CAST(pm.abandoned_s IS NOT NULL AS INTEGER) AS abandoned
FROM v_match_scope AS sc
JOIN player_match AS pm ON pm.match_id = sc.match_id;

-- One row per ban in a counted match. team_id is the banning side's team (match_side), NULL
-- for eligible_no_sides games.
CREATE VIEW v_hero_ban_facts AS
SELECT
    sc.match_id,
    d.hero_id,
    d.side,
    sc.status,
    sc.event_id,
    sc.region,
    sc.stage,
    sc.series_id,
    sc.patch_id,
    ms.team_id
FROM v_match_scope AS sc
JOIN draft AS d ON d.match_id = sc.match_id AND d.kind = 'ban'
LEFT JOIN match_side AS ms ON ms.match_id = sc.match_id AND ms.side = d.side;

-- Per side per match team totals from the 720 s snapshot (soul lead at 12:00).
CREATE VIEW v_side_souls_720 AS
SELECT sn.match_id, pm.side, SUM(sn.net_worth) AS net_worth_720, COUNT(*) AS players
FROM snapshot AS sn
JOIN player_match AS pm ON pm.match_id = sn.match_id AND pm.account_id = sn.account_id
WHERE sn.t_s = 720
GROUP BY sn.match_id, pm.side;

-- Largest soul deficit share a side faced at any snapshot (used for comeback wins).
-- Snapshot times the API records for a match: 180, 360, 540, 720, 900 s, then every 300 s,
-- plus the end of the match (plan section 4; checked on match 152324662).
CREATE VIEW v_expected_snapshot AS
SELECT m.match_id, t.t_s
FROM match AS m
CROSS JOIN LATERAL (
    SELECT DISTINCT unnest(
        list_filter([180, 360, 540, 720, 900] || range(1200, m.duration_s, 300), lambda x: x < m.duration_s)
        || [m.duration_s]
    ) AS t_s
) AS t;

-- Share = (opponent souls - own souls) / (combined souls); only complete snapshots count, and
-- all_complete says whether every expected snapshot is there with all 12 players (a missing one
-- could hide a larger deficit).
CREATE VIEW v_side_max_deficit AS
WITH recorded AS (
    SELECT
        sn.match_id,
        sn.t_s,
        SUM(sn.net_worth) FILTER (WHERE pm.side = 'amber') AS amber_nw,
        SUM(sn.net_worth) FILTER (WHERE pm.side = 'sapphire') AS sapphire_nw,
        COUNT(*) FILTER (WHERE pm.side = 'amber') = 6
            AND COUNT(*) FILTER (WHERE pm.side = 'sapphire') = 6 AS complete
    FROM snapshot AS sn
    JOIN player_match AS pm ON pm.match_id = sn.match_id AND pm.account_id = sn.account_id
    GROUP BY sn.match_id, sn.t_s
),
match_t AS (
    SELECT e.match_id, e.t_s, r.amber_nw, r.sapphire_nw, COALESCE(r.complete, FALSE) AS complete
    FROM v_expected_snapshot AS e
    LEFT JOIN recorded AS r ON r.match_id = e.match_id AND r.t_s = e.t_s
)
SELECT
    t.match_id,
    s.side,
    MAX(
        CASE s.side WHEN 'amber' THEN t.sapphire_nw - t.amber_nw ELSE t.amber_nw - t.sapphire_nw END
        / NULLIF(t.amber_nw + t.sapphire_nw, 0)
    ) FILTER (WHERE t.complete) AS max_deficit_share,
    BOOL_AND(t.complete) AS all_complete
FROM match_t AS t
CROSS JOIN (VALUES ('amber'), ('sapphire')) AS s (side)
GROUP BY t.match_id, s.side;

-- First guardian per match: the destroyed guardian with the smallest destroyed_s. No row when
-- both sides took one in that same second: times are whole seconds, so nobody was first.
-- Same rule as dlns.domain.objectives.first_guardian.
CREATE VIEW v_first_guardian AS
WITH earliest AS (
    SELECT match_id, taken_by_side, destroyed_s
    FROM objective
    WHERE kind = 'guardian' AND destroyed_s IS NOT NULL
    QUALIFY destroyed_s = MIN(destroyed_s) OVER (PARTITION BY match_id)
)
SELECT match_id, MIN(taken_by_side) AS taken_by_side, MIN(destroyed_s) AS t_s
FROM earliest
GROUP BY match_id
HAVING COUNT(DISTINCT taken_by_side) = 1;

-- One row per team per eligible match (eligible_no_sides games have no team identity).
CREATE VIEW v_team_match_facts AS
WITH sides AS (
    SELECT
        sc.*,
        ms.side,
        ms.team_id,
        opp.team_id AS opponent_team_id,
        CASE ms.side WHEN 'amber' THEN 'sapphire' ELSE 'amber' END AS opponent_side
    FROM v_match_scope AS sc
    JOIN match_side AS ms ON ms.match_id = sc.match_id
    JOIN match_side AS opp ON opp.match_id = sc.match_id AND opp.side <> ms.side
    WHERE sc.status = 'eligible'
),
player_totals AS (
    SELECT
        match_id,
        side,
        SUM(kills) AS kills,
        SUM(deaths) AS deaths,
        SUM(assists) AS assists,
        SUM(net_worth) AS net_worth,
        SUM(damage) AS damage,
        SUM(healing) AS healing,
        COUNT(damage) = COUNT(*) AS damage_complete,
        COUNT(healing) = COUNT(*) AS healing_complete
    FROM player_match
    GROUP BY match_id, side
),
objective_totals AS (
    SELECT
        match_id,
        taken_by_side AS side,
        COUNT(destroyed_s) AS objectives_taken,
        COUNT(destroyed_s) FILTER (WHERE kind = 'guardian') AS guardians_taken,
        SUM(player_damage) AS objective_damage
    FROM objective
    GROUP BY match_id, taken_by_side
),
mid_boss_totals AS (
    SELECT
        match_id,
        COUNT(*) AS match_mid_boss_claims,
        COUNT(*) FILTER (WHERE claimed_by_side = 'amber') AS amber_claims,
        COUNT(*) FILTER (WHERE claimed_by_side = 'sapphire') AS sapphire_claims
    FROM mid_boss
    GROUP BY match_id
)
SELECT
    s.match_id,
    s.team_id,
    s.opponent_team_id,
    s.side,
    s.status,
    s.event_id,
    s.region,
    s.stage,
    s.series_id,
    s.patch_id,
    1 AS games,
    CAST(s.side = s.winning_side AS INTEGER) AS wins,
    pt.kills,
    pt.deaths,
    pt.assists,
    pt.net_worth,
    CASE WHEN pt.damage_complete THEN pt.damage END AS damage,
    CASE WHEN pt.healing_complete THEN pt.healing END AS healing,
    s.duration_s,
    COALESCE(ot.objectives_taken, 0) AS objectives_taken,
    COALESCE(ol.objectives_taken, 0) AS objectives_lost,
    COALESCE(ot.guardians_taken, 0) AS guardians_taken,
    -- Team-level objective damage: damage dealt by players to objectives the team attacked.
    COALESCE(ot.objective_damage, 0) AS objective_damage,
    CAST(fg.match_id IS NOT NULL AS INTEGER) AS first_guardian_decided,
    CAST(fg.taken_by_side IS NOT DISTINCT FROM s.side AS INTEGER) AS first_guardian,
    CASE s.side WHEN 'amber' THEN COALESCE(mb.amber_claims, 0)
        ELSE COALESCE(mb.sapphire_claims, 0) END AS mid_boss_claims,
    COALESCE(mb.match_mid_boss_claims, 0) AS match_mid_boss_claims,
    -- Soul lead at 12:00: NULL when the 720 s snapshot is missing or incomplete.
    CASE WHEN own.players = 6 AND opp.players = 6
        THEN own.net_worth_720 - opp.net_worth_720 END AS soul_lead_720,
    -- Comeback: won after trailing by >= 10% of combined souls at some snapshot [A, tune].
    CAST(COALESCE(s.side = s.winning_side AND md.max_deficit_share >= 0.10, FALSE) AS INTEGER)
        AS comeback_wins,
    -- Wins where we can tell: a comeback was seen, or no snapshot was missing or incomplete.
    CAST(
        COALESCE(
            s.side = s.winning_side AND (md.max_deficit_share >= 0.10 OR md.all_complete), FALSE
        ) AS INTEGER
    ) AS comeback_decided_wins
FROM sides AS s
JOIN player_totals AS pt ON pt.match_id = s.match_id AND pt.side = s.side
LEFT JOIN objective_totals AS ot ON ot.match_id = s.match_id AND ot.side = s.side
LEFT JOIN objective_totals AS ol ON ol.match_id = s.match_id AND ol.side = s.opponent_side
LEFT JOIN v_first_guardian AS fg ON fg.match_id = s.match_id
LEFT JOIN mid_boss_totals AS mb ON mb.match_id = s.match_id
LEFT JOIN v_side_souls_720 AS own ON own.match_id = s.match_id AND own.side = s.side
LEFT JOIN v_side_souls_720 AS opp ON opp.match_id = s.match_id AND opp.side = s.opponent_side
LEFT JOIN v_side_max_deficit AS md ON md.match_id = s.match_id AND md.side = s.side;

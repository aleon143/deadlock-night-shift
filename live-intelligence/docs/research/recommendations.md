# Recommendations for the lead — Live Intelligence

2026-12-19. Keys in `[brackets]` refer to `bibliography.md`. Statements marked *(judgement)* are
engineering recommendations that no source states directly.

## a. Computer vision

**Digits (clock, team souls, kills): fixed ROIs + a small per-glyph classifier.**
1. Crop fixed regions from a versioned layout file (normalised coordinates, one profile per HUD
   version). Anchor on a stable icon to detect that the HUD is present and to correct small
   offsets [Wutti18]. A hard-coded layout is fine for one broadcast but must be versioned
   [Harris24]. The 2026-09-29 update brought "major UI changes" and a "refreshed event feed"
   [DLWiki], so only footage after that date is valid for templates.
2. Segment glyphs and classify with normalised template matching first; move to a small CNN
   (about 12 classes: 0–9, `:`, `k`/`.`/blank) if template accuracy falls on 720p or
   low-bitrate footage *(judgement)*. Published HUD work reports general OCR on game fonts as
   the bottleneck [Q3Vision] and uses supervised digit classifiers [Wutti18].
3. Do not run general OCR per frame. Apple Vision takes 131–207 ms per image on an M3 Max
   [ocrmac]. Tesseract needs inversion, upscaling, a border, `--psm 7` and a digit whitelist to
   work on small light-on-dark text [Tesseract].
4. Get training crops for free: align VOD frames to the API's per-match time series by game
   clock and label digit crops automatically [Shah21][DLAPI].

**Validation layer** (pattern from [ScoreSight]): field type + regex per ROI, confidence
threshold, reject instead of guess. Add game rules *(judgement)*: clock is monotonic at
+1 s per second; kills never decrease; souls change by a bounded amount per second.

**Temporal stabilisation** *(judgement, consistent with [ScoreSight] averaging and [Harris24]
interpolation)*: accept a new value only after it is read in k of the last n samples
(for example 2 of 3 at 2–4 fps), carry the last accepted value forward, and expose "age since
last confirmed read" per field so the model can treat stale fields as missing.

**Kill feed:** detect new rows by template-matching the fixed row structure and kill icon;
identify heroes by matching portraits against the API's hero icons (`/v1/assets/heroes`
[DLAPI]); attribute team by row colour. Use Apple Vision [ocrmac] only for player names and
only once per new row. Deduplicate with a key of (killer, victim, clock bucket), since a row
stays on screen for several seconds. Cross-check: each kill-feed row must coincide with a +1
on the top-bar kill counter; the counter is the authority.

**Replay and non-live suppression:** the main gate is the clock *(judgement)*: if the HUD is
absent, or the clock goes backwards or stops while the stream runs, mark the segment
non-live, freeze state, and emit no events. Treat replays as a second view of a past event
[SoccerNetV2]. An optional second signal is detecting the broadcast's transition stinger and
pairing start with end [Javed22][Zhao12]. Stream stalls during ad filtering are gaps, not
pauses [Streamlink].

## b. Win-probability model

**Model family:** gradient-boosted trees as the main model, logistic regression as the
baseline and fallback. Evidence: Riot's broadcast model is XGBoost [RiotWP23]; LightGBM was
best mid-game and logistic regression best early in [Junior23]; trees beat neural networks on
medium tabular data [Grinsztajn22]; the Deadlock prior art ships a logistic GLM on team
differences as its interpretable model [DWP]. Skip sequence models for now. Prefer one model
with game time as a feature over per-time-bucket models [VladWP] to avoid jumps at bucket
edges *(judgement)*.

**Features** (all visible on the spectator HUD or derivable from it):
- game time; soul lead as a share, `(A − B) / (A + B)` [RiotWP23], plus the absolute lead. The
  game's comeback rules key off a percentage gap (first 3k ignored, maximum at 20%) [DLWiki],
  so the relative lead is the natural scale;
- kill difference; heroes alive per team [DWP][RiotWP23];
- objectives remaining per team: Guardians (3), Walkers (3), Base Guardians (6), Shrines (2),
  Patron phase [DLWiki];
- Mid Boss kills, active Rejuvenator credits and time left (credits last 3 minutes) [DLWiki];
- short-window trends (soul-lead change over 60 s and 180 s) *(judgement)*;
- lead × time interactions for the logistic model [Stern94];
- optional: draft and team-strength prior (small gain in [Xeno22]).

**Training samples:** build from `/v1/matches/metadata` time series, objectives and Mid Boss
data [DLAPI]. One row per match per fixed interval (30–60 s), label = final winner
[Lock14][Yang16]. Add a random time offset per match so rows are not all on round minutes.
Weight rows by 1 / (rows in match) so long matches do not dominate *(judgement)*. Mirror each
row (swap teams, flip label) to remove side bias, unless side is a wanted feature. Use only
features available at that timestamp; never match duration or fraction elapsed [Junior23].
Exclude Street Brawl, bot and abandoned matches [DLAPI].

**Noisy and missing inputs:** pass unread fields as NaN to the GBDT [XGB16] and train with
augmentation that imitates the CV front end: random field dropout, stale values, small
digit errors *(judgement)*. Keep the logistic model on (time, soul lead) as the fallback when
most fields are missing.

**Domain and patch shift:** train on recent high-rank public matches; evaluate separately on
Night Shift matches [Hodge17][Xeno22]. One patch moved mean match length by about 2.7 minutes
and end-game net worth by 15% [DLAPIBlog], and the 2026-11-26 patch changed comeback rules
[DLWiki]. Restrict or up-weight training data to the current era and keep a patch-era id.
Note that `average_badge_team*` is null after 2026-07-30 [DLAPI]; a rank filter for recent
matches needs another route (this was not resolved here).

**Splits:** group by `match_id` in every split [SklCV][DWP]. Chronological: train on older
matches, calibrate on the next block, test on the newest. Never shuffle rows.

**Calibration:** isotonic regression on the calibration block when it has well over 1,000
*matches*; sigmoid when smaller, including any recalibration on league matches
[SklCal][ZE02][NM05]. Temperature scaling only if a neural model is added [Guo17].

**Evaluation protocol:**
- log loss and Brier with the reliability/resolution/uncertainty split [Brier50][Murphy73];
- ECE with equal-mass bins, bin count stated [Nixon19]; [Kim20] reports about 0.6–1.1% on LoL;
- reliability diagrams overall and per game-time bucket (0–10, 10–20, 20–30, 30+ minutes),
  since late-game calibration is where models fail [Robberechts21];
- confidence intervals by bootstrap over matches, not rows;
- baselines: constant 50%, logistic on (time, soul lead), and if practical the released
  [DWP] models;
- the same metrics with CV-style noise injected, and on CV-derived features from real VODs;
- accuracy only as a secondary number [Choi23].

**Display policy:** refresh on events (kill, objective, Mid Boss) plus a timeout, and coalesce
bursts [EventGate26]. Score what was displayed, carried forward in time [EventGate26]. Riot
shows its number after key plays and states it is not a prediction of the winner [RiotWP23];
label ours as an estimate.

## c. OBS integration on macOS

- **Overlay:** a web page on `http://127.0.0.1:<port>/overlay`, transparent by default in an
  OBS Browser Source [OBSBrowser]. Push state by SSE or WebSocket with reconnect. No OBS
  plugin, no build step [NSLens].
- **Control (optional):** obs-websocket v5 on port 4455 with password [OBSWS]. Use
  `PressInputPropertiesButton`/`refreshnocache` to reload the source, or the `obs-browser`
  `emit_event` vendor request to push events [OBSBrowser]. Keep this adapter optional.
- **Frames:** recorded VOD file → ffmpeg; live → `streamlink -O` piped to ffmpeg, raw frames
  to Python [Streamlink]. Drop frames and crop inside ffmpeg; start with software decode
  [FFmpeg]. If the operator already has the feed in OBS, `GetSourceScreenshot` at 1–2 fps is
  a simple alternative [OBSWS]. Virtual Camera is not recommended as the main path [OBSVCam].
- **This machine (checked 2026-12-19):** `ffmpeg`, `streamlink`, `yt-dlp` and `tesseract` are
  not on PATH; Python is 3.12.7; macOS is 26.6.2. The project's setup instructions must
  install ffmpeg and streamlink.
- **Terms of service:** the Twitch terms could not be read in this review. Until the owner
  has read them: process frames in memory, do not redistribute or re-host footage, keep
  downloaded VODs out of Git, do not use account tokens with Streamlink [Streamlink], and
  credit the Deadlock API [DLAPI].

## d. Deadlock mechanics (as of 2026-12-19; source [DLWiki] unless noted)

| Fact | Value | Caveat |
| --- | --- | --- |
| Lanes | 3 | 4 before the 2025-02-25 map rework |
| Teams | The Hidden King, The Archmother | Renamed 2026-01-22 from Amber Hand / Sapphire Flame. Mapping to API `Team0`/`Team1` not verified |
| Per team | 3 Guardians, 3 Walkers, 6 Base Guardians, 2 Shrines, 1 Patron | Both Shrines must fall before the Patron takes damage |
| Lane Guardian | 5,500 HP; bounty 1,375 to each living hero | Bounty 1,500 → 1,250 (2026-06-30) → +10% (2026-09-16) |
| Walker | 6,000 HP rising as others fall; bounty 3,675; each one destroyed unlocks an Extra Slot for the team | Slot rule since 2025-11-21; bounty +5% on 2026-09-16 |
| Patron | Two phases; 12,000 base HP; the Weakened Patron takes damage only from inside the pit | Defender resist added 2025-12-17 |
| Mid Boss | Present from match start; respawns 7, then 6, then 5 minutes after each death | HP, damage and roar changed 2026-10-30 and 2026-11-26 |
| Rejuvenator | 3 crystals drop after the kill; either team can claim each with a heavy melee; a credit revives in place and lasts 3 minutes | Timer scales with net-worth lead since 2026-11-29 |
| Soul Urn | First at 10:00, then every 5 minutes; reward 250 + 70 per minute; bonus for the trailing team | Reworked three times in May–June 2026 |
| Unstable Rift | First at about 11 minutes (10–12), then every 6–8; capture point on a side-lane bridge; 1,482 souls + 222 per minute from minute 13 | Split from the Urn 2026-06-30; trailing-team bonuses changed 2026-11-26/30 |
| Comeback rules | Trailing team earns up to 28.5% more from troopers, haunts and objectives; first 3k of deficit ignored; maximum at a 20% gap | Reduced about 5% on 2026-11-26 |
| Neutrals | Renamed "Haunts"; Golden Statues renamed "Buff Containers" | 2026-09-29 |
| Typical length | About 36 minutes after 2026-03-06 (33 before) | [DLAPIBlog]; later patches not measured |

Not covered: Base Guardian and Shrine HP and bounties, Sinner's Sacrifice details, and the
exact layout of the current spectator HUD.

## e. Open risks

1. **HUD drift.** Any patch can move or restyle HUD elements; layout profiles need a self-check
   (anchor match score) that fails loudly.
2. **Patch drift in the model.** Economy and comeback rules changed on 2026-11-26; data from
   before that date is a different distribution.
3. **Ranked-to-league shift**, with too few league matches to recalibrate precisely
   [Hodge17]; report league metrics with wide intervals.
4. **Broadcast HUD ≠ default spectator HUD.** The league may use a custom overlay, cover the
   HUD with casters or sponsor graphics, or show player-perspective views where team souls
   are not visible. Not checked in this review.
5. **Correlated snapshots** overstate sample size; all intervals must be per match.
6. **Stream delay and ads.** The live estimate lags the game by the stream delay, and ad
   filtering creates gaps [Streamlink].
7. **Legal.** Twitch terms unread; treat capture as local analysis only until the owner
   confirms.
8. **Source quality.** Several CV references were verified by title and abstract only, and
   mechanic values come from a community wiki, not from Valve's notes.
9. **API dependence.** Rate limits are by megabytes read, and the SQL endpoint is being
   removed [DLAPI]; cache every download.

# Audit: dlns-stats.co.uk (functional reference for the DLNS hackathon dashboard)

Audit date: 2026-12-15. Method: about 26 sequential `curl` requests to dlns-stats.co.uk, roughly 1.5 s apart, with a generic browser User-Agent. I also read the site's public GitHub repo (`Jonesyboy07/dlns-stats-site`, MIT) via the GitHub API, raw.githubusercontent and a sparse clone. **I did not call any `/db/*` JSON endpoint, because robots.txt disallows `/db/`.** What those endpoints do comes from the published OpenAPI spec and the frontend source, not from live calls.

Legend: **[SAW]** = observed directly in a fetched page or file. **[SRC]** = read in the site's public source code or docs on GitHub. **[INF]** = my inference.

---

## 1. Ownership, licensing, robots, data source, affiliation

### robots.txt [SAW] (https://dlns-stats.co.uk/robots.txt), verbatim
```
User-agent: *
Allow: /

# Canonical sitemap location
Sitemap: https://dlns-stats.co.uk/sitemap.xml

# Avoid internal API and admin crawling; keep assets crawlable for rendering.
Disallow: /db/
Disallow: /admin/
Disallow: /react-admin
Disallow: /interviews/upload

# Optional: allow crawl of docs and app pages
Allow: /api/docs
Allow: /api/openapi.json
```
- The site has no "don't scrape" statement and no Terms of Use page. Neither `/about` nor `/terms` is a route in the React router [SRC: `App.js` route list].
- The JSON API under `/db/` is disallowed for crawlers. If we build an automated pipeline, it should **not** hit `/db/` routinely. Better options are the GitHub repo's `data/matches.json` or deadlock-api.com directly [INF].
- The app has a per-IP rate limit of 60 requests/minute, held in memory [SRC: `docs/ANALYTICS.md`]. That doc is about analytics, so the limit may only apply there [INF].

### Licensing [SAW/SRC]
- OpenAPI `info.license`: **MIT** (https://dlns-stats.co.uk/api/openapi.json, `"license": {"name": "MIT"}`, version `2026.04`).
- GitHub repo licence: **MIT**, "Copyright (c) 2025 DLNS Stats" (https://github.com/Jonesyboy07/dlns-stats-site/blob/main/LICENSE). The repo was created 2025-09-28 and last pushed 2026-12-13. It is active and has 1 star.
- The README credits replay demo parsing to "boon by Peter Xenopoulos (MIT)".

### Who runs it [SAW]
- The author/maintainer is **"Jonesy"**: GitHub `Jonesyboy07`, Discord handle `j0nesy_` / `J0nesy_`, Ko-fi `ko-fi.com/jonesy_alr`. This comes from the `window.__DLNS_HELP_CONFIG__` blob embedded in every page and from https://dlns-stats.co.uk/community.
- A site banner says: "We are looking for someone to help submit matches weekly! Reach out to J0nesy_ on discord for information." So match entry is a **manual, volunteer-run process** [SAW].
- Stack: Python Flask, SQLite and Flask-Caching, with a React/Vite frontend (Tailwind) and a CDN at `cdn.dlns-stats.co.uk` [SAW: help config; SRC: README].

### Data source [SRC]
- Match data comes from **deadlock-api.com**: `https://api.deadlock-api.com/v1/matches/{match_id}/metadata` (`backend/main.py` line 68). Hero and item assets come from `https://api.deadlock-api.com/v1/assets/*` (`backend/constants.py`). Player names come from the Steam Web API `ISteamUser/GetPlayerSummaries`.
- The `game_version`/patch for each match is derived from the GameTracking-Deadlock commit history and the Steam news feed [SRC: `docs/db_schema.md`, `backend/steam_news.py`].
- Replays (`.dem`) are optionally parsed for per-second souls/K/D/A. They come from Valve's replay host (Valve deletes demos within weeks) and from a private share [SRC: `docs/INGESTION.md`].
- **The public site does not state its data source anywhere.** No page footer or about text mentions deadlock-api.com [SAW: home, match and help prerenders; SRC: grep of `frontend/src` for "deadlock-api" found only code paths, no UI credit].

### Tournament metadata (the important part) [SRC]
- deadlock-api does not know about teams or events. The tournament layer is **hand-curated**:
  - `data/matches.json` in the repo has this shape: `series[].title` → `weeks[].week` → `games[]` {`team_a`, `team_b`, `region`, `title` (stage), `match_vod`} → `matches[]` {`game`, `match_id`, `team_a_side` (0=Amber, 1=Sapphire), `match_vod`, optional `forfeit`/`unavailable`}.
  - On top of that there are an admin UI (`/admin/matches`, `/admin/brackets`), `data/brackets.json`, and a key-protected `POST /api/match-submissions` (header `X-API-Key`).
- `data/team_identities.json` maps renames. Example: "Melee Creeps" until week 63, then "Cloud9" from week 64.

### Affiliation with Night Shift organizers [SAW + INF]
- The site does **not** explicitly claim to be official or affiliated. It describes itself as a "Deadlock Night Shift match statistics" site.
- It links the official DLNS channels on `/community` [SRC: `data/community.json`]: YouTube `@DeadlockNightShift`, Twitch `deadlocknightshift` ("live DLNS streams every Wednesday"), X `@DLNightShift`, Discord `discord.gg/PXru7ZFBuw`, merch `shop.dlns.gg` ("official DLNS merch") and Patreon `deadlocknightshift`.
- The help text says "You can also subscribe to the DLNS patreon to support them". Calling DLNS "them" suggests the site is a **community/fan project that is friendly with the organizers but separate from them** [INF]. It hosts "interviews" and shows stream status, which suggests a close working relationship [INF].
- It has no Valve disclaimer and no "not affiliated with Valve" text [SAW].

---

## 2. Pages and navigation

Header nav [SRC: `frontend/src/components/nav/navConfig.js`]:
- **Night Shift** ▾ : This week (`/week`), Matches (`/matchlist`)
- **Teams** ▾ : Players (`/players`), Teams (`/teams`)
- **Stats** ▾ : Heroes (`/heroes`), Items (`/items`), All stats (`/stats`)
- **Community** (`/community`)
- Header search box ("Search players, teams and heroes"; pressing `/` focuses it), Login/Logout via Discord OAuth, and a settings menu that includes a spoiler-free mode.

Routes [SRC: router in `/public/react-app/chunks/App.js`]: `/`, `/home`, `/matchlist`, `/matches/:matchId` (alias `/match/:matchId`), `/series/:matchId`, `/week`, `/week/:week`, `/players`, `/player/:accountId` (alias `/users/:accountId`), `/player/:accountId/hero/:heroId`, `/teams`, `/team/:teamName`, `/heroes`, `/hero/:heroId`, `/items`, `/item/:itemId`, `/stats`, `/search`, `/help`, `/community`, `/updates`, `/privacy`, `/interviews/`, plus admin routes (`/admin/*`, `/react-admin*`).

Sitemap (https://dlns-stats.co.uk/sitemap.xml, 1,512 URLs, lastmod 2026-11-26) [SAW]: 753 `/matches/`, 570 `/player/`, 67 `/week/`, 67 `/team/`, 44 `/hero/`, plus the index pages.

Real example URLs (all fetched, HTTP 200) [SAW]:
- Home: https://dlns-stats.co.uk/
- Match list: https://dlns-stats.co.uk/matchlist
- Match: https://dlns-stats.co.uk/matches/143856448 (Cloud9 vs Yfp, Week 66 Game 2, NA, 26 Nov 2026)
- Match (week 1): https://dlns-stats.co.uk/matches/38787362 (Hydra Nation vs PKP, Week 1 Game 1, NA, 14 Aug 2025)
- Match with no event: https://dlns-stats.co.uk/matches/21458466 (09 Oct 2024, "Amber won", no teams)
- Week: https://dlns-stats.co.uk/week/66
- Player: https://dlns-stats.co.uk/player/1929552341
- Team: https://dlns-stats.co.uk/team/Cloud9 (slug or name, URL-encoded, e.g. `/team/Hydra%20Nation`)
- Hero: https://dlns-stats.co.uk/hero/1 (Infernus)
- Lists: https://dlns-stats.co.uk/players, https://dlns-stats.co.uk/teams, https://dlns-stats.co.uk/heroes, https://dlns-stats.co.uk/items, https://dlns-stats.co.uk/stats/
- Other: https://dlns-stats.co.uk/help, https://dlns-stats.co.uk/community, https://dlns-stats.co.uk/privacy, https://dlns-stats.co.uk/search?q=cloud9
- API docs: https://dlns-stats.co.uk/api/docs, https://dlns-stats.co.uk/api/openapi.json

Rendering model [SAW]: every page is a Flask shell of about 82–87 KB with a small server-rendered "prerender" snapshot (an HTML table for SEO). A React entry bundle (`/public/react-app/<entry>.js`, e.g. `matchlist.js`, `match_detail.js`) mounts on `#root`, replaces the snapshot, and loads its data via `fetch('/db/...')`. There is no `__NEXT_DATA__`.

---

## 3. Per-page features

Columns marked [SAW] are exactly as shown in the server prerender. Columns marked [SRC] are labels taken from the React source; they are what a JS-enabled browser shows, but I did not render them myself.

### Home `/` [SAW prerender, SRC React]
- Prerender table "Latest matches": `Date | Match | Game | Winner` (20 rows).
- React version [SRC `HomePage.jsx`, `App.js`]:
  - "Recent Series" grouped by event+week: series cards with the score (wins_a–wins_b), per-game links, a "Watch VOD" link and "All series →".
  - A "Load more" button. It fetches 3 pages × 20 matches at a time from `/db/matches/latest/paged?include_players=0`.
  - Sidebar: "Quick Search", "This Season" (team standings, linked to `/team/...`), Twitch stream status strip ("Checking stream status…"), and a "Contribute" card.

### Match list `/matchlist` → see §5.

### Match detail `/matches/{id}` [SAW prerender, SRC `MatchDetail.jsx`]
- Header: `Night Shift · Week 66 · Game 2 · NA · 26 Nov 2026 · Cloud9 won in 30:27`. Breadcrumb: `Home / Night Shift Week 66 / Cloud9 vs Yfp`.
- Prerender: one table per team, columns `Player | Hero | K/D/A | Souls | Damage | Result`, plus links to the week and both team pages.
- React version:
  - Scoreboard laid out side by side by lane: `Heal | Obj | Souls | DMG | Player | Lane | Player | DMG | Souls | Obj | Heal`. Lanes are York, Broadway, Greenwich (in source also "Home").
  - Series games strip and previous/next match navigation (`/db/matches/{id}/adjacent`).
  - Hero bans in ban order (`/db/matches/{id}/bans`).
  - Replay ZIP download button (`/db/matches/{id}/replay`).
  - Four tabs:
    - **graphs**: metric selector Souls / Damage / Objective Damage / Healing; "Souls Comparison", "Souls Difference" (team net-worth lead over time, Chart.js); "Total Souls" and "Total Damage" bars; damage-source and soul-source breakdowns.
    - **build**: "Final Items" (12–16 slots), "Ability Point Order", item purchase timeline.
    - **timeline**: map replay from per-second position trails (`/positions`), event feed of objectives, mid boss and deaths (`/events`), lanes view, roster, transport/playback controls.
    - **laning**: lane matchups and laning-phase stats.
- This one page makes about 13 XHR calls (players, adjacent, bans, build, timeline, demo, events, positions, series, heroes, items/names, weeks…). It is heavy [SRC].

### Week page `/week`, `/week/{n}` [SAW prerender, SRC `WeekPage.jsx`, `components/week`]
- Title: "Night Shift Week 66 — Results & Standings". Prerender text: "Results, series and hero picks for 12 games in Night Shift Week 66."
- Prerender "Matches" table: `Match | Game | Winner | Date`, with links to every team that played.
- React version:
  - Week selector ("All weeks", filter by team: "No weeks match that team.").
  - "Match Results" panel and brackets with format, `ban_pattern` and `bans_per_team` (from `/db/nightshift/{week}`).
  - Hero chart toggle: Picks / Bans / Picks + bans. Facts strip: Patch, New hero, Stream. Game VODs.
  - Page tabs: `PAGE_TABS = ["o","2","3","4"]` with labels `Overview, Tab 2, Tab 3, Tab 4`. **Three of the four tabs are unfinished placeholders** [SRC].
- An optional `event_title` query switches between events (Night Shift, Fight Night, Night Shift Open 1).

### Players `/players` [SAW prerender, SRC `PlayersList.jsx`]
- Prerender: `Player | Games | Wins | Win rate`, sorted by games. Top rows: together 241 / 131 / 54.4%; Dimov 235 / 147 / 62.6%; Tas 229.
- React columns: `Player | Team | Steam ID | Games | Record | Win rate`, with an "All games" toggle and a name filter. Data comes from `/db/players`, which returns only account_id, persona_name and match_count.

### Player `/player/{account_id}` [SAW prerender, SRC `components/player`]
- Prerender summary line: "2 games, 2 wins (100.0%), 64 kills + assists". Tables:
  - "Hero pool": `Hero | Games | Wins | Win rate`
  - "Recent matches": `Date | Match | Game | Opponent | Winner`
- React panels: Personal Bests (Best KDA, Longest win, Most hero dmg, Most souls, Win streak), Hero pool, Hero × Week heat grid, Team Tenure, Teammates ("Most games together · win rate together"), Opponents (by Players/Teams), Damage Profile, Souls Profile, Death Profile (Deaths/game, Deaths/min, Avg death time, by game phase), Items & Build (signature items ≥3,200 souls, "Build 1/2…"), Best/Worst records.
- Match history table:
  - Columns: `Date | Week | Hero | Opponent | Result | K / D / A | KDA | Souls | Souls/min | Dmg/min | Lane | Dur | VOD`
  - Sort options: Newest/Oldest first, KDA high↔low, Souls high↔low, Length long↔short
  - Filters: All/Wins/Losses, side (Hidden King / Archmother / Both)
- Player × Hero page `/player/{id}/hero/{heroId}`: Performance Trend, Item Build, Ability Build, Matchups; metrics KDA, Souls/min, Lane.

### Teams `/teams` [SAW prerender, SRC `TeamsList.jsx`]
- Prerender: `Team | Games` sorted by games: Abrahams 186, Leviathan 126, Melee Creeps 124, Buff Enjoyers 93…
- **The prerender list contains case-variant duplicates**: "Melee Creeps" 124 / "MELEE CREEPS" 42 / "melee creeps" 8; "Bird with Clock" / "BIRD WITH CLOCK" / "Bird With Clock"; "FPS Lounge" / "FPS LOUNGE" / "fps lounge"; "Virtus.pro" / "VP"; "1win Team" / "1win" [SAW].
- React columns: `Team | Matches | Latest NS` (W–L record). Per the API docs, `/db/teams` merges renames via slugs, but only one identity (Cloud9) is defined in `team_identities.json` [SRC]. So case variants probably still appear as separate teams [INF].

### Team `/team/{name}` [SAW prerender, SRC `components/team`]
- Prerender: "7 games, 6 wins and 1 loss (85.7% win rate)". Tables:
  - "Roster": `Player | Games`
  - "Recent matches": `Date | Match | Game | Opponent | Winner`
- React panels: Roster (`Player | GP | KDA | Souls/min | DMG/min | Win rate`, "Signature heroes"), Series (`Date | Opponent | Score`), Hero Pool / Hero Usage (More/Fewer picks), "How They Win" (Avg game, Longest win, compared to "League avg"), "Result by Game Length", a Leaderboard (Games/KDA/Damage/Net worth/Win rate), and Night Shift vs Fight Night split.

### Heroes `/heroes` [SAW prerender, SRC `HeroesList.jsx`]
- Prerender: `Hero | Games | Wins | Win rate`, 44 heroes. Paradox has the most games (472, 55.5%); Deadman Danny has the fewest (10).
- React: hero cards with a name search and Sort by A–Z / Pick rate / Win rate.

### Hero `/hero/{id}` [SAW prerender, SRC `HeroDetail.jsx`, `components/heroes`]
- Prerender: "285 games, 147 wins (51.6%), 3.2% of all player appearances". "Top players" table: `Player | Games | Wins | Win rate`.
- React panels: headline stats (Games played, Wins, Win rate, Pick rate, Ban rate, Souls, Damage, Deaths), Meta Trend ("Picks per week · 8-week rolling win rate"), Bans ("Banned most by", "By ban slot", "Recent bans"), Matchups (With/Against, "Best Duo", Head-to-Head, Min games filter), Item Builds, Ability Build, Lane Profile, Side Split, Game-Length Profile, Souls Curve, Combat & Economy (Kills, Deaths, Assists, Last hits, Denies, Hit %, Healing, Objective dmg, Pings / game, Avg level), Records ("Best single games on this hero"), Recent Games ("Last 8 league games").

### Items `/items`, `/item/{id}` [SRC `ItemsList.jsx`, `components/items`]
- List columns: `Item | Tier | Slot | Cost | Games | Pick rate | Win rate | Sell rate | Med. buy` (median first-purchase time). Filters: Tier, Min games, weeks range, region.
- Item detail: Buy Timing, Build Path (what comes before and after), Common Pairings, Heroes who build it, Players who build it most, Item Damage, Recent Matches, "Pick and win rate by week or patch".

### Stats `/stats/` [SRC `Stats.jsx`, `components/stats`]
- Tabs: **overview, heroes, records, leaderboards**. Filter state is kept in the URL.
- Filters: `weeks=a-b` (defaults to the last two weeks), `region=All|EU|NA`, `event_title`. The Period picker shows "Patches · dates are Gameplay Updates".
- **Overview**: Matches, Unique players, Unique heroes, Avg match length, Longest, "Side balance" ("Amber win % by week"), "Match length".
- **Heroes**: "Hero meta" (Pick % / Win % / Ban %), "Pick rate vs win rate" scatter with quadrants (Popular & winning / Popular & losing / Niche & winning / Niche & losing), "Risers & fallers", "Most banned" ("Picked or banned, % of games").
- **Records**: the top 5 games for each stat.
- **Leaderboards**: every stat (Kills, Assists, KDA, Souls, Damage, Healing, Obj damage, Last hits, Denies…) by Average or Total.
- An in-app banner says "Season totals are being reworked." [SRC `App.js` string].

### Search `/search?q=` [SRC]
- Backed by `/db/search/suggest`. Suggests players, teams, heroes and match IDs, with keyboard navigation.

### Help, Community, Updates, Privacy, Interviews [SAW titles, SRC content]
- Help: contribution guide (see §1).
- Community: DLNS links, mods and creators.
- Updates: changelog from `/api/updates`.
- Privacy: first-party analytics only, no tracking cookies, an IP hash discarded daily, aggregates kept 13 months, a `dlns_optout` cookie, and DNT/GPC are honoured.
- Interviews: player interviews (an upload area exists for admins).

---

## 4. Entity relationships

[SAW links in prerenders, SRC API]
- **Match → Player** (`/player/{account_id}`), **Match → Hero** (`/hero/{id}`), **Match → Team** (`/team/{name}`), **Match → Week** (`/week/{n}`), **Match → Series** (`/db/series/{match_id}`: same team_a, team_b, event_title and event_week).
- **Week → Matches and Teams.** **Team → Roster players and Series.** **Player → Teams (tenure), Teammates, Opponents, Heroes (Player×Hero page).** **Hero → Top players, Items, Matchups.** **Item → Heroes and Players.**
- **Team names**: yes, curated per match (`event_team_a`/`event_team_b`). Rename history is handled via `team_identities.json`, which is sparse. Player-to-team is derived from which side they played on in a curated match [INF from schema].
- **Events/series**: `event_title` values "Night Shift", "Night Shift Open 1" (qualifier), and "Fight Night" (mentioned in titles and UI) [SAW/SRC]. "Season" is not a first-class concept; everything is a continuous week counter. Week 1 = 14 Aug 2025, week 66 = late Nov 2026 [SAW].
- **Stage labels**: "Finals", "Challenger", "Challenger Match", "QUALIFIERS" (inconsistent casing) [SRC `matches.json`].
- **Regions**: EU / NA per series [SAW: "NA" in the match header; SRC].
- **Patches**: yes. `game_version` per match, plus the patch list over the week range (`/db/stats/periods`) [SRC].
- **Draft/bans**: yes, bans are recorded per game in ban order with the banning team (`/db/matches/{id}/bans`, `/db/heroes/{id}/bans`, bracket `ban_pattern`, `bans_per_team`). Ban data exists only for games where a ban draft was entered [SRC: "over the games that have a ban draft recorded"]. Pick *order* is not recorded [INF: no field for it].
- **VODs**: per game and per series YouTube links [SRC].
- Non-league matches also exist (e.g. 21458466 from Oct 2024 with no event, teams shown as Amber/Sapphire), along with qualifier games labelled like "Qualifier R2 · match-82" [SAW on /player/1929552341].

---

## 5. /matchlist in detail

- **Rendering** [SAW + SRC]: a server prerender of the latest 20 rows (table `Date | Match | Game | Winner`, each row linking to `/matches/{id}`). The React app (`/public/react-app/matchlist.js` → `chunks/App.js`) then calls:
  - `GET /db/matches/latest/paged?page={n}&per_page=20[&hero=][&player=][&event_title=][&event_week=]`. `per_page` is capped at 20. The response includes `{page, per_page, total, total_pages, matches[]}`. Other documented params: `order=asc|desc`, `team=0|1`, `game_mode`, `match_mode`, `include_players=0`.
  - `GET /db/weeks` → mapping from match ID to {series, week, team_a, team_b, game, series_title, match_vod}.
- **React UI columns** [SRC]: `Week | Match | Winner`. Winner shows the team name, or the side "Hidden King" (team 0, amber) / "Archmother" (team 1, sapphire) when no team is known.
- **Filters** [SRC]: "Filter by series...", "Filter by week...", "Filter by hero..." (autocomplete), "Filter by player..." (autocomplete), each with a × clear button.
- **Pagination** [SRC]: "Showing …", "Page X of Y", Previous/Next. There is **no column sorting**.
- **Match count**:
  - The sitemap lists **753 match pages** [SAW]. This includes some non-league matches, e.g. the oldest ID 21458466 from 09 Oct 2024.
  - The repo's `data/matches.json` (last commit 2026-12-13) covers Night Shift weeks 1–59 with 242 series / 413 game entries, plus Night Shift Open 1 with 15 games [SRC]. Some entries are negative placeholder IDs for forfeits/unavailable games.
  - Weeks 60–66 exist on the site but not in the repo feed. They were entered via the admin/submission API [INF].
- **Dates**:
  - Earliest Night Shift game: **14 Aug 2025** (Week 1, match 38787362) [SAW].
  - Earliest match page in the sitemap: 09 Oct 2024 (21458466, non-event) [SAW].
  - Latest in the list: **26 Nov 2026** [SAW]. The week 66 page also lists "Aimerz+ vs Ntmr Game 3" dated **01 Dec 2026**, which is not at the top of the latest list [SAW]. That suggests the list is ordered by match ID rather than date, or that the snapshot is stale [INF].
- **Sample match IDs** [SAW on /matchlist prerender and match pages]:

| match_id | date | match | game | winner |
|---|---|---|---|---|
| 143856448 | 26 Nov 2026 | Yfp vs Cloud9 (Week 66, NA) | Game 2 | Cloud9 |
| 143834373 | 26 Nov 2026 | Yfp vs Cloud9 | Game 1 | Cloud9 |
| 143802104 | 26 Nov 2026 | Yfp vs Ntmr | Game 1 | Yfp |
| 143765824 | 26 Nov 2026 | Leviathan vs Buff Enjoyers | Game 3 | Leviathan |
| 143741712 | 25 Nov 2026 | Buff Enjoyers vs Leviathan | Game 2 | Buff Enjoyers |
| 38787362 | 14 Aug 2025 | Hydra Nation vs PKP (Week 1, NA, Finals) | Game 1 | Hydra Nation |
| 38783503 | Week 1 (date not fetched) | Abrahams vs 1win Team (EU, Finals) | Game 1 | (from matches.json) |

- **Best ID source for us** [INF]: `https://raw.githubusercontent.com/Jonesyboy07/dlns-stats-site/main/data/matches.json` (MIT). It is structured and includes teams, week, region, stage, side and VOD. It lags the live site by about 7 weeks. For the newest weeks, the sitemap or the server-rendered `/week/{n}` pages (allowed by robots) give IDs plus team names. Stats for each ID can then be pulled from deadlock-api.com or the deadlock MCP/parquet dumps.

---

## 6. Strengths, weaknesses, usability

**Strengths**
- Very deep per-match analysis: lane scoreboard, souls/damage graphs, builds, ability order, map replay from position trails, event timeline, laning tab, replay download, bans and VODs [SRC].
- Curated tournament layer (teams, weeks, regions, stages, bans, VODs, brackets) that deadlock-api lacks [SRC].
- Strong hero and item analytics: pick/ban/win rates, matchups and duos, meta trend, risers and fallers, quadrant scatter, buy timing [SRC].
- Player profiles with teammates, opponents, tenure, personal bests and death/souls/damage profiles [SRC].
- Documented OpenAPI, MIT licence, open source, SEO prerender, sitemap, spoiler-free mode, privacy-respecting analytics [SAW].

**Weaknesses and limitations**
- **Depends on a single volunteer for data entry**: the "help wanted" banner asks for someone to submit matches weekly [SAW]. The public feed in the repo lags the site [SRC].
- **Team identity is messy**: case-variant duplicates and splits like VP vs Virtus.pro in the team list [SAW /teams]. Only one rename is mapped.
- No real "season" or standings model. The week counter runs continuously (1–66), the week page has placeholder tabs "Tab 2/3/4" [SRC], and the app says "Season totals are being reworked." [SRC].
- The match list is thin: only Week/Match/Winner. It shows no score, duration, region, stage, patch or date in the React table, and has no sorting. It is capped at 20 per page with only prev/next [SRC].
- Inconsistent stage labels (Finals / FINALS / Finals Match; Challenger / CHALLENGER MATCH) [SRC].
- Mixed scope: non-league and qualifier matches appear (e.g. "Amber vs Sapphire", "Qualifier R1 · match-8") [SAW].
- Bans exist only for some games, and pick order is not recorded [SRC].
- Heavy client side: each match page fires about 13 XHRs. Every page ships an 82–87 KB shell with inline config and font lists. Without JS, only the minimal snapshot table is visible [SAW/SRC].
- The site does not credit its data source (deadlock-api) [SAW].
- Mobile: the markup is responsive (Tailwind `md:`/`lg:` breakpoints, a mobile nav panel, `min-h-11` touch targets on the week tabs) [SRC]. However, the wide 11-column match scoreboard and 13-column history table rely on horizontal scroll (`overflow-x-auto`) [SRC/INF]. I did not test on a device.
- Response times were 0.2–0.6 s for page shells [SAW]. JS and data load time was not measured.

---

## 7. Ideas for a better Night Shift dashboard

These are all [INF] proposals.
1. **Proper standings**: per region, per week and cumulative W–L, series and game differential, form (last 5), head-to-head matrix, and Elo/Glicko team ratings with a rating-over-time chart. Add win probability for upcoming series.
2. **Series-first match list**: score (2–1), duration, region, stage, patch, date, MVP. Sortable and filterable by team, region, stage, patch and hero. Expandable rows showing heroes and bans.
3. **Draft analytics**: ban priority by team, first-ban rates, "banned against team X", pick/ban presence per patch, and hero-pool depth per team (unique heroes, comfort picks). Flag where ban data is missing.
4. **Patch-aware meta**: hero win/pick deltas across patch boundaries, with Night Shift pro meta compared to public ranked high-elo meta (from deadlock-api's full dataset) to spot "pro-only" heroes.
5. **Team identity resolution**: normalise case variants and track rosters and renames over time. Measure roster stability and its effect on results.
6. **Side and objective analysis**: Amber vs Sapphire win rate by region and patch, first-objective, first mid-boss and Urn impact on win rate, comeback rate from soul deficits, and win probability vs souls lead curves.
7. **Player role and lane metrics** normalised per minute and compared to league average and to the same hero (percentiles). Add a "carry share" (souls/damage share of team), lane-phase gold diff at 10 minutes, and consistency (variance).
8. **Upsets and storylines**: biggest upsets by rating, longest/shortest games, streaks, and "player of the week" auto-summaries per week.
9. **Data-quality page**: coverage per week (games ingested, games with bans, VODs, replays), so users know what the stats are based on.
10. **Lightweight and shareable**: static or SSR pages with fast first paint, OG images per match/series, permalinks with filter state, and a CSV/JSON export.

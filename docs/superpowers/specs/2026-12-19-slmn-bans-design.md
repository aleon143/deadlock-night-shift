# Hero bans and drafts from SLMN.GG — design

Status: approved by the owner 2026-12-19 ("Yes, build it"). Branch `bans-slmn`.

## Intent

Night Shift games are captain's-draft games: each team bans and picks heroes. The site
cannot show bans today because the game API does not record them for private lobbies
(`banned_hero_ids` is empty in all 548 archived Night Shift matches; only ranked games,
match_mode 4, have it). The league's tournament site, SLMN.GG (dlns.slmn.gg), records
the full draft for most games. Viewers want to see which heroes get banned, by whom, and
how each game's draft went.

## Owner decisions (2026-12-19)

| Question | Decision |
|---|---|
| Do bans as the next PR? | Yes |
| Coverage | Drafted games only: ban rate = bans ÷ games with a recorded draft, labelled with that count. Games without a draft show "No draft recorded". |
| Approach | Reviewed CSV: a tool fetches SLMN.GG once and writes `data/nightshift/drafts.csv`, checked against our match data, reviewed in the PR, read offline by `build`. |
| Design | As below. |

## Approaches considered

1. **Reviewed CSV (chosen).** A fetch tool writes a registry file; build stays offline and
   deterministic; changes are visible in PR diffs. Cost: a manual re-run per new week.
2. **Fetch during `ingest sync`, store raw SLMN JSON in the archive.** Automatic, but adds a
   second network source to the sync path and hides the data in the git-ignored archive.
3. **Fetch at build time.** Breaks the offline, deterministic build. Rejected.

## What the viewer sees

- **Heroes list:** a Ban rate column, responding to the event, region and patch filters like
  the other rates. A note under the table: "Ban rate: share of games with a recorded draft
  (N)", where N is the drafted-game count for the current scope. Subtitle no longer says
  "Ban rate is not available."
- **Hero page:** ban rate beside pick and win rate; a "Banned most by" list (teams that ban
  this hero most, with counts).
- **Match page:** a Draft strip under the score: both teams' bans and picks in draft order,
  with hero portraits, bans visibly distinct from picks (struck/dimmed + "Ban" label, not
  colour alone). "No draft recorded" when the game has none.
- **Team page:** a Bans section with two short lists: heroes this team bans most, heroes
  banned against it most (counts, out of the team's drafted games).
- **Glossary:** a "Ban rate" entry. **Credit:** SLMN.GG in the footer, the Data page and the
  README, next to the dlns-stats credit.

All UI uses only §13 tokens and gallery components; any new component goes in the gallery.

## Data source (verified 2026-12-19)

- `POST https://data.slmn.gg/things` with JSON `{"ids":"recA,recB,..."}` returns records.
  Public, no login. Python urllib's default User-Agent gets 403; send a plain client UA
  (generic, no personal data).
- Theme `recSFVu5OQeJ24lBL` → events `recOe05DyWZpgueqk` (Deadlock Night Shift, 328
  matches) and `recXEWwknBVd5JcJz` (Deadlock Draft Shift, 4 matches; include if its games
  are in our registry, otherwise they are simply unmatched).
- Event → `matches`; match → `maps` (game records), `pick_ban_order`, `teams`.
- Game (map) record: `replay_code` (= our `match_id`), `team_1_bans`, `team_2_bans`,
  `team_1_picks`, `team_2_picks`, `team_1_ordered_heroes`, `team_2_ordered_heroes` (picks in
  draft order, 278 games), `flip_pick_ban_order`.
- Hero record: `internal_game_id` (a **string**, e.g. "10" = Paradox) = our hero id.
- `pick_ban_order` strings seen: 16-step `ban1,ban2,pick1,pick2,pick2,pick1,pick1,pick2,
  ban2,ban1,pick2,pick1,pick1,pick2,pick2,pick1` (260 matches), 18-step with three bans each
  (56), none (12). `1`/`2` mean the first/second drafting team; `flip_pick_ban_order` swaps
  which SLMN team drafts first.
- Cross-check: 455 of our 548 matches have SLMN bans; SLMN picks equal our API heroes in 454;
  91716442 has 11 picks on SLMN (excluded); 35 SLMN replay codes are not in our archive; no
  banned hero was ever played.

## How it works

**Tool** `tools/fetch_drafts.py` (or `python -m dlns.drafts fetch`; builder's call, following
`tools/refresh_assets.py` conventions):
1. Walks theme → events → matches → games → heroes via `/things`, batched.
2. For each game whose `replay_code` is a `match_id` in `games.csv` with an archived payload:
   map each SLMN team to a side by requiring its picks (as hero ids) to equal exactly that
   side's six heroes in our match data. If neither assignment matches exactly, skip the game.
3. Writes `data/nightshift/drafts.csv`, sorted by `match_id, order`:
   `match_id,order,side,kind,hero_id` — `side` amber|sapphire, `kind` ban|pick, `order` 1..N
   global draft step. Order: expand `pick_ban_order` (swapped when `flip_pick_ban_order`),
   filling each team's bans from `team_X_bans` in list order and picks from
   `team_X_ordered_heroes`. When order is unknowable (no `pick_ban_order`, or no ordered
   heroes), still write the rows with an empty `order` so ban and pick counts work; the match
   page then shows bans and picks grouped per team without step numbers.
4. Prints a report: games written, games skipped with reason (no draft, not in registry,
   not archived, picks mismatch, ban/pick count shape), unknown hero ids.
- Unit tests use a fake client and recorded fixture JSON; one optional live test marked
  `-m network`.

**Build:** loads `drafts.csv` as a curated table `draft` (validated: hero ids exist, each
drafted match has 6 picks per side equal to its `match_side` heroes, no hero both banned and
picked, no duplicate order). A drafted game = a match with any `draft` row. Hero ban facts
are additive per match so every scope filter that already works for pick rate works for ban
rate: per (hero, match) a `banned` count, plus a per-scope `drafted_games` denominator.
Under a side filter, a ban counts for the side that made it.

**Exports — contract 1.4.0** (additive): hero rows gain `bans` and per-scope
`drafted_games` (ban rate computed in `metrics.ts`, unavailable — not zero — when
`drafted_games` is 0); hero page gains `banned_by` (team, count); match page gains `draft`
(null when none, else ordered entries side/kind/order/hero); team page gains `bans_made` and
`bans_against` (hero, count) plus `drafted_games`. Update `docs/schema.md` and regenerate
site types.

**Docs:** `docs/metrics.md` ban_rate (now available, definition and denominator);
`docs/implementation-plan.md` lines ~67, ~133, ~368; README and Data page credit;
review-log decision rows for the owner decisions above.

## Goals

- Ban rate, hero "Banned most by", match draft strip, team bans, from the 455-ish drafted
  games, correct under every existing scope filter.
- Re-runnable fetch for new weeks; changes reviewed as a CSV diff.

## Non-goals

- First-pick, pick-order or pick-phase statistics.
- Drafts for matches SLMN.GG doesn't have; hand-entering drafts.
- Fetching SLMN.GG during `sync` or `build`.
- SLMN player data (`team_X_players`): not used; never store personal data.

## Anti-goals

- A ban rate that silently counts undrafted games as zero bans.
- Guessed side assignments: a game whose picks don't match our data exactly is left out.
- Network calls in unit tests or in `build`.

## Calls settled after the builder check (Claude, 2026-12-19)

1. **Team attribution.** A ban's side comes from the hero-set match; its team comes from
   `games.csv` (`amber_team` / `sapphire_team`, already corrected by the roster rule).
   `banned_by`, `bans_made`, `bans_against` and team `drafted_games` count only `eligible`
   games (team and side known), like every other team number in `docs/metrics.md`. The hero
   ban rate uses all drafted games; under a side filter, `eligible_no_sides` games drop out of
   numerator and denominator, as pick rate does. The hero page and team page denominators
   may therefore differ, and each is labelled with its own count. No SLMN team-name check:
   our sides come from the API payload, and SLMN team ids are not mapped to ours.
2. **What counts as drafted.** A game is drafted when it has bans for both teams and six
   picks per side that match our data exactly. Checked in the 2026-12-19 data: no game has
   picks without bans, and no game has bans for only one team. Accepted ban counts are 1, 2
   or 3 per team, equal for both teams. Anything else is skipped and reported.
3. **Denominator export.** The drafted-game count comes from match-level data, not from
   hero rows: a per-match `drafted` flag in the match facts, and a separate per-ban fact
   (match, side, hero), because a banned hero has no hero-match row. Each scope's
   denominator is one number, the same for every hero row. The plan picks the exact files;
   any facts schema that changes is part of contract 1.4.0.
4. **Glossary and coverage.** Ban rate's glossary availability flips to available. This is
   a value change, not a schema change. The Data/Coverage page gains a drafted-games count
   ("Drafts: N of M games, from SLMN.GG").
5. **Re-runs and duplicates.** Each run regenerates `drafts.csv` whole and sorted, so a game
   that stops validating disappears in the reviewed diff and is listed in the report. A
   `replay_code` that appears twice on SLMN is skipped and reported; none appear today.

## Left to the builder

File layout of the tool and loader, the exact Draft strip layout within §13, and how the
note/denominator text is phrased beyond the wording above.

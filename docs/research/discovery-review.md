# Discovery review: first full run (2026-12-16)

What the first run of `python -m dlns.discover` put into `data/nightshift/`, what it
declined to apply, and the decisions that still need a person. Tournament metadata is from
dlns-stats (MIT licence, Copyright (c) 2025 DLNS Stats).

Inputs:

- Repository feed: `data/matches.json` and `data/brackets.json` of
  `Jonesyboy07/dlns-stats-site` at commit `bf667cf2e7cf6c75684f602ae98a99ccbb04b42d`.
- Week pages: `https://dlns-stats.co.uk/week/1` to `/week/66` and `/week`, fetched once on
  2026-12-16 around 05:30 UTC, about 1.3 s apart (`/week/67` answered 404).
  No `/db/` path was requested.
- Hand-written before the run: the `open-1` event row, the `cloud9` and `bird-with-clock`
  teams and their four dated alias rows (reasons below).

Legend: **[checked]** = verified against match rosters or start times in deadlock-api
(queried through its public SQL snapshot on 2026-12-16). **[source]** = stated by
dlns-stats. **[guess]** = my reading; needs a second look.

## What is in the registry now

| Event(s) | Source | Status | Games | Teams and sides |
|---|---|---|---|---|
| Weeks 1 to 59 | `dlns_repo` | `pending_api` | 408 | Both sides known |
| Weeks 1 to 59 | `dlns_repo` | `forfeit` | 2 | Week 40 NA finals, games 1 and 2 |
| Weeks 1 to 59 | `dlns_repo` | `unavailable` | 3 | Week 46 NA qualifier (2), week 57 NA finals game 2 |
| Weeks 60 to 66 | `dlns_week_pages` | `pending_api` | 62 | Teams on the series, sides blank |
| Weeks 60 to 66 | `dlns_week_pages` | `unavailable` | 2 | Week 61 game 4, week 66 game 3 (placeholders, no flag) |
| Open 1 | `dlns_repo` | `pending_api` | 15 | In 8 series; teams on the series, sides blank |
| Open 1 | `dlns_repo` | `pending_api` | 49 | Ungrouped (flat records), no teams |
| Shift #06 APAC | `manual` | `pending_api` | 2 | Unchanged seed rows |

Totals: 543 games (536 `pending_api`, 5 `unavailable`, 2 `forfeit`), 536 distinct match
ids, 285 series, 68 events (66 weeks, Open 1, Shift #06 APAC), 46 teams, 46 alias rows.
`validate_registry` reports no errors and two diagnostics: the gap in the Open 1 series
Lowkey W vs Floormen (only Game 3, match 85835174) and the week 40 forfeits without an
awarded winner.

The feed has 413 weekly entries: 408 match ids and 5 placeholders. Open 1 has 65 entries
and 64 distinct ids (85822371 is listed flat and nested; it is one row,
`open-1-m85822371`, attached to its series as game 2). The two ids known to be missing
from the API (51316473, 85629356) are registered as `pending_api` like the rest.

Series: every weekly series of weeks 1 to 59 has its region, stage and format from the
sources (116 challenger bo1, 118 finals bo3, 8 qualifier bo3; the best-of is the round's
`best_of` in `brackets.json`). Open 1 series and the 34 series of weeks 60 to 66 have
format `unknown`; the latter also have stage `other` and no region, because the week pages
state neither.

## Checks made on the sources

1. **Week page dates are UTC dates of the match start** [checked on 41787534, 59809828,
   77673941, 85256685]. Event start and end days are the first and last such date in the
   week. Placeholder rows carry the date they were typed in (for example 13 Dec 2026 on a
   week 61 row) and are ignored for dating.
2. **Open 1 ran from 2026-05-29 to 2026-05-31** [checked: first id 85617616 started
   2026-05-29T20:30Z, last id 86090653 started 2026-05-31T23:07Z]. The feed has no dates,
   so this event row was written by hand.
3. **The order "A vs B" on week pages is not a reliable side.** It matches the feed's
   `team_a_side` (amber first) in 399 of 407 games. In the week 59 EU qualifier (Abrahams
   vs Kastalia) the two rosters swap sides between games 1, 2 and 3 [checked], which fits
   the feed's sides (1, 0, 1) and not the page, which prints "Abrahams vs Kastalia" for all
   three and names Kastalia the winner of all three. The page's order and winner both
   follow a side field that is unset for those games. Hence: no sides and no winners are
   taken from week pages.
4. **The feed is not always right either**: see the week 14 conflict below.

## Conflicts reported and not applied

The registry holds the feed's version in each case. All five come from week pages that the
weekly run does not re-read, so they will only reappear on a full `--weeks 1-66` run.

| Game | Registry (feed) | Week page | Evidence and suggestion |
|---|---|---|---|
| `ns-week-40-na-finals-g1` | Forfeit, no match id | Match 85256685, Game 1, melee creeps vs floormen | [checked] 85256685 is a 12-player match played 2026-05-28T01:41Z; its amber roster is the sapphire roster of 85246298 (Melee Creeps in the NA challenger an hour earlier). It looks like a played game 1 of this final. Suggestion: set `match_id` 85256685, status `pending_api`, keep game 2 as forfeit; ask the organizers whether the series result was awarded |
| `ns-week-14-eu-finals-g1`, `-g2` | Abrahams vs Leviathan | Abrahams vs Fearless Furies | [checked, partly] The opponent roster in 47057479 and 47059353 is the roster that won the challenger match 47054324 the same evening, and the other challenger roster shares its lowest account id with Leviathan's week 59 roster. So the challenger was won by Fearless Furies and the final was Abrahams vs Fearless Furies: the page is probably right, the feed's `team_b` wrong. The same reading makes the feed's side for 47054324 wrong (registry: amber fearless-furies; rosters suggest amber leviathan). Suggestion: confirm on the VOD, then change the series' `team_b` and the three game rows by hand |
| `ns-week-05-na-challenger-g1` | Match 41787634 | Match 41787534 | [checked] 41787534 has two rosters that share no player with 41787634. One digit apart: a typo on the site that the feed has corrected. Keep the registry |
| `ns-week-35-na-finals-g1` | Match 77673841 | Match 77673941 | [checked] Same pattern, unrelated rosters. Keep the registry |

Not conflicts, but listed by the run:

- **Week 59**: the page has two placeholder rows "Abrahams vs Kastalia", games 1 and 2,
  dated 14 Oct 2026, next to the three real games of that series. They were ignored
  because the registry has matches for games 1 and 2. They may stand for a second,
  unrecorded series between the two teams [guess].
- **Week 26**: match 59809828 is listed as "Amber vs Sapphire" with no game number. It is
  one digit from 59809638 (registered) and its rosters are unrelated [checked]: another
  typo. It was skipped and should stay out.

## Teams and aliases that need a look

Team ids are slugs of the first spelling seen; spellings that differ only in case or
spacing are the same team. Case variants found: Abrahams (4 spellings), Bird with Clock
(4), Buff Enjoyers (3), FPS Lounge (4), Lowkey W (3), Melee Creeps (3), Floormen,
Kastalia, Leviathan, New Legacy, Oblivion, PKP, Poppers' Pupils, Pulsar Esports, Silence,
Slice N Dice, Sneaky Team, Vanguard, BOTs/Bots (2 each).

| Decision | Basis | Open point |
|---|---|---|
| Melee Creeps and Cloud9 are one team, `cloud9`. Alias "Melee Creeps" valid to 2026-11-10, "Cloud9" from 2026-11-11 | [source] `data/team_identities.json`: Melee Creeps to week 63, Cloud9 from week 64. Week 64's first game was on 2026-11-11 | The exact day of the rename is unknown; the bounds are the week boundary. The phase 1 fixture used 2026-11-12, which was a placeholder |
| Bunny with Clock and Bird with Clock are one team, `bird-with-clock`. "Bunny with Clock" valid to 2026-02-24, "Bird with Clock" from 2026-02-25 | [checked] The week 25 Bunny with Clock six (57633259) and the week 27 Bird with Clock six (62166219) are the same six accounts | The changeover day is a [guess]: neither name appears in week 26, so the bound is the first day of week 27. dlns-stats lists them as two teams |
| BOTs (week 6) and Bots (week 9) are one team, `bots` | [checked] Same six accounts | None |
| Sneaky Golem and Sneaky Team stay separate | [checked] No shared player between week 18 and week 44 | None |
| Sneaky Golem stays separate from Bird with Clock | Five of Sneaky Golem's week 18 players are in Bunny with Clock's week 25 roster [checked], but both teams played each other in week 14, so this is a roster move, not a rename | A person who knows the scene may want to record it differently |
| Display names: Kastalia, New Legacy, Oblivion, Pulsar Esports, Silence, Slice N Dice, Sneaky Team use the mixed-case spelling from the week pages instead of the feed's capitals | Edited by hand after the run | GET CANDY, WORK IN PROGRESS and POPPERS' PUPILS appear only in capitals and were left as written. Yfp and Ntmr are printed that way by the site; they may be acronyms (YFP, NTMR) [guess] |
| No other merges | Not examined | Renames that changed the whole name cannot be seen in the names. Once rosters are ingested, teams sharing most players across adjacent weeks should be listed and reviewed (for example Hydra Nation, weeks 1 to 8) |

## Things the registry does not say yet

- **Sides for weeks 60 to 66 and Open 1.** The sources do not give them reliably, so these
  games will end up `eligible_no_sides` unless enrichment can assign sides from rosters
  (each team's players are known from games that do have sides).
- **Stage, region and format for weeks 60 to 66.** `brackets.json` has rounds, regions and
  best-of for weeks 60 and 61 (25 games), but with one team of some series left blank; it
  is not used for games missing from `matches.json`. Advancing the pin after upstream adds
  these weeks to `matches.json` will fill region, format and sides automatically and offer
  the stage as a diff.
- **Awarded winners.** None are set. dlns-stats records the week 40 NA final as two
  forfeits won by Melee Creeps and a disqualification in the week 33 EU challenger
  (Abrahams, after game 1), but it is not the organizers' record.
- **Week 46 NA qualifier.** `matches.json` has two placeholders without a flag;
  `brackets.json` flags both `unavailable`, which is what the rows say.
- **51316473** (week 22 NA challenger) is flagged `unavailable` in `brackets.json` and is
  absent from the API; it is registered as `pending_api` with a note, and the fetch rules
  will move it to `unavailable` after four failed weeks.

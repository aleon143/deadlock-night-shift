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

## Roster review of sides and teams (2026-12-16, after the backfill)

With 534 matches archived, each game's two sixes can be compared with the players its teams
fielded in their earlier games. The rule, its thresholds and the reasons are in
[ingest.md](../ingest.md#side-rules); `dlns ingest reenrich` applies it. Votes are written
"for the registry's (or chosen) sides vs for the reverse", counting known players only.
Everything below was decided from archived payloads; the week 40 match was also read from
deadlock-api's public SQL snapshot. No VOD was watched: a VOD check can still overrule any
row, and a `note` containing `sides confirmed` keeps the robot from changing it back.

### Sides swapped by the rule (clear-cut: at least 6 vs at most 1)

| Game | Match | Feed said | Now | Votes for the swap | Effect |
|---|---:|---|---|---|---|
| `ns-week-03-na-challenger-g1` | 39943414 | amber lil-troops, sapphire pkp | amber pkp, sapphire lil-troops | 11 vs 0 | Lil Troops won it (was PKP), and it is Lil Troops' six who play the final that follows |
| `ns-week-04-eu-finals-g2` | 40948993 | amber abrahams, sapphire buff-enjoyers | amber buff-enjoyers, sapphire abrahams | 12 vs 0 | Series is Abrahams 2–1 (was Buff Enjoyers 2–1). Same six per team in all three games |
| `ns-week-08-na-finals-g1` | 43837373 | amber hydra-nation, sapphire the-baroness-hotel | amber the-baroness-hotel, sapphire hydra-nation | 11 vs 0 | Series is Hydra Nation 2–0 (was 1–1, unresolved) |
| `ns-week-18-na-challenger-g1` | 48759374 | amber bird-with-clock, sapphire sneaky-golem | amber sneaky-golem, sapphire bird-with-clock | 10 vs 0 | Bird with Clock won it (was Sneaky Golem), and their six play the final |
| `ns-week-25-eu-challenger-g1` | 57586402 | amber leviathan, sapphire lowkey-w | amber lowkey-w, sapphire leviathan | 12 vs 0 | Leviathan won it (was Lowkey W); see the week 25 final below |

Of the nine games the backfill's sync flagged, these five were wrong. Three flags were
echoes of a wrong game just before them and vanish once it is corrected: `43842378` (week 8
NA finals g2, after g1), `47916125` (week 16 EU challenger, after week 14) and `59792207`
(week 26 EU challenger, after week 25). The ninth, `47054324`, is next.

### Corrected by hand: the feed named the wrong team

The rule cannot see these, because the six in question belong to a team outside the game
(or the vote is below the swap threshold). Each was decided on the full roster picture,
including later games, and each row's `note` says so.

| Game(s) | Feed said | Now | Evidence |
|---|---|---|---|
| `ns-week-14-eu-challenger-g1` (47054324) | amber fearless-furies, sapphire leviathan | amber leviathan, sapphire fearless-furies | Rule: 4 vs 1 for the swap, a weak flag. Sapphire holds four of Fearless Furies' players of weeks 12 and 13; amber holds three of Gooballs' week 13 six and one Fearless Furies player, and five of the amber six play for Leviathan afterwards (four of them in weeks 16 and 17). Leviathan has no earlier game. Fearless Furies won |
| `ns-week-14-eu-finals-g1`, `-g2` (47057479, 47059353), series `team_b` | Abrahams vs leviathan | Abrahams vs fearless-furies | The opponents are exactly the six who won the challenger an hour earlier (above). The week page says Fearless Furies. Abrahams still win 2–0 |
| `ns-week-25-eu-finals-g1`, `-g2` (57604636, 57615842), series `team_b` | Abrahams vs lowkey-w | Abrahams vs leviathan | The opponents are exactly Leviathan's six of week 24 (and the winners of the week 25 challenger once its sides are swapped); Lowkey W's six of week 24 are the challenger's losers. The feed exchanged the two names for the whole evening. Abrahams still win 2–0 |
| `open-1-on-stream-lowkey-w-bird-with-clock-g1` (85800473), series `team_b` | Lowkey W vs bird-with-clock | Lowkey W vs leviathan; then inferred amber lowkey-w, sapphire leviathan, 12 vs 0 | The opponents are exactly Leviathan's six of weeks 39 to 41 and of its other Open 1 games; Bird with Clock plays three other Open 1 games that evening with a different six. The series id keeps the old name (ids never change) |
| `ns-week-40-na-finals-g1` | forfeit, no match | match 85256685, amber cloud9, sapphire floormen, `pending_api` | The week page lists 85256685. It is a 12-player Normal private lobby, started 2026-05-28T01:41:46Z, 1652 s, won by amber. Amber is exactly Cloud9's (then Melee Creeps') six of the challenger 85246298 an hour earlier; sapphire is exactly Floormen's six of Open 1 (85874532) and five of their week 39 six. The next sync fetches it |
| `ns-week-40-na-finals-g2` | forfeit | unchanged | None of the six Cloud9 players is in another private lobby that night: their next matches, from 02:45Z, are Unranked. Game 2 was not played; the series still has no `awarded_winner` |

### Sides inferred for games without them (at least 3 votes and twice the other count)

All 77 series games that had teams but no sides now have sides: 76 unanimous, 1 by majority,
0 undecided. 64 are 12 vs 0; the rest:

| Votes | Games |
|---|---|
| 11 vs 0 | `open-1-on-stream-cloud9-bird-with-clock-g1`, `ns-week-62-cloud9-yfp-g1`, `ns-week-63-buff-enjoyers-leviathan-g1`, `ns-week-63-yfp-pulsar-esports-g1`, `ns-week-64-buff-enjoyers-kastalia-g1`, `ns-week-65-aimerz-yfp-g1` |
| 10 vs 0 | `open-1-on-stream-lowkey-w-floormen-g3` |
| 9 vs 1 | `ns-week-60-abrahams-kastalia-g1` |
| 6 vs 0 (the other team has no earlier game) | `ns-week-61-vanguard-team-serious-g1`, `ns-week-66-kastalia-lost-whisper-g1`, `ns-week-66-aimerz-ntmr-g1` |
| 5 vs 0 (the other team has no earlier game) | `ns-week-62-requiem-yfp-g1`, `ns-week-64-aimerz-yfp-g1` |

Each row's `note` has its vote. The count is higher than a one-pass estimate (about 70, with
19 mixed) because games are read in start order and a game that has just received sides is
evidence for the next: game 1 of a new team's series is decided by the opponent's six, games
2 and 3 by both. Reading only the feed's sides, week 66 would be judged on week 59 rosters.
A lookback of 6 games, or of every earlier game, gives the same 77 sides. The 48 remaining
`eligible_no_sides` games are the ungrouped Open 1 qualifier records, which have no teams.

### How well the rule agrees with the feed

After these corrections, the rule read on each of the 409 games whose sides come from a
source: it supports the stated sides in 403, cannot decide 6 (five first games with no
history, one 5 vs 3) and contradicts none. Before them it contradicted six, the five swaps
and week 14.

### Left for a person

No side flag and no undecided game remain. Not sides, but seen on the way (teams whose six
mostly played under another name just before; none is changed):

| Game | Registry team | The six were last seen as | Reading |
|---|---|---|---|
| `ns-week-03-eu-finals-g1` (39923394) | buff-enjoyers | virtus-pro, 6 of 6 | Probably a rename (Virtus.pro in weeks 1 and 2) |
| `ns-week-07-na-challenger-g1` (43176704) | chain-gang | mahts-fan-club, 5 of 6 | Probably a rename |
| `ns-week-09-na-challenger-g1` (44464516) | cloud9 | the-baroness-hotel, 4 of 6 | Roster move or rename |
| `ns-week-20-na-challenger-g1` (50433990) | floormen | sneaky-golem, 5 of 6 | Probably a rename |
| `ns-week-43-eu-finals-g1` (89330464) | buff-enjoyers | lowkey-w, 5 of 6 | Lowkey W's week 42 six play as Buff Enjoyers in weeks 43 and 44 |
| `ns-week-47-na-finals-g1` (94031068) | poppers-pupils | fps-lounge, 5 of 6 | Probably a rename, lasting from week 47 |
| `ns-week-58-na-finals-g1` (109179641) | cloud9 | poppers-pupils, 4 of 6 | Four Poppers' Pupils players join Cloud9 |
| `ns-week-64-aimerz-yfp-g1` (135842221) | aimerz | pulsar-esports, 6 of 6 | Probably a rename |
| `ns-week-66-aimerz-ntmr-g1` (142742481) | ntmr | requiem, 5 of 6 | Probably a rename |

The independent sweep in `docs/research/cross-check.md` (±14 days, any team) lists more
third-team games (46601607, 47472140, 64221871, 90541069, 91699909): one-off challenger teams
made of players who otherwise appear for established teams. None contradicts the sides.

Two statements above are superseded: the Sneaky Golem and Bird with Clock overlap in "Teams
and aliases" was read from week 18 with its sides exchanged (the six called Sneaky Golem
there were Bird with Clock's own), so it is no evidence of a roster move; keeping the two
teams separate stands. And the week 40 and week 14 rows of "Conflicts reported and not
applied" are now applied as described here.

Discovery will list each swapped or corrected row as a conflict with the feed on later runs;
the registry is the reviewed record and stays.

# How the numbers are made

This page explains every statistic the site shows: what it counts, which games are in it, when it
counts as a "low sample" in the data exports, and how its interval, rating or percentile is worked out. It is written
for a judge or a caster checking a number, not for a developer. Each metric names its glossary id
(the site's [Glossary](https://aleon143.github.io/deadlock-night-shift/glossary/) page lists the
same ids); the code is in two files that must agree line for line:
[`site/src/lib/metrics.ts`](../site/src/lib/metrics.ts) (what the browser computes) and
[`src/dlns/export/metrics.py`](../src/dlns/export/metrics.py) (the same formulas, used for the
numbers already in the pages). The full specification is §11 of the
[implementation plan](implementation-plan.md).

## Where the data comes from

- **Which games are Night Shift games, and who played which side**, comes from the league
  registry (`data/nightshift/*.csv`), curated by hand and reviewed in pull requests. Much of it
  was seeded from [dlns-stats](https://dlns-stats.co.uk), whose data we credit wherever it is used.
- **What happened in each game** (heroes, kills, souls, damage, objectives, the soul snapshots
  every few minutes) comes from Valve's match metadata, fetched through
  [deadlock-api](https://deadlock-api.com) and kept in an archive, so numbers never change after
  the fact.
- **Checked against other sites.** Every player and match number in the 548 matches counted on
  2026-12-18 agrees with dlns-stats (later matches come from SLMN.GG and are not in that check), and ten matches were also checked value by value against deadlock-api's analytics
  (healing, last hits, denies, level and sides too). See
  [cross-check-full.md](research/cross-check-full.md) and [cross-check.md](research/cross-check.md).
  On 17 matches dlns-stats differs on the teams: on 14 it has the sides the other way round, on 3
  (57604636, 57615842, 85800473) it names a different team. There, the players' own rosters show
  our registry is right, and each of those match pages says so.

## Which games count (eligibility)

Every registered game has a status. Only two statuses reach any statistic:

| Status | Meaning | Counts toward |
|---|---|---|
| `eligible` | Played, downloaded, and we know which team was on which side | everything |
| `eligible_no_sides` | Played and downloaded, but the teams or sides are not known | player and hero numbers only |
| `forfeit` | Never played; the series was decided by forfeit | the series result only |
| `pending_api`, `unavailable` | Not (yet) downloadable | nothing; listed on the Coverage page |
| `rejected` | Not a tournament game (wrong mode, not 12 players, duplicate) | nothing |

So a **team** number (team win rate, standings, head-to-head, side win rates, Elo, objective
stats) uses `eligible` games only: a game without sides cannot be given to a team. A **player** or
**hero** number also uses `eligible_no_sides` games, because who played which hero, and who won,
is known even when the team names are not.

**Side filter.** When a view is filtered to amber or sapphire, `eligible_no_sides` games leave
both the numerator and the denominator: we cannot say which side they were played on.

**Missing values.** A value a game did not record (for example damage for one player) is
treated as unknown, not zero: that game leaves both the top and the bottom of the fraction, and
the sample size shown is the number of games that had it. A team total is unknown if any of its
six players' values is unknown. Players who abandon a match keep their result but leave the
per-minute rates for that match.

**Scope.** Views can be narrowed by event, region, stage, patch, side and "last N events"; the numbers are then
recomputed in the browser from the same per-match facts with the same formulas, so a filtered
number and the default one can never be computed differently.

## Sample size, intervals and "low sample"

- **Sums first, then divide.** Every rate is a ratio of sums over the games in scope (total kills
  over total deaths, total souls over total minutes), never an average of per-game ratios. A
  long game therefore weighs more than a short one in a per-minute rate, as it should.
- **The sample is shown once.** A table has a games column and a section states its games; a
  number says "from N" only when it uses a different count (owner decision 2026-12-21). The
  exports carry the numerator and denominator of every rate.
- **Wilson 95% interval.** Win rates, hero win rates, hero pick rates, side win rates, first
  guardian rate and comeback rate have a Wilson score interval, shown on Compare, on head-to-head
  pages and in the trend charts: the range the true rate plausibly lies in, given
  how few games there are. We use Wilson rather than the textbook ±1.96 standard errors because
  samples here are small and many rates are 0% or 100%, where the textbook interval shrinks to
  nothing. At 0 of n the interval starts at exactly 0; at n of n it ends at exactly 1.
  Mid boss control has no interval (the claims counted are not independent trials).
- **Low sample.** The JSON exports set `low_sample` on a rate whose denominator is under **10**
  (hero win rate: under 10 picks). The site shows no marker for it, only the sample itself
  (owner decision 2026-12-21).
  Pick rate has no low-sample flag: every game in scope is in its denominator.
- **Unavailable is not zero.** A rate with nothing to divide by is shown as unavailable with the
  reason (no games, nothing recorded, no snapshot), never as 0%.

## The metrics

### Games — `games`

Played games in scope. Players and heroes: `eligible` and `eligible_no_sides`; teams:
`eligible` only.

### Win rate — `win_rate`

Wins ÷ games, with a Wilson 95% interval; low sample under 10 games.

### Series result — `series_result`

A series has a winner only when we can be sure of it:

1. If the league awarded it (for example a forfeit), that winner stands.
2. Otherwise the series must be marked `completed`, with no gap in the game numbers, and exactly
   one team must have reached the format's win condition (1 win in a best of 1, 2 in a best of 3,
   3 in a best of 5) from `eligible` games. Games won by a team outside the series make it
   unresolved.
   If the format is `unknown`, it is inferred from the eligible games: a team with 2 wins in at
   most 3 eligible games means best of 3; otherwise exactly one eligible game means best of 1;
   anything else has no result.
3. Anything else is **unresolved**: it is left out of series records, standings and
   head-to-head records, though its individual games still count as game wins and losses.

### MVP — `mvps`

The best player of a match, always one per counted match.

- **The game's pick.** Since January 2026 the match data names the game's own top three
  (`mvp_rank` 1 to 3). We show rank 1 as it is; it has always been on the winning team.
- **Our estimate, marked "est."** The data of the 129 matches played in 2025 has no pick. For
  those the MVP is the winning team's player with the most **MVP points**:
  kills + assists ÷ 2 − 0.75 × deaths + souls ÷ 4,000 (level: more kills, then more souls, then
  the lower player slot).

The weights were fitted to the 453 matches where the game did pick, and are deliberately round.
On those the estimate names the same player in 319 (70.4%), and one of the game's top three in
89%. With whole series held out of the fit the agreement is 69.5%, so it is not a product of
fitting. Choosing among six winners at random would agree 17% of the time, and the best KDA 45%.
It agrees far more often when one player stands out: 90% in the quarter of matches with the widest
gap in MVP points between the winners' best two, 54% in the closest quarter. So read an estimate as
a good guess, not as what the game would have said. Players' damage and healing were tried and added almost nothing.
The 2025 matches themselves cannot be checked: nobody recorded an answer.

`uv run python tools/mvp_agreement.py data/dlns.duckdb` prints the agreement for a built database.

MVPs count `eligible` and `eligible_no_sides` games. The Records board lists players with at least
one, and says how many of each player's are estimates.

### Series MVP — `series_mvp`

One player of the team that won the series, chosen among that team's match MVPs: the most match
MVPs; if level, the most second places, then third places, in the game's own ranking; then the
most takedowns (kills + assists) over the series; then the most souls; then the lower account id.

There is none when the series has no result, when one of its played games is not `eligible` (its
players or teams are unknown, so the answer could change), or when no match MVP was on the winning
team. It is marked "est." as soon as one game's MVP is an estimate. The rule is ours: the game
ranks matches, not series.

### Event MVP — `event_mvp`

One player per region of an event: EU and NA play separate brackets on the same night and never
meet, so each has its own winner and MVP. Night Shift Open 1 had no regions and has one.

- **Who won the region.** The winner of its last series of stage `finals`. Weeks 61 to 68 were
  partly recorded without stages; there it is the last series, if it was not the only one and took
  two wins (the series before it is a best of one). No counted result, no winner.
- **MVP.** The series MVP rule over every series game that team played in the event, qualifiers
  included: most match MVPs, then the same tie-breaks. None when one of those games' players or
  teams are unknown; "est." as soon as one game's MVP is an estimate.

The recap beside it shows the biggest comeback (the win from the lowest win chance, if that was
25 % or lower, as on team pages) and the most kills, hero damage and healing by one player in one
game, over every counted game of the event.

### KDA — `kda`

(Σ kills + Σ assists) ÷ max(1, Σ deaths) over the games in scope. A deathless record divides by 1.

### Souls per minute — `souls_per_min`

Σ net worth ÷ Σ minutes played. Net worth is the end-of-match total from the match data.
Abandoned games leave both terms.

### Damage per minute — `damage_per_min`

Σ hero damage ÷ Σ minutes, over games that recorded damage. Damage is the value of the last
stats snapshot of the match, which matches dlns-stats' "Damage" column and deadlock-api's
analytics in every match compared.

### Healing per minute — `healing_per_min`

Σ healing ÷ Σ minutes, over games that recorded healing (last stats snapshot). dlns-stats does
not show healing on its match pages, so healing is checked against deadlock-api only.

The same rule gives **last hits per minute** and **denies per minute** on player pages, and
kills, deaths and assists **per game** are plain averages over the games played.

### Objective damage — `objective_damage`

Team level only: the damage the team's players did to the enemy objectives they attacked
(guardians, walkers, shrines, the patron), averaged per game. It is never split between players:
the per-player field in the match data has not been validated, so we do not use it.

### Soul lead at 12:00 — `soul_lead_720`

The team's total souls minus the opponent's at the 720-second snapshot, averaged over games
where that snapshot is complete for all 12 players. The match data has no 10-minute snapshot.

### First guardian rate — `first_guardian_rate`

Share of games where the team destroyed the first guardian. Denominator: games where a guardian
fell and exactly one side took the first one; if both sides took one in the same second, the
game is undecided and left out.

### Mid boss control — `mid_boss_control`

The team's mid boss claims ÷ all mid boss claims in its games. Games with no claim add nothing.
No interval.

### Comeback rate — `comeback_rate`

Share of the team's wins that were comebacks: at some snapshot the team trailed by at least 10%
of both teams' combined souls, and still won. Denominator: **wins where the snapshots can tell**,
that is, either a comeback was seen, or every expected snapshot (3, 6, 9, 12 and 15 minutes, then
every 5 minutes and the end) is there for all 12 players. A win with a missing snapshot could
hide a deficit, so it is left out rather than counted as "not a comeback". The 10% threshold is
a judgement call.

### Side win rate — `side_win_rate`

Win rate on amber and on sapphire separately (`eligible` games only), each with its own Wilson
interval and sample.

### Pick rate — `pick_rate`

Games with the hero ÷ games in scope. With a side filter, only picks on that side count, and
`eligible_no_sides` games leave both terms. No low-sample flag (every game in scope is in the
denominator).

### Hero win rate — `hero_win_rate`

Wins ÷ picks, with a Wilson interval; low sample under 10 picks. Hero pages list a hero's top
players from 3 games on the hero (a lower bar than the season-wide 10, because few players play
one hero that often).

### Ban rate — `ban_rate`

Bans ÷ drafted matches in scope, with a Wilson interval and no low-sample flag. Bans come from
SLMN.GG drafts (`data/nightshift/drafts.csv`); a match is drafted when both teams have 1-3 bans
and each side's six picks equal the heroes in our match data. The denominator is the drafted
matches in scope, one number for the whole table, so the column reads "share of games with a
recorded draft (N)". With no drafted match in scope the rate is unavailable (`no_draft`), never
0. A ban counts for the side that made it: under a side filter, `eligible_no_sides` games leave
both numerator and denominator. A hero banned in scope but never picked still has a row (picks
0, win rate unavailable). Team ban lists and "banned by" count `eligible` games only, since they
need the banning side's team, so a hero page's count and a team page's count can differ.

### Percentile — `percentile`

Used on the Compare page. Among the players in scope with at least **10** games
(the "pool"; adjustable on the page) and a value for the metric, a player's percentile is
100 × (1 + players strictly below) ÷ pool size. Tied players share the lower rank, so only an
untied best value is guaranteed 100. For deaths per game, fewer is better, so the order is
reversed. A player below the threshold has no percentile, rather than a misleading one. The
Python and TypeScript versions are checked against the same table of cases.

Leaderboards are not percentiles: average boards rank players with at least 10 games (also
adjustable) and total boards rank every player. Equal values share a rank; a player whose value is unavailable is not ranked.

### Elo rating — `elo`

*Dormant: the rating is still computed and exported, but the site does not show it (owner decision 2026-12-19, pending a better rating system).*

**Illustrative, not predictive.** Every team starts at 1500. Each `eligible` game, replayed in
start-time order (ties by match id), moves the winner up and the loser down by the same amount:

R′ = R + 32 × (S − E), where S = 1 for a win, 0 for a loss, and
E = 1 ÷ (1 + 10^((R_opponent − R) ÷ 400)).

Beating a stronger team moves the rating more. There is no margin of victory, no decay and no
reset between events. Regions rarely play each other, so ratings compare best within a region.

Because every game moves the rating, recent results against strong teams weigh more than a
career win–loss record. Example from the December 2026 data: Leviathan rates first (1,716)
with a 65–68 career record, because they went 19–11 in their last 30 games, mostly against
Buff Enjoyers (rated 5th). Teams that stopped playing keep their last rating.

### Patch — `patch`

A match belongs to the latest gameplay patch that went live at or before its start time
(compared to the second, in UTC). Patch times come from Steam's build history, not from the date
of the patch notes, which can lag by weeks. Matches before the first patch we cover show
"patch unknown" and leave patch-filtered views.

## How the numbers are tested

Every metric above has at least one unit test with a hand-computed answer, and
`tests/export/test_glossary_coverage.py` fails if a glossary metric loses its test. The browser
and Python formulas are compared on the same inputs (`site/tests/payload-parity.test.ts`), and the
statistics were cross-checked against dlns-stats and deadlock-api as described above.

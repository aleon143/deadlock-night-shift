# What the Night Shift broadcast shows

Inspected: Night Shift #59 NA finals (YouTube `kSoLtekXbKk`, 1080p60, uploaded 2026-10-08,
three games) frame by frame, and the API payloads of its games. A second broadcast
(`qp0mpcj7qYs`, Night Shift #58 EU finals) is the held-out check; see
[reports/cv-eval.md](../reports/cv-eval.md) for what was measured on each.

The layout below is the one in use after the 2026-09-29 game update, which changed the
spectator HUD. Older VODs need their own layout profile (`vision/layout.py`).

## Screen types seen in one VOD

| Screen | How it is recognised | What the system does |
|---|---|---|
| Live game | Gold soul bar left of the clock and blue bar right of it | Reads everything below |
| Instant replay during a game | Same HUD, clock jumps back and runs on its own | Marks `replay`, changes no state (seen twice in game 2: 16 s and 23 s) |
| Highlights after a game | Same HUD under a "HIGHLIGHTS" banner, clock from the past | Same as a replay |
| Pause | Clock stands still while video runs | Marks `paused`, keeps state (130 s pause in game 1) |
| Caster desk, draft, end slate | No soul bars | `idle`, no probability shown |
| Post-game scoreboard | No soul bars; shows VICTORY / DEFEAT, kills, net worth, match ID | Reads winner, length and match ID |

## Observable, inferable, unavailable

**Observable** means read directly from pixels. **Inferable** means derived from observables
with a stated rule. Status says what this project does today.

| Item | Class | Where | Status |
|---|---|---|---|
| Game clock | Observable | Centre of the top bar | Read every frame; tracked for pauses and replays |
| Match ID | Observable | Bottom-right, `MATCH: 112691800` | Read; 3 agreeing reads if the registry knows it, else 5 reads that mostly agree (a new game) |
| Team names | Observable | Top bar, next to each bar | Read; matched to registry aliases |
| Team logos | Observable | Top bar corners | Not used (names suffice) |
| Faction of each screen side | Observable | Colour of the soul bars | Read every frame; never assumed from position |
| Team soul totals | Observable | On the bars, floored to thousands (`38k`) | Read; matches the API exactly at 25 of 28 snapshot checks, within 1k otherwise |
| Player souls | Observable | Box under each portrait (`8.1k`, `14k`, `600`) | Read; used to cross-check totals and to map HUD slots to API players |
| Soul difference | Inferable | Difference of the totals | Model feature |
| Player handles | Observable | Under the team names | Not stored yet |
| Hero portraits | Observable | Top bar | Read; see [portraits.md](../readers/portraits.md) |
| Death and respawn timer | Observable | Portrait turns grey with a red countdown | Both read |
| Players alive | Inferable | 6 minus dead portraits | Model feature |
| Team kills | Inferable | Deaths of the other side | Counted; complete only if the game was watched without a gap |
| Kill feed (killer, victim) | Observable | Top left, short-lived rows | Read; see [killfeed.md](../readers/killfeed.md) |
| Guardians, Walkers, base structures, Patron | Observable | Minimap icons | See [minimap.md](../readers/minimap.md) |
| Mid Boss kill, Rejuvenator | Observable (partly) | Icons under the soul bars, kill feed | Read; a revive is told apart from a death |
| Soul Urn, Unstable Rift | Observable | Minimap / announcements | Not read |
| Series score | Observable | Diamonds beside the bans, draft screen | Not read; the registry gives game number |
| Bans | Observable | Icons beside the team name; draft screen | Read from the draft screen ([draft.md](../readers/draft.md)); not on the broadcast PC, whose package has no hero cards. Shown nowhere and used by no model |
| Match start | Inferable | New match ID, or clock restarting near 0:00 | Emitted as `match_start` |
| Match end and winner | Observable | Post-game scoreboard | Read |
| Patron health, item builds, ability levels | Unavailable | Only on the observed player's own HUD, if at all | Not used |
| Exact souls between thousands | Unavailable | Totals are floored | Player boxes give 0.1k steps below 10k |

## Facts checked against the API

- Left bar (gold) is API team 0, The Hidden King, called `amber` here; right bar (blue) is team
  1, The Archmother, `sapphire`. In games 1 to 3 of this series the gold side was always on the
  left; the teams swapped sides between games.
- HUD team totals equal the API's summed `net_worth` floored to thousands.
- HUD player order is not API `player_slot` order. It is found per game by matching player
  souls at API snapshot times (`tools/labels.py`).
- A death appears on the HUD within about a second of the API's `death_details.game_time_s`.
- Deaths undone by a Rejuvenator (3 s respawn) and deaths in the last seconds of a game are on
  the HUD but missing from `death_details`; the per-player `stats[].deaths` counter includes the
  former. Checked by eye on 5 such detections.
- The clock keeps no offset to API game time except through pauses: after the 130 s pause in
  game 1, HUD clock and API times still agree.

## Naming

Valve renamed the factions on 2026-01-22 (Amber Hand to The Hidden King, Sapphire Flame to The
Archmother). This project keeps `amber` and `sapphire` as stable identifiers, as the
dashboard does.

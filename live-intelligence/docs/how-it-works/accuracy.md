# How accurate it is

## The win probability

On 102 Night Shift games that were not used to build the model, with exact match data
([full report](../reports/model-eval.md)):

- Over all moments of a game, the team it favoured won **76 %** of the time (likely range 71 to 80 %).
- It gets better as the game goes on. "Separation" is how often it rates a winning position above a losing one at the
  same minute; 50 % is a coin flip:

| Game minute | Separation |
|---|---|
| 3 | 62 % |
| 6 | 71 % |
| 9 | 76 % |
| 12 | 82 % |
| 20 | 91 % |

So treat the first ten minutes as a rough guess, and expect the favourite to lose sometimes: a team at 80 % should lose one
game in five. These results were seen while the model was being designed, so they may be slightly flattering.

## Reading the screen

Compared with the official match data, at 1080p:

| | Ten games, partly used to tune the readers | Unseen game, week 55 | Unseen game, week 57 |
|---|---|---|---|
| Kills found | 562 of 569 | 47 of 51 | 54 of 54 |
| Kills invented | 1 | 1 | 0 |
| Difference this makes to the win probability, typical | 1.1 points | 0.6 points | 1.4 points |
| The same, largest | 21.6 points | 2.2 points | 4.1 points |

With week 57 played through OBS on a Mac, live and with the program killed once on purpose, it found 52 of 54 kills
and stayed within 4.0 points ([report](../reports/live-trial-obs.md)).

## Limits

- **1080p only.** A 720p picture is not supported ([measured](../reports/res720.md)).
- **The current Night Shift broadcast layout.** If the league's graphics or the game's HUD move, the readers must be adjusted.
- **Start it before the draft.** Started after 0:30 of game time, it goes on without the number of kills.
- **It does not know the teams.** Team strength is being tested in the background, unseen on the overlay
  ([why](../reports/team-strength.md)).
- **Two unseen games are a small sample**, and it has not yet run on a real Windows PC or at a live show.

Match data: the dlns-stats community project and the Deadlock API.

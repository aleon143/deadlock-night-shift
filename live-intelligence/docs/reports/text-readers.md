# A portable text reader against Apple's (2026-12-22)

**Question:** the match ID, team names and post-game scoreboard are read with Apple Vision, which
only runs on macOS. Can a reader that also runs on Windows replace it without losing accuracy?

**Answer:** yes, on these recordings. Six games in three broadcasts give the same result with
either reader. These measurements ran on a Mac. The reader is now built in as `portable` (D55) and its
tests, on six crops from these broadcasts, pass on Windows.

Candidate: RapidOCR 3.10.1 (PP-OCRv6 small models) on onnxruntime 1.32.0, in a separate
environment for these runs.

## Single readings

1,800 frames with a known match ID (12 games, 150 each). Settings were chosen on `kSoLtekXbKk`,
`qp0mpcj7qYs` and `N1SiFHm7XiA` (dev) and checked on `mALd-gdHnHQ`, `XvxxODx2enQ` and
`dzTBAt8Ec7c` (held out). Readings below the reader's confidence limit count as no reading.

| Match ID | Dev right | Dev wrong | Held-out right | Held-out wrong |
|---|---|---|---|---|
| Apple Vision | 0.795 | 0.097 | 0.956 | 0.023 |
| RapidOCR, stretched, limit 0.90 | 0.847 | 0.021 | 0.935 | 0.004 |

- Without the stretch RapidOCR drops one of two equal digits (109111762 read as 10911762), on
  most frames of one dev game. The crop loses its left 60 px and is scaled 6x across and 3x down.
- Team names: Apple 1.000 on both; RapidOCR 0.998 dev, 0.999 held out, never another team.
- Naming a match, simulated from 1,320 starting points with the engine's vote rules (samples
  spread over each game, not consecutive frames): neither reader named a wrong match.
- The PP-OCRv5 English model was worse on IDs and names.

## Scoreboard

461 post-game frames. Both readers found the header in the same 346 and none in the other 115.
Winner side, match ID, game time and kills agree on all 346, after the fix below. Net worth:
RapidOCR fills values Apple misses, and in 100521177 reads 236.0K, which is what the frame shows,
where Apple reads 230.0K.

**Fixed in the parser, for both readers:** the team logo could replace the team name ("KV" for
Lowkey W), which would mark that team's win uncertain; and a hero portrait under the header, read
as a digit by RapidOCR, replaced the kills and the faction colour, which can name the wrong winner.

## Whole broadcasts

Three broadcasts (23,807 frames at 1 fps) through the full analyzer, once per reader, with these
games removed from the registry so that each match ID was new.

| Broadcast | Games | Events, Apple / RapidOCR | Differences |
|---|---|---|---|
| `dzTBAt8Ec7c` (held out) | 3 | 245 / 245 | One match start 2 s later with RapidOCR |
| `qp0mpcj7qYs` (dev) | 2 | 164 / 164 | None |
| `XvxxODx2enQ` (held out) | 1 | 76 / 76 | Two objectives dated 1-2 s apart |

- All six match IDs, teams and winners are right with both readers, and every kill count read from
  the scoreboard matches the API. Apple's reading missed one side's kills in 109130915.
- In `XvxxODx2enQ` the runs differ on one frame, where Apple misread the match ID and the frame
  was held back.
- 85225088 ends "uncertain" with both readers, correctly: the broadcast's scoreboard shows the two
  team names swapped. The API's players confirm the sides in the registry, and the winner is right.

## Speed (this Mac, median)

| | Apple | RapidOCR |
|---|---|---|
| Match ID and two names | 93 ms | 50 ms |
| Scoreboard | 102 ms | 490 ms |

The scoreboard is read about every two seconds and only when no game is on screen.

## Limits

- Six games end to end, all recordings at 1080p in the league's current layout.
- `XvxxODx2enQ` and `dzTBAt8Ec7c` are held out for this reader only; other parts of the system
  have used them before.
- Speed and behaviour on a Windows PC are unknown.

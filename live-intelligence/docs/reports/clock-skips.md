# Clock jumps and misreads in the live path (2026-12-22)

A forward jump of the game clock, however small, marked the kill count incomplete for the rest of
the game. Two were on record; both looked like misreads. Only one is.

## What they are

- **Week 55, `XvxxODx2enQ`, 37:16.** The broadcast leaves out about 3 s: read six times a second
  with the live digit reader, the clock goes 37:16, 37:19, 37:20 within 0.4 s, and every sampling
  phase sees the jump. Not a misread, as earlier reports assumed. It can happen live.
- **Week 57, 16:18 (OBS-like stream test, run 1).** A misread. 16:18 was read as 16:16; the clock
  tracker accepts a reading up to 1.6 s back, so the next right reading looked like a jump.

## How often the live reader misreads

Digit reader only, 6 frames a second, four broadcasts (60,456 usable readings; truth is the steady
clock around each reading, `label_source = weak`). At the reader's limit of 0.9, 31 readings are
off by more than 1.3 s, about 1 in 1,800, some of them rounding at 1.5 s. Nearly all are the
one frame on which the clock changes, where two digits blend (4 and 5 look like an 8).

Run through the real clock tracker at 1 fps, all six phases of the four recordings (24 runs):
7 forward jumps, 6 of them the real skip above and 1 a misread. The scans used for evaluation read
the clock with Apple Vision, which is wrong about 1 % of the time; the live path is far better.

A stricter limit for the clock was measured and not adopted: 0.97 removes that one jump and leaves
0.8 points more frames without a clock (12.6 % to 13.5 %).

## Change (D54)

A jump counts as unseen game time under the engine's existing 12 s rule: from the last accepted
clock to the new one for the feed, plus what each portrait had been unread before. Below 12 s the
kill count stays complete, as after a feed that stops for as long, with two exceptions (Claude r4
#1): a death within 5 s of the skip that shows no kill line may have lost it to the skipped seconds,
and a second skip within 12 s; both mark the count incomplete. The jump is still recorded as a
`clock_discontinuity` event. No reading is second-guessed, so this is not a guard of the kind
removed in D48b; `tests/test_misread_guard_traps.py` passes.

| Replay | Before | After |
|---|---|---|
| Week 55, seconds with a complete count | 2,177 of 2,201 | 2,192 of 2,201 (a death beside the skip has no kill line) |
| Week 57 stream test, run 1 | 959 of 1,726 | 1,726 of 1,726 |
| Confirmed deaths, 12 scanned games and 7 live sessions | | none gained or lost |
| Five scans and six live sessions without such a jump | | no change |
| `dzTBAt8Ec7c`: two jumps in games joined late | incomplete from the start | same |

Tests: `tests/test_clock_skip.py`. No recording has a death inside a skip with the feed trusted, so
that case rests on synthetic frames.

## Limits

- "Complete" means no unseen stretch of 12 s, not that every kill was found: run 1 has 26-25
  where another reading of the same game has 27-25.
- A jump is believed after five readings, so a skip of about 8 s or more still breaks the count.
- The first 5 s after a jump have no live clock, as before.

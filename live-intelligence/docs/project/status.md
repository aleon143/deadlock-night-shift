# Status (2026-12-22)

**Ready for its test on the broadcast PC.** Not yet used at a live show.

| Part | State |
|---|---|
| Reading a 1080p Night Shift broadcast | Works; [measured](../how-it-works/accuracy.md) on recordings |
| Win probability model (v6) | Final for now. More Night Shift games are the way to a better one |
| Overlay, automatic restart | Work in OBS on a Mac ([report](../reports/live-trial-obs.md)) |
| Windows | Setup and code pass on GitHub's Windows machine; **never run on a real PC with OBS** |
| Public download | None yet: waits for the PC test (owner, 2026-12-22) |

## Next, in this order

1. Set up the broadcast PC and test with a recording: [show-day.md](../use/show-day.md).
2. First show, with the overlay hidden during the first game.
3. Publish the ZIP.
4. Team strength: first look at the background test after 70 new rated games, around the end of February 2027
   ([plan](../reports/team-strength.md)). Do not change it or look before then.

## Known gaps

- 720p is not supported.
- The fixes made after the last review round (round 8, three small ones) have tests but were not reviewed again.
- Smaller open items: [old backlog](../history/backlog.md).

## For the owner to confirm

- That capturing the league's live stream is allowed, if a stream is ever used in place of the OBS camera. The terms of
  Twitch and YouTube were not checked.
- That small crops of broadcast pictures may stay in the repository as test files.

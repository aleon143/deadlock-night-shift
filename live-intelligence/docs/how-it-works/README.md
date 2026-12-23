# How it works

```mermaid
flowchart LR
  OBS[OBS<br/>virtual camera] -->|one picture a second| READ[Read the screen]
  READ --> STATE[Check and keep<br/>the match state]
  STATE --> MODEL[Win probability<br/>model]
  MODEL --> CARD[Overlay<br/>in OBS]
```

1. **Read the screen.** Small readers look at fixed places in the picture: clock, souls, player portraits, kill feed,
   minimap, team names and match ID.
2. **Keep the match state.** One picture can be misread, so a value counts only when it is confirmed and plausible. This
   step also notices replays, pauses, drafts and teams changing sides.
3. **Estimate.** The model looks at the clock, souls, kills, living players,
   standing structures and the Mid Boss. It learned from
   high-ranked games and was then adjusted to Night Shift games. It does not know which teams are playing.
4. **Show.** The overlay shows the number, or says why there is none. An old number
   stays for 2 seconds at most.

Everything runs on the broadcast PC. If the analyzer stops, it is started again and goes on with the same game.

## Next

| Question | Page |
|---|---|
| How good is it? | [accuracy.md](accuracy.md) |
| How is the code divided, and what happens when something fails? | [architecture.md](architecture.md) |
| What exactly goes in and out of each part? | [contracts.md](contracts.md) |
| How was the model built? | [model.md](model.md), [data.md](data.md) |
| How is each part of the screen read? | [../readers/](../readers/README.md) |
| What does the broadcast show, and where? | [broadcast.md](broadcast.md) |

# Moonlit: the site's own identity — design

Date: 2026-12-19. Owner approved direction D ("Moonlit") over Deco Ledger, Time Clock and
Case Files, from mockups (`identity/*.png`), and approved all five elements below.

## Intent

Night Shift Stats should look like itself, not like a generic stats dashboard. The league is
named for the night, so the identity is the night sky: it evolves today's dark, teal, Cinzel look
(owner decisions of 2026-12-16 and later stay) instead of replacing it.

## Goals

1. **Real moon phases.** Each Night Shift week (event) shows the actual phase of the moon on its
   date, as a small icon:
   - on the events list, the event page header and the result-card meta line;
   - computed at build time from the event date, with a fixed synodic-month formula;
   - a decorative icon (`aria-hidden`), with the phase name in a tooltip/visually hidden text
     ("Waxing gibbous").
2. **Home week strip.** The last 8 weeks as moons linking to each event, the latest lit (accent).
3. **Starfield.** A static, CSS-only star layer behind page titles (PageHeader). No animation.
4. **Lamp glow on winners.** Winning result cards get a soft teal (`--glow`) outer glow beside
   the existing inset winner edge.
5. **Crescent logo mark.** A crescent replaces the diamond in the header brand mark.

## Non-goals and anti-goals

- No new palette or fonts.
- No amber or sapphire for anything except the two in-game sides (§13).
- No motion: no twinkle, no parallax.
- Nothing that lowers contrast below 4.5:1 or hides data behind decoration.
- No external images: the moon and stars are SVG/CSS made in the repo.

## Approaches

- **Chosen: an ornament layer on the existing system.** Add a `MoonPhase` component, a pure
  `moonPhase(date)` helper, a `WeekStrip`, a starfield utility class and a glow token use. Small,
  testable, keeps every approved decision.
- Rejected: a full re-theme (A, B or C). Too much change before the 2026-12-30 submission, and B
  and C hurt the readability of dense tables.

## Constraints

- §13 tokens only.
- Every new pattern goes in the gallery.
- Reduced motion is respected (nothing moves anyway).
- Phase maths has unit tests against a few new and full moon dates taken from a published table
  (look them up; don't trust memory), within ±1 day.

## Left to the builder

- Icon size (16–20 px).
- Exact star density.
- Where the week strip sits on the home page (under the title is the mock's choice).

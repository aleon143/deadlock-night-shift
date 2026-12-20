# Less clutter (design)

Status: approved by the owner 2026-12-19 ("Yes, all of it").

## Intent

The site shows everything at once and repeats itself (the Cloud9 team page is about 11,000 px tall;
hero pages show each trend twice; the home page repeats one low-sample badge 12 times). Make it
calmer and quicker to scan before submission **without removing any data**: show less up front,
keep the rest one click away.

## Goals

1. **Team page:**
   - **Series:** the 6 latest series (already newest first), then "Show all N series".
   - **By patch:** the 5 latest patches, then "Show all N patches" with the full table.
   - **Roster history:** collapsed ("Show roster history").
2. **Hero page:** each trend section leads with its chart; the full trend table (picks, matches,
   pick rate, win rate) sits in a collapsed "Show the table" below it.
3. **Home:**
   - **Top performers:** one tile per stat (4) listing the top 3 players, the leader large.
   - **Low sample:** one note in the section when every listed player is under the threshold,
     instead of a badge per tile; mixed samples keep a small per-row flag.
   - **Result cards:** on home and series cards, the "X won" line is visually hidden when there is a
     counted winner (the WIN tag shows it, and screen readers still read "X won"). Lines for no
     counted result ("In progress", "Completed, no counted result") stay visible.
4. **Match page:** the objectives table is collapsed ("Show all N objectives").

## Non-goals and anti-goals

- No data, column, page or metric removed; no contract or pipeline change (site only).
- No new visual language: existing tokens; the one new component, a disclosure, goes in the gallery.
- Collapsed content must stay keyboard- and screen-reader-usable. Native `<details>`/`<summary>`
  is used, so it works without JS and find-in-page reaches it.
- Short lists (at or under the visible count) show no "Show all" control.

## Approaches

1. **Disclosure component plus slicing in the pages (chosen):** a small `Disclosure.astro`
   (native details/summary, gallery entry). Pages render the first N items and put the rest, or the
   full table, inside it. Simple, no JS, accessible.
2. *Pagination in DataTable:* tables already page, but pages hide context and don't fit series
   cards or the roster timeline.
3. *Tabs per page:* a larger restructure that hides whole sections; more clutter in the header.

## Left to the builder

- Summary copy beyond the "Show all N …" pattern.
- Whether "By patch" duplicates the 5 latest rows in the full table (acceptable) or shows only
  the older ones (also acceptable); pick the simpler.
- The top-3 tile layout, within existing tile styles.

## Addendum: more vibrant (owner, 2026-12-19: "Combine into one PR", "Yes, all five")

Same PR. Reuse the site's own colour sources (hero colours from `heroColours()`, team logos
from `team_ref.logo`, existing tokens); no new palette or tokens.

1. **Team logos** on every result card (home Latest results and `SeriesList` cards), beside each
   team name, and on the leader of each home top-performer tile. Teams without a logo stay text.
2. **Home Hero pick leaders:** hero-colour rows and portrait rings plus a hero-colour bar under
   pick rate, as the team page's hero pool does (`hue`, `bar: { hue: 'row' }`).
3. **Hero page:** the record stat tiles are tinted with that hero's colour (a top edge in the hue
   and a faint hue-mixed background); text contrast stays ≥ 4.5:1. A hero with no colour keeps
   today's tiles.
4. **Section headings:** a small accent lozenge before each page section's h2 (`main` sections
   only; not card titles, not the footer). **Cards:** a soft glow and stronger border on hover
   for cards that contain a link; it must keep the winner accent edge and the focus ring, and
   respect `prefers-reduced-motion` (no transition then).
5. **Top-performer tiles:** rank numbers 1–2–3, and the leader block lightly tinted
   (`--accent-tint`).

Anti-goals as above: no data removed, colour never the only cue, gallery shows any new pattern.

# Clearer winners on result cards — design (short)

Status: approved by the owner 2026-12-19 ("yes, include the match page series strip too").
Branch `winners-clearer`.

## Intent

Visitors scanning a page of result cards should see each winner at a glance, without reading
"X won". Today the home "Latest results" cards show a small ✓ beside the winner, the series
cards show the winner only in bold, and loser and winner names look the same.

## Scope

1. Home "Latest results" cards (`site/src/pages/index.astro`).
2. Series cards (`site/src/components/SeriesList.astro`, used on event, team and series pages).
3. The match page Series strip (`site/src/pages/match/[id].astro`, `m.series_strip`).

## Design (owner-approved)

One treatment everywhere:
- **Names:** the winner is in full text colour and bold, with a small "WIN" tag. The loser is
  dimmed to the muted text colour.
- **Score:** the winner's number is bright, the loser's number dimmed.
- **Edge:** a thin accent bar on the winner's side of the card.
- **Game lines** (cards and Series strip): the winner's name in normal text, not grey; the time
  stays muted. On the Series strip each game box also gets the Win tag, the winner's name bold
  and the accent edge (added after the first screenshots showed the strip barely changed; the
  owner approved it from the second set).
- **No winner** (tie, in progress, scheduled, unresolved, completed without a counted result):
  no tag and no dimming.
- **Awarded** results (`result_source === 'awarded'`): the tag reads "Awarded" instead of "WIN".
- **Colour is never the only cue.** The tag text and the dimming carry the meaning, and screen
  readers get the winner from text: the existing "X won" result line stays (visually it may be
  shortened, but it stays in the accessibility tree).
- Only §13 tokens and gallery components. Update the gallery (`/dev/components`) with a won, an
  awarded and a no-result card.

## Approaches

1. **Shared winner view-model plus CSS (chosen):** extend `seriesView()` and the home-card mapping
   with a per-team `outcome` (`won | lost | none`) and an `awarded` flag, and render the tag,
   dimming and edge from it in each template. This keeps one rule for who won, unit-tested.
2. A new shared `ResultCard` component replacing both card markups. Cleaner long-term, but it
   restructures two templates with their own layouts and tests, for no visible gain. Not chosen.
3. CSS-only on the existing `.won` classes. It can't express "loser dimmed" without a loser class,
   nor "awarded" or game lines. Not chosen.

## Non-goals

- Changing data or contracts. No new statistics.
- Team colour badges, or roster portraits as links (separate suggestions).

## Anti-goals

- Dimming the losing team so far that its name fails WCAG AA contrast (muted text must stay ≥ 4.5:1).
- Marking a winner where the data has none, e.g. a "WIN" tag on a series still in progress.

## Left to the builder

The exact tag style, provided it uses existing badge or tag patterns and tokens. Where the edge
bar sits on cards whose winner is the right-hand team.

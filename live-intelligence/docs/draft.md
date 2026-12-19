# Draft screen reader

`dlns_live.vision.draft.read_draft(image, layout="dlns_2026") -> DraftState | None`
(contract §6.3). It returns None when the PICKS & BANS panel is not on screen.

## What the broadcast shows

The draft is a lower third under the caster cameras.

- Each team has 6 tall hero cards, in screen order rather than pick order, and 2 ban cards.
  Bans are dimmed and desaturated.
- A name tile sits under each card. Once a player has locked in, the tile turns gold (amber)
  or blue (sapphire). Before that it stays dark teal.
- The card art is the official hero card, zoomed to 0.6–0.8 and often mirrored. The panel
  geometry was the same in weeks 01, 20, 40, 58 and 59 (`DLNS_2026_DRAFT`).
- In weeks 01 and 20 the tiles show hero names in a neutral colour, so the tiles never give
  the faction there.

## Method

1. **Presence.** Gold fraction in the logo box × dark fraction × teal headers ≥ 0.5.
   This costs about 0.2 ms when the panel is absent.
2. **Empty slots.** A slot whose grey std is under 12 is empty and reads None.
3. **Matching.** The inner region of the slot is the template. It is slid over every hero
   card (`data/assets/heroes/<id>/card.webp`, the deadlock-api hero assets) at several
   scales and in both orientations, using TM_CCOEFF_NORMED.
   - Picks: scales 0.52–0.88, colour.
   - Bans: scales 0.22–0.36, grey.
   - A coarse pass at 0.3× shortlists 5 heroes; a fine pass at 0.5× decides between them.
4. **Exemplars.** 32 broadcast crops, all checked by eye, are matched in both orientations
   (`draft_exemplars.npz`). They come from dev frames 880 s and 3670 s of kSoLtekXbKk.
5. **Assignment.** Hungarian assignment over the 16 slots, so no hero appears twice.
   A slot scoring under 0.55 reads None.
6. **Faction.** Each panel's faction comes from a vote over its tile colours.
   - If only one side is coloured, it implies the other side.
   - If the two sides contradict each other, both read None.
   - When tiles never colour (older weeks), the lead maps panels to factions by team-name
     OCR. The evaluation calls that mapping the `oracle`.

## Results (truth: `drafts.csv`, the registry draft file sourced from SLMN.GG; written as `label_source: "registry (drafts.csv)"`, which is none of the four values in contracts §5, so the lead should decide which one it maps to)

Per-hero accuracy is measured at the last frame before the game.

| Recording | Status | Picks | Bans | All 16 correct | Lead before game |
|---|---|---|---|---|---|
| held-out qp0mpcj7qYs g1 109111762, v1 | **clean** | 11/12 | 3/4 | never | – |
| held-out g2 109130915, v1 | **clean** | 11/12 | 2/4 | never | – |
| held-out g1, v2 | contaminated | 12/12 | 4/4 | from 880 s | 131 s (oracle); 96 s with own factions |
| held-out g2, v2 | contaminated | 12/12 | 4/4 | from 3602 s | 686 s (oracle); 186 s with own factions |
| dev kSoLtekXbKk g1 | in-sample | 12/12 | 4/4 | from 380 s | 546 s |
| week 20 3AxyKVDgErI g1 50428333 | validation | 12/12 (oracle) | 0/4 | never | – |
| week 01 O6CLG-6Vufw g1 38787362 | validation | 1/12 | 0/4 | never | – |

- **v1** is clean: 27/32 heroes on the held-out recording.
  - Every v1 miss (picks Apollo and Celeste; bans Rem ×2 and Infernus) was a hero whose dev
    exemplar came from the other, mirrored panel.
  - v2 matches exemplars in both orientations. That fix was made after seeing those
    errors, so the v2 held-out numbers are not a clean test.
- **Factions from tiles:**
  - held-out g1: from 720 s, sporadic at first and steady from 915 s;
  - held-out g2: from 3432 s, steady from about 4117 s;
  - dev g1: from 180 s.
  - The reader's own faction call matched the oracle at every last frame where it gave one.
- **Week 20:** all 12 picks are correct, but every ban is wrong. The old ban art does not
  match, and the tiles are neutral, so the reader gives no factions.
- **Week 01** (Aug 2025): hero art has changed since, so the reader is not usable there.

## Latency

These figures were measured with the machine under heavy load (load average 86–160), so a
clean single-process number was not available.

| Case | Time |
|---|---|
| No panel | 0.2 ms |
| Panel shown, dev frames | 3.3 s median |
| Panel shown, held-out g1 run | 2.9 s median, p90 4.3 s |
| Panel shown, held-out g2 run | 2.0 s median, p90 2.1 s |

Read it sparsely, for example every 5–10 s on non-HUD frames. A reader that caches unchanged
slots would also help.

## Failure modes

- A "signature heroes" desk card can pass the presence test (held-out 325 s).
- Hero art changes between patches break both asset and exemplar matching. Refresh the
  card assets and exemplars after big art patches.
- Bans are small and dim, so they are the weakest slots.
- Faction is unknown until players lock in. In older weeks it is never known from tiles.

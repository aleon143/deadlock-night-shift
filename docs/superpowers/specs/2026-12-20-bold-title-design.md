# Bold title, no moon icons (2026-12-20)

Owner request: "Can you get rid of the moon idea in the events page, is out of place and doesnt make sense for first
time seeing. Look to make the Night Shifts Stats title more bolder to give better sense of indetity to the site."
Owner picks from the mockup sheet: title "A Heavy"; moons "All small moon icons" (remove the phase icons everywhere;
keep the crescent logo and the moon-over-city header art).
Mockups: /private/tmp/claude-501/s/820040405149/scratchpad/ident/t-A.png (title) and e-*-off.png (no moons).

## 1. Remove every small moon-phase icon
- Events list Start column (`RichCell.moon`, `.moon-cell` in DataTable.svelte, `moonOf` in eventListRows).
- Event page eyebrow moon (PageHeader `moon` prop renders the eyebrow icon). The event page must KEEP its
  MoonCity header art with the event's start-date moon: switch it to the `cityMoon` prop (as match/series pages do)
  and drop the eyebrow rendering entirely.
- Result-card meta moons (SeriesList.astro, pages/index.astro `.meta-moon`, `seriesView`'s `moon` field if only used
  for that).
- Remove now-unused code (MoonPhase.svelte if nothing else uses it, its gallery sample `#moon-sample`, `.meta-moon`
  CSS, `RichCell.moon`), and the tests that asserted the icons. Keep lib/moon.ts, MoonCity, `seriesMoon` /
  `eventStartDates` / `cityMoon` (they drive the header art), the crescent logo and favicon.
- e2e: no `.moon` phase icon on /events/, an event page, home result cards and a team page's series cards; the event
  page's MoonCity still carries its start-date phase.

## 2. Heavy title (top-bar brand and the home h1)
- Load Cinzel 800 and 900 (`@fontsource/cinzel/latin-800.css`, `latin-900.css`, already a dependency) in
  AppShell beside 600/700.
- `.brand-text`: weight 900, font-size 1.6rem (≈25.6 px), letter-spacing 0.06em. `.brand-sub` ("Stats"): `--accent`,
  weight 800.
- `.mark`: 32 px, 2px `--accent` ring, `box-shadow: 0 0 12px var(--glow)`; crescent svg 20 px.
- Home (non-compact) PageHeader h1: weight 900.
- Must still fit with no horizontal overflow at 375/768/1280 px. At 768 px and up brand and search share row one; on
  phones (below 640 px) search already sits on its own row under the brand (layout predating this change, kept);
  scale the brand down below 640 px if needed (e.g. 1.25rem, mark 26 px). axe green.
- Gallery/§13: note the brand treatment in §13 of docs/implementation-plan.md (typography) and the gallery header
  sample if there is one. e2e: computed font-weight 900 and colour of "Stats" = --accent; no overflow at 375.

## 3. Review log
Owner decision rows dated 2026-12-20: (a) moon-phase icons removed site-wide (supersedes those parts of the Moonlit
decision; header art, logo and favicon stay); (b) heavy brand title.

## Constraints and checks
Tokens only; amber/sapphire reserved for sides; real fixture data only; no Prettier.
cd site && npm run check && npm run lint && npm test && npm run test:e2e (restore site/docs/gallery.png). If the
machine is overloaded (Playwright timeouts), re-run failures with `--workers=2 --timeout=120000` and report.

# Clarity: less text, clear winners, bolder colour (2026-12-20)

Owner request: "To help reduce visual clutter can you look to remove alot of text and make them more concise. For the
matches can you add a visual effect to make it more clear as to what team won, such as adding a green hue to the winner
and red hue to the loser. Can you get rid of the last 8 weeks with the moons on the homepage. Look to add more vibrancy
and contrast to the site as a whole to aid with the visual appeal of the site as a whole."

Owner picks from the mockup sheet (2026-12-20): win colours "Everywhere shown"; text "Cut hard"; vibrancy "Go bolder"
(stronger colour: more hero colour in tables and cards, brighter accent).
Mockups: /private/tmp/claude-501/s/820040405149/scratchpad/clarity/m-*.png (CSS/JS in mock.mjs beside them).

## Global constraints
- Colours only from §13 tokens (site/src/styles/tokens.css). New tokens are allowed but must be added to tokens.css AND
  documented in §13 of docs/implementation-plan.md and the gallery. Amber/sapphire stay reserved for the in-game sides.
- Colour is never the only signal: Win / Awarded tags, bold winner and the "won"/"lost" text stay.
- axe stays green (WCAG AA contrast) at 375/768/1280. No motion beyond what exists.
- Real fixture data only (site/tests/fixtures/data); unit tests may use in-memory data.
- Keep the dlns-stats and SLMN.GG credits wherever their data is used (project rule).
- Glossary, Data and Coverage pages keep their reference text.
- No Prettier. Checks: cd site && npm run check && npm run lint && npm test && npm run test:e2e; restore
  site/docs/gallery.png afterwards.

## Task 1: Green winner, red loser, everywhere a result is shown
- Tokens: `--win: var(--positive)`, `--loss: var(--negative)`, `--win-tint: rgb(90 209 154 / 0.16)`,
  `--loss-tint: rgb(255 107 107 / 0.12)` (tune for AA).
- Result cards (home Latest results, SeriesList; `.result-card` in base.css): 4px `--win` edge on the winner's side
  and 4px `--loss` edge on the loser's side (replacing the teal accent edge), a horizontal gradient from `--win-tint`
  on the winner side to `--loss-tint` on the loser side, winner score in `--win`, loser score in `--loss`. The winner
  glow becomes green. No treatment when there is no counted result. ResultTag "Win" uses `--win`.
- Matches table (/matches/ and every DataTable listing matches with Amber/Sapphire or team columns): the winner's
  team cell gets a `--win-tint` gradient, a 3px `--win` inset edge and a green-tinted link; the loser's cell the same
  in `--loss`. Drive it from data (a `outcome?: 'won' | 'lost'` on the rich cell or equivalent), not text matching.
- Match page scoreboards (`section.board`): the winning board a 4px `--win` top border, `--win-tint` header wash and
  green team name; the losing board the same in `--loss`. Side tags (Amber/Sapphire) stay.
- Match page series strip (SeriesStrip.astro) and any W/L result column (team recent series, head-to-head,
  recent form): winner/`W` in `--win`, loser/`L` in `--loss`.
- Gallery: update the result-card, scoreboard and table samples. e2e: computed colours for winner and loser on a
  home card (both sides a and b), a matches-table row, both match boards, and no colour on a no-winner card.
- Review log decision row: supersedes "accent edge on the winner's side" from the clearer-winners decision.

## Task 2: Cut text hard; remove the home week strip
- Remove the home "last 8 weeks" strip entirely: WeekStrip.astro, lib/week-strip.ts, their tests, gallery entry and
  e2e. Moons elsewhere stay.
- Page subtitles: one short line (about 8 words max), e.g. Matches "Every counted game.", Events "Every Night Shift
  event, newest first.", Heroes "Every hero picked or banned.", Players/Teams "Every player/team with a counted game.",
  Leaderboards "Top players per stat.", Compare "Two players side by side.".
- Method notes (95% Wilson intervals, "under 10 games flagged", "Pick rate is …", "Filters live in the address bar",
  "Ranked by series wins …", chart explanation captions, "Scope: all eligible games"): remove from captions and
  scope lines. Each page that had them gets one small "How it's counted" link (to the matching /glossary/ anchor) in a
  consistent place (end of the scope line, or under the header). Low-sample tags and CI values themselves stay. Charts
  keep an accessible name (aria-label) when a visible caption goes.
- Series page: the explainer paragraph becomes one short line; head-to-head with no meetings and recent form with no
  earlier series collapse into one line ("First meeting. Neither team had an earlier series." or per-team variants);
  roster captions shortened to a few words.
- Hero pools in roster tables: top 5 heroes, then "+N more" (use the existing Disclosure pattern to reveal the rest).
- Events page: the "Not counted" and coverage paragraphs become one line with a link to Coverage.
- Review log decision row: week strip removed (supersedes that Moonlit element); hard text cut.

## Task 3: Bolder colour and contrast
- Tokens (bolder than the mockup): darker `--bg` (#070b10), lifted surfaces (#111d28 / #182a38 / #21384b), brighter
  borders (#30495c, strong #6f93ab), `--text` #f3f8fb, `--text-muted` #a8bccb, brighter `--accent` #5ef2ea with
  `--glow` at .45 and `--accent-tint` .12; new `--wash-teal` / `--wash-violet` for a soft fixed background wash.
- Page background: radial teal wash top-left and violet wash top-right.
- Tables: teal-tinted header gradient with `--text` header labels, subtle zebra rows, row hover tint.
- Cards and panels: soft depth shadow + lit edge; section h2 with a faint accent glow.
- More hero colour: hero chips/portraits ringed in the hero colour (heroColours()), heroes table rows with a hero
  colour edge, top-performer tiles and hero stat tiles tinted with the hero colour where a hero is known.
- Update §13 token values in docs/implementation-plan.md and the gallery swatches; axe green.
- Review log decision row: bolder palette.

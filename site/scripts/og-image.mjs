// Renders public/og.png (1200 x 630), the preview card shown when a link to the site is shared.
// Uses the built site's own header (fonts, tokens, moon over the city), so it follows the design:
//   npm run build && npx astro preview --port 4329 &   then   node scripts/og-image.mjs [base URL]
import { chromium } from '@playwright/test';

const base = process.argv[2] ?? 'http://localhost:4329/';
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
await page.goto(new URL('events/', base).href);
await page.evaluate(async () => {
  await document.fonts.ready;
  const city = document.querySelector('.moon-city');
  const mark = document.querySelector('.brand .mark');
  if (!city || !mark) throw new Error('header art or brand mark not found');
  const card = document.createElement('div');
  card.id = 'og';
  const text = document.createElement('div');
  text.className = 'og-text';
  text.innerHTML =
    '<p class="og-eyebrow">Deadlock Night Shift</p><h1>Night Shift <span>Stats</span></h1><p class="og-sub">Match, player, team and hero stats for the community tournament</p>';
  card.append(city, text);
  document.body.replaceChildren(card);
  const style = document.createElement('style');
  style.textContent = `
    #og { position: relative; width: 1200px; height: 630px; overflow: hidden; background: radial-gradient(900px 520px at 78% 30%, color-mix(in srgb, var(--accent) 16%, transparent), transparent), var(--bg); }
    #og .moon-city { display: block; inset: 0; width: 100%; z-index: 0; }
    #og .orb { top: 96px; right: 96px; width: 250px; height: 250px; transform: none; }
    #og .sky { width: 1200px; height: 225px; }
    #og .og-text { position: absolute; left: 72px; top: 52px; width: 780px; }
    #og p { margin: 0; }
    #og .og-eyebrow { font-size: 26px; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: var(--text-muted); }
    #og h1 { margin: 16px 0 22px; font-size: 92px; line-height: 1.08; }
    #og h1 span { color: var(--accent); }
    #og .og-sub { width: 560px; font-size: 32px; line-height: 1.4; color: var(--text); }`;
  document.head.append(style);
});
await page.screenshot({ path: new URL('../public/og.png', import.meta.url).pathname });
await browser.close();

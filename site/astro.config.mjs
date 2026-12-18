// @ts-check
import { cpSync, existsSync, readdirSync, rmSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';

// GitHub Pages serves the project under /deadlock-night-shift/.
// Set SITE_BASE=/deadlock-night-shift/ in the deploy job; local dev uses "/".
const base = process.env.SITE_BASE ?? '/';
const site = process.env.SITE_URL ?? 'https://aleon143.github.io';

/**
 * The exported JSON lives in DLNS_DATA_DIR (default public/data, the real export; see
 * src/lib/data.ts). When it points elsewhere, such as the committed fixture slice in CI,
 * copy it to dist/data/ so islands can fetch the facts files at the same URLs.
 * @returns {import('astro').AstroIntegration}
 */
function dlnsData() {
  const siteDir = fileURLToPath(new URL('.', import.meta.url));
  const dataDir = resolve(siteDir, process.env.DLNS_DATA_DIR ?? 'public/data');
  const inPublic = dataDir === resolve(siteDir, 'public/data');
  return {
    name: 'dlns-data',
    hooks: {
      'astro:build:done': ({ dir }) => {
        if (inPublic || !existsSync(dataDir)) return;
        // Astro has already copied public/data (a local full export, if any) into dist/data;
        // none of it may leak into a fixture build (P3-5). Remove exactly what came from
        // public/data, not the whole folder: the Data page is built at dist/data/index.html.
        const target = fileURLToPath(new URL('data/', dir));
        const publicData = resolve(siteDir, 'public/data');
        if (existsSync(publicData)) {
          for (const entry of readdirSync(publicData)) {
            rmSync(resolve(target, entry), { recursive: true, force: true });
          }
        }
        cpSync(dataDir, target, { recursive: true });
      },
    },
  };
}

export default defineConfig({
  site,
  base,
  output: 'static',
  trailingSlash: 'ignore',
  integrations: [svelte(), dlnsData()],
  build: { format: 'directory' },
});

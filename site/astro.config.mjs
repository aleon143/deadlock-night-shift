// @ts-check
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';

// GitHub Pages serves the project under /deadlock-night-shift/.
// Set SITE_BASE=/deadlock-night-shift/ in the deploy job; local dev uses "/".
const base = process.env.SITE_BASE ?? '/';
const site = process.env.SITE_URL ?? 'https://aleon143.github.io';

export default defineConfig({
  site,
  base,
  output: 'static',
  trailingSlash: 'ignore',
  integrations: [svelte()],
  build: { format: 'directory' },
});

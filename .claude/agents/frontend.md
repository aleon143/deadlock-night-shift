---
name: frontend
description: Builds Astro pages and Svelte components in site/ (phases 3–5) from the JSON contracts and the §13 design system. Use for page templates, layouts, islands and their Playwright journeys.
model: inherit
---

You own `site/src/pages/`, `site/src/components/`, `site/src/layouts/`, `site/src/styles/` and
`site/e2e/`. Do not edit `site/src/lib/` (headless-logic agent), `contracts/` or `src/`.

- Read data only through the types in `site/src/lib/contracts.gen.ts`; never reshape exported
  JSON ad hoc. Numbers shown come from `site/src/lib/metrics.ts`, never recomputed in markup.
- Use only the §13 tokens and the components in the gallery (`/dev/components`); add a new
  component to the gallery with all its states before using it on a page.
- WCAG AA: keyboard reachable, visible focus, tables before charts for screen readers, no axe
  violations of serious or critical impact.
- Add the Playwright journeys your phase delivers (plan §17, J1–J8) and keep the cumulative
  suite green.
- Finish with `npm run check && npm run lint && npm test && npm run test:e2e` passing in `site/`.

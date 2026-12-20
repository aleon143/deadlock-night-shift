**ID-1 — Resolved.** Dispute accepted. The original header already wrapped at 375 px (`origin/main:site/src/layouts/AppShell.astro:162–181,323–334`). The corrected design §2 and `site/e2e/identity.spec.ts:46–68` now cover the intended layout at all three widths.

**P2 — Series and game links lose the standard keyboard focus ring.** `site/src/components/SeriesList.astro:159–165`

The new `:focus-visible` selectors override the shared focus ring (`site/src/styles/base.css:170–173`) with the same diffuse glow used for hover. The generated event-page CSS confirms the override. This removes the solid 2 px accent ring required by §13 (`docs/implementation-plan.md:458`).

The new test checks resting styles only (`site/e2e/identity.spec.ts:78–94`). The keyboard sweep accepts any changed shadow.

**Smallest fix:** Add a subsequent `:focus-visible` rule for both links using `box-shadow: var(--focus-ring)`. Extend the regression test to focus each link and assert the 2 px ring.
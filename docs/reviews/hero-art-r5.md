**No P2+ findings.** Three P3 findings in `50ff7b9`.

| Severity | File | Finding and smallest fix |
|---|---|---|
| P3 | `site/e2e/hero-art.spec.ts:74–76` | The regression test checks only `dl, .stat` and the section heading. Moving the Win rate tile into the banner and removing the picks summary still satisfies both assertions. Assert the expected banner text and fixture-derived statistics below it. |
| P3 | `site/src/components/HeroBanner.astro:140–146` | `.details` retains flex layout and a gap despite having only one possible child. Remove the redundant flex and gap declarations. |
| P3 | `docs/review-log.md:125`, `site/src/pages/hero/[id].astro:49–64` | The decision says all three statistics appear in tiles. Picks actually appear in the scope line above the two rate tiles. Update the wording to reflect the existing layout. |

**Verification:** Inspected all 30 prebuilt hero pages and five gallery states. Banner statistics are gone, rate values match their exports, and decorative image alt text and heading hierarchy remain correct. No previous findings reopened.

Full Playwright and axe suites were not rerun under the read-only constraint.
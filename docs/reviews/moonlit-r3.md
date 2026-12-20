## Round 2 verification

| Finding | Verdict | Evidence |
|---|---|---|
| Historical and undated moons | **Resolved** | `site/src/components/PageHeader.astro:34–38,54` makes live updates explicit. All 548 match, 288 series and 70 event headers with art have the correct event-date SVG path and no live flag. Null dates suppress MoonCity. |
| Skyline contrast | **Resolved** | `site/src/components/MoonCity.astro:51–54` clips the artwork to 36vw. `site/e2e/layout-header-coverage.spec.ts:147–162` checks separation at 1024px. |
| Live-update regression test | **Partial** | `site/e2e/moonlit.spec.ts:295–327` checks exact paths and the remaining icon sizes, but the clock still advances. |
| Halo colours | **Resolved** | `site/src/components/MoonCity.astro:65` uses `--glow` and `--accent` exclusively. |
| Gallery frame | **Resolved** | `site/src/pages/dev/components.astro:995–999` establishes positioning, isolation and height. `site/e2e/moonlit.spec.ts:329–344` checks orb containment. |

## Remaining P2 findings

**P2 — `site/e2e/moonlit.spec.ts:307–311` — The exact-path test is timing-dependent.**

`clock.install()` starts a running clock. For the second test date, the expected terminator radius changes from `7.0840` to `7.0839` after just 721 ms. I reproduced the mismatch using the installed Playwright clock implementation and the bundled MoonCity script with a simulated 900 ms navigation delay.

**Smallest fix:** Replace `clock.install({ time: new Date(iso) })` with `clock.setFixedTime(new Date(iso))`.

**P2 — `site/e2e/moonlit.spec.ts:276–293` — Historical-header regression coverage accepts the wrong date and misses series and undated headers.**

All 15 fixture matches retain their event's phase index when calculated from their own timestamp, despite producing different SVG paths. For match `39915107`, both dates yield index 1, but the terminator radius changes from `33.5330` to `31.1123`. Across the full export, 139 of 548 matches would even change index. No equivalent series-header assertion exists, and line 287 rejects an undated fixture instead of verifying moon suppression.

**Smallest fix:** Compare the exact rendered path against `litPath()` using the event start date for both match and series headers. Add an undated case asserting that `.moon-city` is absent.

**P2 — `site/src/components/MoonCity.astro:65` — The halo token fix has no regression test.**

Reverting the second shadow to `--hero-accent` would pass the current MoonCity tests. The token tests validate token definitions but never inspect the orb's computed filter.

**Smallest fix:** On a fixture header whose hero accent differs from the theme accent, assert that the second computed drop-shadow uses `--accent`.

**Verification:** 116 targeted Vitest tests passed. I checked generated HTML and exercised the bundled client script in JSDOM. I did not rerun Playwright or axe in the read-only sandbox.
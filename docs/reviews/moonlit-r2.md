## Round 1 verification

All four P2 findings are **resolved** in `22ce14a`.

| Finding | Evidence in `site/e2e/moonlit.spec.ts` |
|---|---|
| Event-date moon | Lines 80–103 compare the exact SVG path on both home and `SeriesList` cards. |
| Week-strip links | Lines 116–137 require each available event’s destination and HTTP 200. |
| Star opacity | Lines 171–188 check every gradient centre and reject opaque or transparent stars. |
| Winner glow | Lines 196–222 verify computed glow colour and geometry on both winning sides, including hover. |

## New findings

**P2 — `site/src/components/PageHeader.astro:34,50` — Historical match and series headers show today’s moon.**

The fallback treats every missing `moon` prop as a live page. Both `site/src/pages/match/[id].astro:124` and `site/src/pages/series/[id].astro:163` omit it. The generated export has all 548 match headers and 288 series headers with art marked `data-live="yes"`. For example, `/event/ns-week-03/` shows phase 1 while `/match/39915107/` shows phase 3. An undated event also incorrectly receives today’s moon.

**Smallest fix:** Make live behavior explicit, pass the event-start phase to historical headers, and suppress the moon for unknown event dates. Add regression tests for both cases.

**P2 — `site/src/components/MoonCity.astro:41–42,64–69` — Skyline windows can reduce text contrast below AA.**

The skyline is painted above the scrim. At 1024 px, a 113.6 px header produces a 472.6 px skyline starting at x=551.4, while the text zone extends to x=655.4. The window at SVG coordinates `(94,80)` consequently lands inside the metadata line at approximately `(621,84)`. Its 35% `--text` fill over `--bg` produces `#575d62`, yielding **2.68:1** against `--text-muted`.

**Smallest fix:** Clip MoonCity to the rightmost 36% art zone. Restore a geometric separation test at 1024 px and with wrapped metadata.

**P2 — `site/e2e/moonlit.spec.ts:249–273` — The live-update test passes with the client script removed.**

The build and test use the same current date. The assertion checks only `data-phase`, so stale SVG paths also pass. The new 18 px and 22 px sizes are untested.

**Smallest fix:** Freeze the browser clock to a different phase, assert the exact updated path and unchanged header geometry, verify fixed event phases, and cover absent elements and all four sizes.

**P2 — `site/src/components/MoonCity.astro:62` — The moon halo introduces unrestricted hero colours.**

`--hero-accent` resolves to arbitrary hero data, including `#c93c26` on the generated week-one finals header. This extends hero colour beyond its approved §13 uses and violates the token-only ornament requirement.

**Smallest fix:** Use `--glow` or `--accent` for the second shadow.

**P2 — `site/src/pages/dev/components.astro:906–908,995–999` — The standalone MoonCity gallery sample has no drawable frame.**

Its only child is absolutely positioned with negative stacking order. The frame has neither a positioning context nor a height, so the sample collapses to its borders.

**Smallest fix:** Give `.moon-city-sample` relative positioning, isolation and an explicit height. Assert that the orb renders inside its frame.

**Verification:** 107 targeted unit tests passed using an in-memory Vitest configuration. I checked generated HTML and exercised the bundled client script with missing elements in JSDOM without errors. Contrast and geometry findings are calculated from CSS. I did not rerun Playwright or axe in the read-only sandbox.
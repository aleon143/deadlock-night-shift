**P2 — `site/e2e/moonlit.spec.ts:79` — The one-week-one-moon regression test accepts the wrong date.** All eight fixture series have the same phase index as their event, even though their SVG paths differ. For `ns-week-04-na-finals`, using the series timestamp changes the terminator radius from `0.6230` to `0.7117` while retaining index 3. Across the full export, 50 of 291 dated series even change phase index.

**Smallest fix:** Assert the rendered path’s `d` against `litPath()` using the event date. Cover both home and `SeriesList` cards.

**P2 — `site/e2e/moonlit.spec.ts:103` — The week strip can lose every link and still pass.** The test checks HTTP status only when an anchor exists. Rendering all three fixture events as plain text, or pointing every link at the same existing event, satisfies the assertions.

**Smallest fix:** Use `fixtureIds('event')` to determine which entries require links. Assert each expected destination and require plain text only for missing pages.

**P2 — `site/e2e/moonlit.spec.ts:139–146` — The contrast guard accepts fully opaque stars.** Replacing `--star` with `var(--text)` produces opaque `rgb(...)` centres that the regex skips. The twelve transparent gradient endpoints still supply twelve zero-alpha matches. I reproduced this against the matcher in memory.

**Smallest fix:** Check each gradient’s centre colour individually, treating opaque `rgb(...)` as alpha 1. Require `0 < alpha <= 0.15`.

**P2 — `site/e2e/moonlit.spec.ts:156–172` — Winner glow coverage misses side A and accepts transparent shadows.** The first fixture winner is Team Focus on side B. Removing both side-A winner glows leaves this test green. A transparent shadow also satisfies the geometry regex.

**Smallest fix:** Exercise one fixture card per winning side and assert the computed glow colour and geometry at rest and on hover.

These are regression-coverage findings. I verified the existing generated event pages and timezone calculations read-only. I did not rerun Playwright.
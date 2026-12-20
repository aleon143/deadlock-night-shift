**Round 3 P2 — Resolved.** `site/e2e/declutter.spec.ts:359` now scopes the locator to the rank’s adjacent hidden label. In-memory reproduction with a compact low-sample badge returned only `Rank 2:`, excluding the badge text.

**Series accent — Verified.** `ade075f` applies the shared accent rule to the Series heading. The gallery and match page render the same component. The existing QA report passes the accent e2e across all three viewports.

Review was read-only. I inspected the existing QA results without rerunning Playwright.

No P2+ findings.
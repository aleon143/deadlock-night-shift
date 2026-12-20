**P2 — Mobile header wraps onto three rows at 375 px.** `site/src/layouts/AppShell.astro:214–225,340–350`

The mobile brand measures approximately 253 px using the bundled Cinzel font metrics. With the 160 px search minimum and 16 px gap, the first row needs approximately 429 px but has only 343 px available. Search wraps below the brand, violating design §2.

The regression test at `site/e2e/identity.spec.ts:53–57` misses this because it checks only the brand and navigation positions, never the search box.

**Smallest fix:** Reduce the mobile brand footprint or use a compact, accessible search control. Assert that the brand and search bounding boxes overlap vertically and both sit above navigation at all three specified widths.
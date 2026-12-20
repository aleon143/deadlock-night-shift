- **WK-1 — Resolved.** `site/src/pages/index.astro:196–204` preserves event links and per-event empty states. All four helper tests passed.
- **WK-2 — Partial (P2).** `site/src/pages/index.astro:200`, `site/e2e/week-standings.spec.ts:8`. The helper tests verify ordering and distinct IDs, but changing rendering to `weekBlocks.slice(0, 1).map(...)` would still pass CI. Smallest fix: render the standings section in an isolated component test with two synthetic events and assert both linked headings appear in order with distinct IDs. No shared fixture changes needed.

No new P0–P2 findings.
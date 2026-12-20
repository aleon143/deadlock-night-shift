### Round 5 — Resolved

`7a7f0dc` fixes all four glossary entries in both copies. Verified the 10-game threshold and wording, and reproduced all 25 low-sample badges per average board at `min=1`. Regression coverage at `site/e2e/clarity-text.spec.ts:102–114`.

### New finding — P2

**Total-ranking glossary incorrectly claims every player is ranked.** `src/dlns/export/glossary.json:317`, `site/tests/fixtures/data/pages/glossary.json:221`.

Players with no recorded value are excluded under `site/src/lib/leaderboards-model.ts:168–171` and `contracts/page-leaderboards.schema.json:151`.

**Evidence:** Reproduced the missing-damage scenario from `site/e2e/explorer-recovery.spec.ts:83–98`. The total leaderboard reports “1 without a recorded value not ranked,” while its linked glossary claims every player is ranked.

**Smallest fix:** Qualify both glossary copies to say “Ranks every player with a recorded value, with no minimum-games requirement.” Extend the existing regression test to check the linked definition.

**Verification:** 489 site unit tests and 63 targeted Python tests passed. Verified the built leaderboard using jsdom. Playwright was not rerun.
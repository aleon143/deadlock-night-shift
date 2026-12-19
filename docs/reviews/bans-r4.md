## Round 3 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| BAN-9 | **Resolved** | Missing map links preserve the existing CSV and identify the dropped match. An empty game fetch fails. `--allow-drop` explicitly permits removal. |
| BAN-10 | **Resolved** | A counted game with a blank match ID aborts before network requests or CSV writes. |
| BAN-11 | **Resolved** | `_positive_int` rejects zero, negative, fractional, boolean and malformed hero IDs. All eleven regression cases passed. |
| BAN-12 | **Resolved** | Partial event and match response tests now assert `SlmnFetchError`, exit code 1 and CSV preservation. |

## New findings

### P2 — Contract examples attribute incorrect bans to a real match

**Files** `contracts/examples/page-match.json:35–76`, `contracts/examples/facts-hero-match.json:293–343`, `contracts/examples/page-team.json:323–359`

The examples document a fabricated draft for match 152324662, which `docs/schema.md:360–368` identifies as a real regression fixture. The component gallery also renders this draft under the actual teams’ names.

**Evidence** The example assigns Lady Geist to Team Focus's bans. The committed registry (`data/nightshift/drafts.csv:7326–7343`) and real export assign her to AUSKR. The example has 16 steps and four bans, whereas the actual draft has 18 steps and six bans. Its pick order also differs.

**Smallest fix** Populate the draft and corresponding ban examples from the reviewed match rows. Extend `test_example_sums_agree_across_files` to verify draft entries and banning sides against the registry.

### P2 — Undrafted matches assert an unsupported reason for missing data

**Files** `site/src/components/DraftStrip.astro:28–29`, `site/e2e/bans.spec.ts:39–68`

Every null draft displays “No draft from SLMN.GG matches this game's heroes.” The export carries no reason for a missing draft. Newly synced matches can have valid SLMN drafts awaiting the separate manual refresh.

**Evidence** Building match 152324662 in memory without the optional draft rows produced `draft: null`, despite its verified 18-step draft. The full export contains 94 undrafted matches, while the original fetch report identifies only one picks mismatch. The planned undrafted-match rendering test is also absent.

**Smallest fix** Keep “No draft recorded” and use a neutral explanation that the dataset has no recorded draft for this game. Add the Task 5 browser assertion using an undrafted match or the gallery's null-draft component.

---

**Verification** All 454 committed drafts matched archived picks by side. Independent calculations confirmed all 1,912 bans, hero rates, team rankings and search coverage. All 312 tested filter combinations agreed with the TypeScript implementation, including 12 nonempty scopes without drafts. All 221 selected offline Python tests passed. The full CI and browser suites were not rerun.
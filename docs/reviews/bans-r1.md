### P2 — Incomplete SLMN responses can erase valid drafts

**File:** `src/dlns/drafts.py:102–103,118–132`, `tools/fetch_drafts.py:95–96`

The empty-fetch guard stops at matches. Missing map or hero records produce warnings, but the CLI still overwrites the reviewed CSV and exits successfully.

**Evidence:** Using the existing `FakeSlmn` fixture, removing all `recGame*` records or all `recHero*` records produced exit code 0 and a write of zero rows. Removing only `recGame2` dropped match 152343093 without naming it in the report.

**Smallest fix:** Reject incomplete responses for requested records before writing. Add regression tests proving that empty or partial map and hero responses preserve the previous CSV and return a nonzero exit code.

### P2 — Banned-only heroes are missing from global search

**File:** `src/dlns/export/heroes.py:105`, `src/dlns/export/search.py:61`

Hero pages now include the union of picked and banned heroes, while search still indexes only picked heroes. This violates the phase 4 acceptance criterion in implementation plan §20.

**Evidence:** The committed site fixture contains pages for Mina (63), Drifter (64), Rem (79) and Violet (86), all absent from `search/index.json`. Each has bans and zero picks.

**Smallest fix:** Index the union of picked and banned hero IDs. Add an export regression test asserting that every exported hero page has a corresponding search entry. Update the picked-only descriptions in `docs/export.md`.

### P2 — Registry validation accepts impossible draft step numbers

**File:** `src/dlns/registry/validation/drafts.py:82–84`

Validation checks uniqueness and mixed numbered/blank orders but never requires numbered drafts to contain exactly steps `1..N`. Invalid step numbers consequently reach the match page as authoritative draft order.

**Evidence:** Changing step 1 of match 68622582 to 99 in an in-memory copy of the committed registry produced no draft validation errors. The exporter would sort that first action last and display step 99.

**Smallest fix:** For fully numbered drafts, require the sorted orders to equal `range(1, len(group) + 1)`. Add regression tests for missing and out-of-range steps.

### P2 — The next valid draft refresh will fail CI

**File:** `tests/registry/test_registry_drafts.py:109`

The committed-registry test requires exactly 454 drafted matches. The documented weekly refresh necessarily changes that count as new games arrive or previously invalid drafts become valid.

**Evidence:** A refresh adding one valid draft produces 455 matches and fails the unconditional equality assertion. CI runs this test through `.github/workflows/ci.yml:23`.

**Smallest fix:** Pin the historical coverage expectation to a fixed fixture or historical match set, while independently validating the entire evolving registry. Add a regression case covering an additional valid draft.

### P2 — The weekly refresh instructions omit required local inputs

**File:** `docs/operations.md:49–58`

The instructions tell maintainers to refresh after the automated sync and commit to the same PR. The discovery PR has already merged by then, and the automated workflow publishes the new archive and proposes registry status changes separately.

**Evidence:** `tools/fetch_drafts.py:67–87` requires locally counted games and archived payloads. Running the documented commands from the discovery checkout leaves new games pending or missing from the local archive, excluding them from the regenerated CSV.

**Smallest fix:** Document checking out the sync branch or updated main, running `tools/archive_release.sh pull`, then regenerating and reviewing drafts in the sync PR or a subsequent PR.

### P2 — Banned-hero fallback initials fail WCAG AA contrast

**File:** `site/src/components/DraftStrip.astro:146–160`

The ban treatment applies grayscale and 75% opacity to fallback initials as well as portraits. This makes the visible hero identifier too faint when artwork is unavailable.

**Evidence:** With the §13 tokens, the resulting text is approximately `#83878b` over `#203040`, yielding **3.72:1** contrast against the required 4.5:1 for 12px text. The contract example used by the gallery has null portraits for all four bans.

**Smallest fix:** Apply dimming and grayscale only to images. Keep fallback initials at full contrast and retain the strike and Ban label. Add a contrast regression test for the missing-portrait state.
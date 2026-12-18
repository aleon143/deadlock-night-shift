## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| HA-1 | Resolved | Reused `HeroArt` across three in-memory exports. Referenced and copied image counts matched exactly at 36, 0 and 36. |
| HA-2 | Partial | Retired entries are reported correctly and preserved. The documented reconciliation can still leave CI or the build broken. |
| HA-3 | Resolved | Reproduced the malformed port between two successful downloads. Both successful entries reached the manifest. |
| HA-4 | Resolved | GIF, TIFF and PNG were rejected for portraits and cards. Backgrounds were correctly converted to WebP. |
| HA-5 | Resolved | README and rendered Data page consistently exclude Valve artwork from MIT. |
| HA-6 | Resolved | Verified 220 linked portrait entries across all nine rendered fixture series, including 26 in the week 4 EU finals. |
| HA-7 | Resolved | Verified production asset URLs with both trailing-slash variants and the root base. |
| HA-8 | Resolved | Rendered gallery shows zero picks out of three, unavailable win rate and a 0.0% pick rate with a 0.0–56.1% interval. |

## Round 2 findings

**Two P2 findings and one P3 finding. No P0 or P1 findings.**

### P2 — Retirement instructions can leave the build or CI broken

`docs/operations.md:196–203`

The instructions treat removal of an image and removal of an entire hero identically. They also imply that a successful `hero-images` rerun completes reconciliation.

I reproduced two counterexamples in memory.

- Removing Infernus's card and reconciling its manifest entry produces a successful refresh, but `tests/build/test_pinned_inputs.py:205` still requires that card.
- Removing Infernus entirely and reconciling all three images produces a successful refresh, but `src/dlns/build/pipeline.py:89` raises `BuildError` for fixture match `39915107`, which features hero ID 1.

**Fix:** Distinguish retired artwork from retired heroes. Preserve historical hero metadata needed by counted matches, clearing retired image URLs as appropriate. Require checking affected pinned-input assertions and running the build before declaring reconciliation complete. Add a regression covering a retired hero referenced by a counted match.

### P2 — Partial-response recovery restores only half the pin

`docs/operations.md:199–201`

The documented recovery restores `heroes.json` alone. However, `tools/refresh_assets.py:264–278` has already replaced successful downloads and written their manifest entries before reporting retired images.

I simulated a refresh that removed Infernus's card URL and changed Seven's card URL. The refresh reported one retirement and one successful download. Restoring only `heroes.json` left `2/card.webp` with a manifest source URL that disagreed with the restored pin.

**Fix:** Document restoring all affected pin files together, including the manifest and changed artwork, or rerunning `hero-images` against the restored metadata and verifying consistency. Add a mixed retirement-and-replacement regression.

### P3 — Duplicate hero display names break roster hydration

`site/src/components/DataTable.svelte:234`

The new keyed loop uses `item.text`. Hero identity is the numeric ID, and neither the pin nor the database requires unique display names.

I hydrated the existing compiled roster component in JSDOM with two distinct hero links sharing a display name. Svelte threw `each_key_duplicate`. The unchanged fixture hydrated successfully. The current 65 pinned heroes have unique names, limiting the immediate impact.

**Fix:** Use a stable hero identifier or the unique hero URL as the key, or use an unkeyed loop for these presentational entries. Add a duplicate-label regression.

## Moved axe check

**The reasoning is sound.** Axe's target-size evaluation considers partial obstruction, so a sticky navigation element can produce a scroll-position-dependent failure even for a correctly sized button.

The new check at `site/e2e/hero-art.spec.ts:302` runs before scrolling. Importantly, `site/e2e/j7-series-preview.spec.ts:36` independently scans the same series after `entity-helpers.ts:23–37` hydrates every island and returns to the top. The change therefore retains hydrated accessibility coverage. The 24 px minimum width and height are appropriate.

## Verification

- Three committed hero-input tests passed.
- In-memory export and refresh reproductions completed.
- Inspected all nine existing rendered fixture series and verified roster sorting in JSDOM.
- Reviewed the installed axe implementation and both accessibility test paths.

I did not rerun the full build, Playwright or browser-based axe suites because they write files. No files were modified.

**Recommendation:** Resolve both P2 documentation and recovery gaps before merging.
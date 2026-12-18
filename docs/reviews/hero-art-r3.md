## Round 2 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| HA-2b | Resolved | Omitting Infernus from the API response preserved all 65 heroes and 167 images. Both fixture matches featuring him passed the build’s hero validation. |
| HA-9 | Partial | Restoring tracked artwork and metadata fixes the original reproduction. Newly downloaded, untracked images remain after recovery. |
| HA-10 | Resolved | JSDOM hydration succeeded with duplicate names, both linked and unlinked. The previous key reproduced `each_key_duplicate`. |

## Round 3 findings

**One P2 finding. No P0, P1 or P3 findings.**

### P2 — Partial-response recovery leaves newly downloaded artwork behind

`docs/operations.md:202–205`

The documented `git restore` command restores tracked files only. A refresh can also create new images that survive recovery.

I reproduced this in memory against the committed pins with three simultaneous API changes:

- Infernus loses his card URL.
- Seven receives a replacement card URL.
- Hero 21 receives a previously absent background URL.

After simulating the documented restore, `21/background.webp` remained untracked. Rerunning `hero-images` reported **0 fetched, 167 unchanged, 0 failed**, despite the extra file.

The manifest assertion at `tests/build/test_pinned_inputs.py:220` fails, and the exporter includes the unpinned background because it checks file existence.

**Smallest fix:** Document starting from a clean hero-assets directory, restoring tracked files, and identifying and removing only untracked images created by the failed refresh. Add a regression covering simultaneous retirement, replacement and addition, asserting exact agreement between disk, manifest and metadata after recovery.

## Verification

- Three committed hero-input tests passed.
- Both new Python regression tests passed with in-memory filesystem substitutions.
- Duplicate-label hydration passed with the new key and failed with the previous key.

Reviewed only commit `5388de2` and its relevant dependencies. No files were modified. Full build and browser suites were not rerun under the read-only constraint.
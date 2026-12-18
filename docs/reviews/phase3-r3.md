### Earlier finding

**P3-6 — Resolved.** `tests/test_workflow.py:58–106` adds regression coverage for multi-commit pushes, unavailable previous SHAs, archive uploads after ingestion failure, and deployment blocking.

### New finding

**P2 — Large pushes can silently skip registry synchronization**  
`tools/sync_mode.sh:11,18`

The new `pipefail` setting makes `git diff | grep -q` unreliable for large diffs. When `grep` finds an early match and exits, Git can receive SIGPIPE, causing the pipeline to fail and the script to return `none`.

**Evidence.** Reproduced with a simulated diff containing 100,000 matching registry paths. The script returned `none` instead of `new-only`.

**Smallest fix.** Replace the pipeline with `! git diff --quiet "$before" "$after" -- data/nightshift/` and add a large-diff regression test.

### Verification

The owner-approved series inference matches the documented decision.

The requested `uv run` was blocked by sandbox permissions. Running pytest directly produced **27 passed, 6 setup errors** because the sandbox prohibits temporary Git repositories. All series-result tests passed.
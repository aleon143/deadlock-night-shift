# deadlock-night-shift

Stats dashboard for the Deadlock Night Shift league (hackathon entry, submit 2026-12-30). Python
pipeline (`src/dlns`) builds a DuckDB database from a curated registry and the raw API archive,
exports JSON, and an Astro + Svelte static site (`site/`) renders it on GitHub Pages.

The plan is [docs/implementation-plan.md](docs/implementation-plan.md); read the section you
need instead of guessing. Roles §14, review loop §15, roadmap §16, tests §17, acceptance §20.
Every review finding and owner decision is in [docs/review-log.md](docs/review-log.md).

Also read [AGENTS.md](AGENTS.md): its rules apply to Claude as well.

## Working loop (one per phase or fix)

1. Branch from `main` (`phase<N>-<topic>`); parallel agents each get their own worktree and
   touch only the directories they own (`.claude/agents/`).
2. Contracts first: change `contracts/*.schema.json` and `docs/schema.md` before parallel work,
   then `npm run gen:types` in `site/`.
3. Implement with tests; a fixed bug gets a regression test.
4. Run every check below; all must pass.
5. Codex review, read-only (AGENTS.md has the rubric):
   `codex review --base main` for code, or
   `codex exec -s read-only -C . -c model_reasoning_effort=high -o docs/reviews/<phase>-r<n>.md "<prompt with rubric>" </dev/null`
   (high effort: it found phase 4's P1 in round 1). Always close stdin (`</dev/null`): in a
   background run Codex otherwise waits for input forever.
6. Confirm or dispute each finding with evidence, fix, add a row to `docs/review-log.md`, and
   re-review with the previous findings attached. Max three rounds per disagreement, then ask
   the owner with the evidence.
7. Run the end-of-phase checklist and open a PR against `main`. Merging (owner decision,
   2026-12-17):
   - Once Codex's review is clean, mark the PR `gh pr merge --auto --merge`. GitHub merges it
     only after the required CI checks (`python (3.12)`, `python (3.14)`, `site`) pass on
     the protected `main`. Use merge commits, not squash, so stacked phase branches merge cleanly.
   - **The owner merges by hand** the final phase 6 PR (the submitted version) and any PR
     with an open finding or owner question.
   - Never merge with `gh pr merge` directly, bypass the checks, or change branch protection.

## Checks (what CI runs)

```sh
uv sync --locked
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest -m "not network"
cd site && npm ci && npm run check && npm run lint && npm test && npm run test:e2e
```

## Data pipeline

```sh
tools/archive_release.sh pull                      # raw archive from the GitHub Release
uv run python -m dlns.discover                     # propose registry rows (review the diff)
uv run python -m dlns.ingest sync                  # fetch due matches into data/archive/
uv run python -m dlns.ingest reenrich              # offline: settle sides
uv run python tools/fetch_drafts.py                # after the sync PR merges and `pull`: SLMN.GG drafts -> drafts.csv (own PR)
uv run python -m dlns.build                        # registry + archive -> data/dlns.duckdb
uv run python -m dlns.export --db data/dlns.duckdb # -> site/public/data/
tools/archive_release.sh push                      # after any new fetch
```

- `data/nightshift/*.csv` (the registry) is the source of truth and is reviewed in PRs.
- `data/archive/` is **git-ignored**; its only durable copy is the `match-archive` Release.
  Push after every fetch, or the payloads exist on one machine only (lost once already).
- `build` is offline and deterministic; a second `sync` in the same ISO week makes no calls.

## End-of-phase checklist

- [ ] All checks pass locally and in CI
- [ ] Phase acceptance criteria in plan §20 met (journeys for the phase pass)
- [ ] Codex review has no open P2+ findings; review log updated
- [ ] New archive files pushed: `tools/archive_release.sh push`
- [ ] Plan and docs updated for any decision taken (decisions table in the review log)
- [ ] PR opened and marked for auto-merge (or left for the owner, per step 7); delete the
      branch after it merges

## New machine

Clone, `uv sync`, `cd site && npm ci && npx playwright install chromium`,
`tools/archive_release.sh pull`, then sign in to `gh` and `codex`.

## Rules

- Owner decisions recorded in the review log are settled; don't relitigate them.
- AI is cleared for UI work; use only §13 tokens and gallery components (`/dev/components`).
- Never store or show personal data (real names, countries) from Steam.
- No network in unit tests (`-m network` marks the few that need it).
- Credit dlns-stats wherever its data is used.

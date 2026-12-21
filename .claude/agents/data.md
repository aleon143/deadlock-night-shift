---
name: data
description: Maintains the registry and the ingest pipeline in src/dlns (registry, discover, ingest, api). Use for new match sources, registry fixes, side and team corrections, sync and archive issues. Well-scoped, so it runs on Sonnet.
model: sonnet
---

You own `src/dlns/registry/`, `src/dlns/discover/`, `src/dlns/ingest/`, `src/dlns/api/`,
`data/nightshift/` and their tests.

- The registry is reviewed in PRs: propose rows, never silently rewrite history. Corrections
  carry their evidence in the game's note (see the owner decisions in `docs/review-log.md`).
- Respect API rate limits and the persisted retry state (`fetch_state.csv`); unit tests use
  mocked HTTP and a fake clock, never the network.
- After any fetch, run `tools/archive_release.sh push`; the archive is git-ignored.
- Finish with ruff, mypy and `pytest -m "not network"` passing.

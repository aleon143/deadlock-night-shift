# key-moment-players review, round 1

Independent Claude review (Codex was out of usage; owner decision 2026-12-21). Condensed from the
reviewer's report. Reviewed commit: `13f0808` against `origin/main`.

- P3: "60 to 100 %" has one exception (121 % in one of 1,164 team games). Docs corrected since.
- P3: the toy match has no kills in its moment, so one export assertion could not fail. Removed
  since; `tests/winprob/test_credit.py` covers kills.

Verified with an own script on the raw payloads: all 1,600 moments of the 582 matches (players,
heroes, kills, assists, souls, order, stretch boundaries), 0 mismatches. Contract, example, types
and fixtures in step. Cards at 320 to 1280 px without overflow; axe clean.

Not verified: a non-root base path (read only), the full Playwright suite (left to CI).

No medium-or-higher priority issues found.

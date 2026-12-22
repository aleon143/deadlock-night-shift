# Recent form review, round 1 (independent Claude agent)

Commit c1abc86 against `origin/main`. All 174 form rows on the 50 team pages of a full build match an
independent calculation from the team payloads. Series pages read correctly without the section.

## Findings

- **P3** `site/e2e/results-colour.spec.ts:116`: the phone test asserts a fixture-only score.
- **P3** `site/tests/series-roster.test.ts:101`: test title still mentions form.

Both fixed afterwards. Noted, not a finding: the five rows are also the first cards of the team page's
Series section, which follows from the owner's request.

No medium-or-higher priority issues found.

# comebacks review, round 2

## Earlier findings

- **resolved**: Comeback chances disagree with the match page because rounding skips export precision
  amber_percent now rounds to the shared export precision before calculating whole percentages. All 500 eligible matches and 46 team summaries agreed with the exported chart probabilities, including the three previously mismatched matches.
- **resolved**: Filtered records describe wins without a deficit as comebacks and throws
  The column now reads “Winner · loser” and comebackLabels uses neutral wording below 75%. The Week 3 fixture confirms match 39915107 displays “won” and “lost” at 50%.
- **resolved**: Team pages label below-threshold results as the biggest comeback or throw
  extremeLines now selects labels using the qualifying counts. Hydra Nation’s 44% win and Buff Enjoyers’ 68% loss receive neutral labels while retaining their match and opponent links.
- **resolved**: The Won from bar visualizes the opposite team's percentage
  The comeback column omits the bar configuration, which prevents DataTable from rendering a magnitude bar. The Playwright regression assertion checks that the record table contains no bars.
- **resolved**: Missing win probabilities can produce false No win yet or No loss yet messages
  Reproduced the mixed-coverage toy database case. AUSKR and Team Focus now receive “No win with a win probability” and “No loss with a win probability” respectively.

No medium-or-higher priority issues found.

**Verification:** Reviewed the pinned fixes diff, passed seven pytest tests, three additional in-memory export checks and 25 Vitest tests using a cache-free configuration, and rebuilt all 548 archived matches in memory. Browser and axe tests were not run in the read-only sandbox.

Reviewed commit: `0387e1da8ffd6ca667a7c04cb47cbb1b47d69f2b` against `origin/main` (merge base `6478e8456ba5ea08a547973b71f193998dfefa1c`)

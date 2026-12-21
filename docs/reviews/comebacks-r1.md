# comebacks review, round 1

## Findings

### F1. P1: Comeback chances disagree with the match page because rounding skips export precision

`src/dlns/export/comebacks.py:31`

The comeback calculation rounds raw model probabilities directly to whole percentages. The match page first receives probabilities rounded to four decimal places, then rounds to whole percentages. This produces different record and team-page values and can change threshold classification.

**Evidence:** Recomputed all 500 eligible matches from the archive. Three disagree: 91760634, 96316159 and 117083573. In 117083573, Amber's raw peak of 0.7949535196096218 becomes 0.795 in the match payload, so New Legacy won from 20% on the match page but its team page reports 21%.

**Smallest fix:** Apply the same four-decimal rounding as winprob._point before calculating Amber's whole percentage, then derive Sapphire by subtraction. Share the precision constant and add a regression test using the observed boundary.

### F2. P2: Filtered records describe wins without a deficit as comebacks and throws

`site/src/components/LeaderboardsExplorer.svelte:194`

Every ranked match receives the labels “came back” and “threw”, including matches where the winner never fell below 50% and the loser never led. Keeping every eligible match in the ranking is consistent with the design, but these labels make false claims about those matches.

**Evidence:** Recomputing the fixture for event ns-week-03 includes match 39915107 with value 50. Abrahams starts at 50% and stays above 65% at every subsequent snapshot, yet the table says Abrahams came back and Lotos threw. The archive contains 166 eligible matches with a rounded winner minimum of 50%.

**Smallest fix:** Use neutral winner and loser labels when the record value is 50, and make the column heading accommodate those rows. Add a filtered-record regression test.

### F3. P2: Team pages label below-threshold results as the biggest comeback or throw

`site/src/pages/team/[id].astro:49`

The page defines comebacks and throws using 25% and 75%, but labels any win from below 50% or loss from above 50% as the biggest qualifying result. Teams can consequently have zero comebacks or throws alongside a named example of one.

**Evidence:** The Hydra Nation fixture shows zero comebacks alongside “Biggest comeback: Won from 44%”. Buff Enjoyers shows zero throws alongside “Biggest throw: Lost from 68%”. The full export has eight teams with this comeback contradiction and fourteen with the throw contradiction.

**Smallest fix:** Keep the exported extrema and links, but use neutral labels such as “Lowest chance in a win” and “Highest chance in a loss” when the corresponding count is zero. Test both cases.

### F4. P2: The Won from bar visualizes the opposite team's percentage

`site/src/components/LeaderboardsExplorer.svelte:186`

The displayed value is the winner's lowest chance, while the magnitude bar reads the loser's highest chance from the numeric sort value. This reverses the relationship between the number and its bar.

**Evidence:** The fixture leader displays 2% with a full-width bar because its stored value is 98. A 40% win displays a shorter bar of 60/98. DataTable computes bar widths from cellNumber(cell), which reads the numeric sort field.

**Smallest fix:** Remove the magnitude bar for the comeback column, or calculate its width from the displayed winner percentage using a consistent unfiltered scale. Add a regression assertion for the displayed value and bar.

### F5. P2: Missing win probabilities can produce false No win yet or No loss yet messages

`site/src/pages/team/[id].astro:51`

A null biggest result means no win or loss with a recorded probability. The fallback wording treats it as no win or loss in the team's entire record, even when the missing result is known.

**Evidence:** In the in-memory toy database, changing the winner of M2, which has no probability series, gives both teams a 1–1 record. AUSKR then has biggest_comeback=null and Team Focus has biggest_throw=null, causing the page to say “No win yet” and “No loss yet” respectively.

**Smallest fix:** Qualify the fallback messages as “No win with win probability data” and “No loss with win probability data”, or distinguish missing coverage using the team's actual record. Add a mixed-coverage regression test.

**Verification:** Reviewed the pinned diff, ran 131 passing pytest checks and three additional in-memory export checks, validated all 188 indexed fixtures and generated TypeScript parity, and exercised default and filtered record recomputation. Rebuilt all 548 archived matches in memory and checked the 500 eligible matches against exported chart probabilities. Browser and axe tests were not run in the read-only sandbox.

Reviewed commit: `30e8a5bafaf0ce5da34b281850210ee11d1ee350` against `origin/main` (merge base `6478e8456ba5ea08a547973b71f193998dfefa1c`)

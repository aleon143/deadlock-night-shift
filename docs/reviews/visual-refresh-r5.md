**P2 — `site/e2e/visual-refresh-layout.spec.ts:88` — The ranked sample misses the longest rendered headers.** `series_id` and `game_key` contribute to the score but neither appears as visible header text. The displayed patch label is omitted (`site/src/pages/match/[id].astro:133–136`).

On the full export, match `85800473` scores 129, with 85 points from invisible keys. The sample excludes `42502377`, whose 37-character title is the longest in the export, and `53102141`, whose patch label alone is 47 characters. The longest sampled title has only 28 characters.

**Smallest fix:** Rank by displayed title and metadata strings, including the patch label, excluding internal keys. Retain the five-match limit and pinned `40943703` regression case.
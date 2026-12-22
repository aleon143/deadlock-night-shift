# data-refresh-w69 review, round 2

Independent Claude review (Codex was out of usage; owner decision 2026-12-21). Condensed from the
reviewer's report. Reviewed commit: `b087fe3` against `origin/main` (`dc7dfd5`).

## Earlier findings

- F1 (site fixture): resolved. Regenerating it gives byte-identical files.
- F2 (credits and claims): partial. The cross-check claim is scoped; the new credit text is wrong (N1).

## Findings

### N1. P2: The new credit says dlns-stats does not list the APAC shifts, but it does

`README.md:219`, `README.md:247`, `site/src/pages/data/index.astro:121`, `site/e2e/bans.spec.ts:111`

**Evidence:** the dlns-stats homepage lists 144525386, 148439288, 148454807, 148469221 and
152306952, all added here. Week 69 is absent; the week pages carry no APAC games.

**Smallest fix:** say what this site takes from SLMN.GG, with no claim about dlns-stats' coverage.

### N2. P3: "picks agree with the sides of all 34" is not exact

`docs/review-log.md`: 150631450 matches 11 of 12 picks (SLMN.GG lists Paradox twice). Its sides are
still right.

## Verified

Own scripts, a fresh SLMN.GG read and the archived payloads: all 34 games (id, event, number,
stage, format, teams, sides, record id), 33 recorded winners, 20 series scores, the four new teams
(not renames), `drafts.csv` (byte-identical rebuild), the only three existing rows changed (all on
purpose), start dates, the patch flag, privacy of `steam_names.json`, doc numbers, and the release
archive (582 payloads).

Not verified: Vitest and Playwright (left to CI), the patch's build id, individual Steam names.

Findings: 1 at P2 or higher.

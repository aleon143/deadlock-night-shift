### P2 — The audit cannot establish that every input was observable at its snapshot

**`docs/winprob.md:28–30`**

The audit reproduces all 4,262 snapshots across 548 matches, but it assumes Mid Boss claims are observable ten seconds after the kill. It cannot verify that assumption.

**Evidence:** `a3.py:29` retains the eventual claimant whenever `destroyed_time_s + 10 <= t`. The research card (`docs/model.md:334–335`) explicitly says the API lacks claim timestamps. I found six snapshots exactly ten seconds after a kill. In match 92921624 at 1,200 seconds, including the claimant changes Amber’s probability from 18.8% to 17.9%.

**Smallest fix:** State that truncating the archived events reproduced every input under the ten-second credit convention, and disclose that actual claim times are unknown.

### P2 — The date-overlap explanation rules out leakage too broadly

**`docs/winprob.md:40–42`**

Disjoint match IDs and the absence of identity or patch features establish that test outcomes are not directly reused. They cannot exclude temporal leakage through relationships learned from later game versions.

**Evidence:** Three Night Shift test matches precede the entire ranked training dataset. The ranked fit includes 1,715 matches on patch `2026-10-30-6826`, which postdates 55 Night Shift test matches. Research report §4 explicitly acknowledges exposure to later game versions.

**Smallest fix:** Replace “so this is not leakage” with “so there is no direct reuse of test outcomes, but the fitted model has seen later game versions.” Keep the forward-in-time caveat.
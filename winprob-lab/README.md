# winprob-lab

Research lab for the next win-probability model of the Night Shift dashboard. Self-contained
uv project; nothing here is imported by `src/dlns` or the site.

**Result (2026-12-26): no candidate beats v5 by the margin fixed in advance; v5 stays.**
Plan, rule, results, limits and reproduction commands:
[../docs/research/winprob-next.md](../docs/research/winprob-next.md).

| Path | What |
|---|---|
| `src/winprob_lab/download.py`, `client.py` | polite, resumable download of ranked games with an identity-free allowlist (adapted from the live-intelligence research project, commit `fd292eed`) |
| `features.py`, `dataset.py` | leakage-safe inputs for both payload shapes; snapshot datasets |
| `model.py`, `evaluate.py` | the symmetric logistic family, metrics, paired bootstrap, walk-forward |
| `run_dev.py`, `run_fresh.py`, `report.py` | the plan's steps 2 to 5, the fresh test, chart-level effects |
| `scorer.py` | plain-Python reference scorer for `models/*.json` |
| `models/C1.json`, `C2.json`, `C3.json` | fitted coefficients of the three candidates (none shipped) |
| `results/*.json` | every number in the write-up |

Match data comes from deadlock-api; the Night Shift match list builds on dlns-stats.

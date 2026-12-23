# Model-features agent report (2026-12-19, branch `research/li-features`)

Every number comes from `python -m dlns_live.ml.ablation` (validation, written to
[reports/model-eval-ablation.md](../reports/model-eval-ablation.md)) or `scripts/ml_report.py
--name v3 --context elo_diff` ([reports/model-eval.md](../reports/model-eval.md) §3b). Features
were chosen on the DLNS **validation** split (105 matches); test (102 matches) was read once
afterwards and is exploratory (it had already been seen under three earlier designs). Paired
differences are candidate minus v2 recipe, 95 % match-level bootstrap intervals; label source
`api` throughout. DLNS match data originates from the dlns-stats community project.

## Per item

| # | item | implemented | validation effect (tier 2 log loss) | adopted |
|---|---|---|---|---|
| 1 | team strength (Elo, K 64, 90-day decay, tuned on train) | yes, history in bundle | -0.0153 [-0.0410, +0.0117]; AUC +0.0119 [-0.0114, +0.0357]; minutes 3-9 -0.0247 [-0.0626, +0.0110] | **yes** (mean val log loss 0.4693 vs 0.4848; intervals include 0) |
| 2a | draft: league hero win rates before the match | yes | +0.0007 [-0.0007, +0.0020] | no |
| 2b | draft: Eternus ranked hero priors + late-scaling proxy | yes (code + 3 API calls) | not evaluable: API Eternus hero data starts late Aug 2026; 0 train / 0 val matches covered | no |
| 3 | side prior (amber intercept) | yes | +0.0129 [+0.0013, +0.0230] (worse) | no |
| 4 | `souls_top_share`, `souls_spread` | yes | -0.0000 [-0.0012, +0.0012] (tier 1: +0.0002) | no |
| 5 | `dead_s` | yes | +0.0010 [-0.0013, +0.0036] | no |
| 6 | `rejuv_active` (180 s, deadlock.wiki; no data source for the buff) | yes | +0.0001 [-0.0005, +0.0008]; tier 3 +0.0008 [-0.0001, +0.0019] | no |
| 7 | LightGBM, all §6.2 features | yes | +0.0008 [-0.0025, +0.0042] (v2 inputs: -0.0003) | no |

## v3

`models/v3`, `models/current -> v3`. Tier models identical to v2; a team-strength head replaces
Platt when a known team and `match_start_utc` are supplied. Test (exploratory), tier 2: 0.4953
-> 0.4740, difference -0.0213 [-0.0484, +0.0070]; 3-minute AUC 0.622 -> 0.726.

## Proposed text for contracts §6 (lead's file)

Append to §6.1:

> `models/v3` (2026-12-19) uses `amber_team`, `sapphire_team` (registry `team_id`; an id not
> in `teams.csv` is ignored) and `match_start_utc`. Hero and ban keys are accepted and ignored.
> `Prediction.used_context` is a tuple of the keys that changed the result (empty when the
> context was missing or unusable; the prediction is then exactly the context-free one).

Append to §6.2:

> Tiering (decided 2026-12-19, `models/v3`): none of the four features is used by a shipped
> tier. Each was added to the tier models and scored on DLNS validation
> (`docs/reports/model-eval-ablation.md`); none lowered log loss. They stay optional: a bundle
> whose tier uses them falls back to the next lower tier when any is None. Definitions:
> `souls_spread` is the population standard deviation; `dead_s` counts each player once, with
> the latest respawn end; `rejuv_active` is 1 on `[kill + 10 s, kill + 190 s)` for the claiming
> side (buff 180 s per deadlock.wiki/Rejuvenator; early expiry when credits run out is not
> modelled).

## Left undone

- Ranked draft priors cannot be validated until DLNS games after Sep 2026 accumulate in a
  future validation window.
- Ratings are frozen at the last training game (2026-12-11); live use after new league
  games needs a retrain.
- The Rejuvenator duration is from a community wiki, not verified against data.

# Model evaluation

Generated 2026-12-19T18:52:10+00:00 by `uv run python scripts/ml_report.py --name v4 --context 'elo_diff'` (seed 7). Every number below was computed by that command; intervals are 95 % percentile bootstraps that resample whole matches (1000 resamples). DLNS match data originates from the dlns-stats community project.

## 1. Data and splits

| dataset | part | matches | snapshot rows | first start (UTC) | last start (UTC) | amber win rate |
|---|---|---|---|---|---|---|
| DLNS pro (series-grouped) | train | 341 | 2572 | 2025-08-13 20:22 | 2026-06-11 01:47 | 0.560 |
| DLNS pro (series-grouped) | val | 105 | 873 | 2026-06-17 20:28 | 2026-09-16 23:10 | 0.419 |
| DLNS pro (series-grouped) | test | 102 | 817 | 2026-09-17 00:19 | 2026-12-11 11:45 | 0.500 |
| High rank: Eternus ranked | train | 13664 | 106422 | 2026-09-21 00:05 | 2026-11-03 12:06 | 0.512 |
| High rank: Eternus ranked | val | 2928 | 22841 | 2026-11-03 12:07 | 2026-12-05 04:04 | 0.515 |
| High rank: Eternus ranked | test | 2929 | 22455 | 2026-12-05 04:09 | 2026-12-18 23:57 | 0.513 |

- DLNS: 548 matches in 292 series; split 60/20/20 by series in time order; 0 series straddling a cut were purged.
- High rank: 20003 eligible Eternus matches downloaded; 482 (2.4%) with a leaver are dropped from training and evaluation (5v6 is not the professional setting), leaving 19521; split 70/15/15 by match in time order.
- Splits are verified by `assert_no_leakage` (no shared match or series, strictly increasing start times). No test game is used to fit, tune or calibrate any model. The test results were, however, seen before later design decisions (section 3), so they are **exploratory**, not a blind estimate.
- Every row carries `label_source = api` (contract §5); a metric that would mix label sources raises an error.
- A snapshot row exists at 3, 6, 9, 12, 15, 20, 25, 30, ... minutes (the API's stats samples); the end-of-match sample is never used.

## 2. Professional games: DLNS test split

The most recent 20 % of DLNS series, never used to fit, tune or calibrate. It is the closest thing to the broadcast setting, but it is **exploratory**: design decisions were taken after these numbers had been seen (section 3). The set is small: read the intervals, not the third decimal.

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| baseline: constant 50 % | 102 | 817 | 0.6931 [0.6931, 0.6931] | 0.2500 [0.2500, 0.2500] | 0.0018 [0.0012, 0.1125] | 0.5000 [0.5000, 0.5000] | 0.5018 [0.4017, 0.6012] |
| baseline: logistic(time, soul diff), DLNS train | 102 | 817 | 0.5093 [0.4688, 0.5538] | 0.1723 [0.1556, 0.1901] | 0.0780 [0.0545, 0.1233] | 0.8322 [0.7846, 0.8761] | 0.7319 [0.6873, 0.7751] |
| baseline: logistic(time, soul diff), ranked train | 102 | 817 | 0.5146 [0.4810, 0.5514] | 0.1739 [0.1598, 0.1891] | 0.0736 [0.0557, 0.1261] | 0.8324 [0.7843, 0.8753] | 0.7503 [0.6990, 0.7965] |
| dlns, tier 1 (logistic) | 102 | 817 | 0.4978 [0.4460, 0.5579] | 0.1657 [0.1440, 0.1904] | 0.0393 [0.0360, 0.1039] | 0.8366 [0.7852, 0.8818] | 0.7564 [0.7035, 0.8041] |
| dlns, tier 2 (logistic) | 102 | 817 | 0.5058 [0.4494, 0.5682] | 0.1686 [0.1450, 0.1928] | 0.0403 [0.0372, 0.1057] | 0.8298 [0.7775, 0.8770] | 0.7417 [0.6887, 0.7893] |
| dlns, tier 3 (logistic) | 102 | 817 | 0.5068 [0.4522, 0.5670] | 0.1701 [0.1481, 0.1948] | 0.0305 [0.0304, 0.1020] | 0.8263 [0.7754, 0.8711] | 0.7356 [0.6828, 0.7841] |
| highrank, tier 1 (logistic) | 102 | 817 | 0.5076 [0.4705, 0.5494] | 0.1695 [0.1533, 0.1871] | 0.0703 [0.0471, 0.1203] | 0.8379 [0.7893, 0.8817] | 0.7552 [0.7047, 0.8032] |
| highrank, tier 2 (logistic) | 102 | 817 | 0.5098 [0.4735, 0.5497] | 0.1704 [0.1545, 0.1875] | 0.0703 [0.0476, 0.1198] | 0.8360 [0.7881, 0.8796] | 0.7540 [0.7033, 0.8005] |
| highrank, tier 3 (logistic) | 102 | 817 | 0.5066 [0.4696, 0.5462] | 0.1692 [0.1537, 0.1864] | 0.0712 [0.0467, 0.1177] | 0.8385 [0.7911, 0.8815] | 0.7589 [0.7101, 0.8040] |
| highrank-dlnscal, tier 1 (logistic) | 102 | 817 | 0.4932 [0.4433, 0.5505] | 0.1652 [0.1450, 0.1880] | 0.0417 [0.0381, 0.1033] | 0.8379 [0.7893, 0.8817] | 0.7564 [0.7035, 0.8041] |
| highrank-dlnscal, tier 2 (logistic) | 102 | 817 | 0.4953 [0.4437, 0.5526] | 0.1659 [0.1455, 0.1887] | 0.0406 [0.0338, 0.0999] | 0.8360 [0.7881, 0.8796] | 0.7564 [0.7062, 0.8040] |
| highrank-dlnscal, tier 3 (logistic) | 102 | 817 | 0.4936 [0.4394, 0.5560] | 0.1645 [0.1437, 0.1880] | 0.0347 [0.0297, 0.0962] | 0.8385 [0.7911, 0.8815] | 0.7576 [0.7084, 0.8036] |
| mixed, tier 1 (logistic) | 102 | 817 | 0.4961 [0.4455, 0.5537] | 0.1654 [0.1449, 0.1893] | 0.0423 [0.0381, 0.1059] | 0.8378 [0.7876, 0.8828] | 0.7515 [0.6968, 0.8002] |
| mixed, tier 2 (logistic) | 102 | 817 | 0.4975 [0.4445, 0.5587] | 0.1659 [0.1446, 0.1895] | 0.0373 [0.0356, 0.1032] | 0.8362 [0.7861, 0.8816] | 0.7515 [0.6993, 0.7990] |
| mixed, tier 3 (logistic) | 102 | 817 | 0.4951 [0.4445, 0.5545] | 0.1656 [0.1451, 0.1893] | 0.0327 [0.0318, 0.0986] | 0.8358 [0.7873, 0.8780] | 0.7466 [0.6962, 0.7924] |

Recipes: `dlns` = DLNS only: fitted on 206 matches (first 70 % of DLNS train), calibrated on 135 (last 30 %); `highrank` = ranked only: fitted on 13664 Eternus matches, calibrated on 2928; zero pro games seen; `highrank-dlnscal` = fitted on 13664 Eternus matches, Platt recalibrated on 341 DLNS train matches; `mixed` = fitted on 13664 Eternus + 206 DLNS matches (50 % weight each), calibrated on 135 DLNS matches.

![Log loss by recipe on the DLNS test split](dlns-test-recipes.png)

## 3. Model selection (DLNS validation split only)

| recipe | tier 1 | tier 2 | tier 3 | mean |  |
|---|---|---|---|---|---|
| dlns | 0.4971 | 0.4988 | 0.4966 | 0.4975 |  |
| highrank | 0.5090 | 0.5098 | 0.5015 | 0.5068 |  |
| highrank-dlnscal | 0.4877 | 0.4878 | 0.4790 | 0.4848 | **selected** |
| mixed | 0.4925 | 0.4915 | 0.4858 | 0.4899 |  |

The production recipe is the one with the lowest mean log loss over tiers 1-3 on the DLNS validation split: **`highrank-dlnscal`**. No recipe fits, tunes or calibrates on that split (the DLNS-based recipes calibrate on the last 30 % of DLNS train). This automated choice does not read the test split; the design around it was changed after test numbers had been seen, as described next.

History, for transparency: a first run of this report (commit `c31d40e`) let `dlns` and `mixed` calibrate on the DLNS validation split and then selected on that same split. It picked `mixed` (validation mean 0.4717), which was the worst recipe on the DLNS test split at tier 3 (0.5271 [0.4504, 0.6171]): the selection was biased towards recipes calibrated on the selection data, and Platt scaling on 105 matches was noisy. The design above replaced it. That change was made after seeing test numbers, so treat the test table as a comparison of all four recipes, not as a clean estimate for a model chosen blind. A third revision followed a code review (Codex r1): the logistic time weights were made non-negative and capped at 40 minutes because the earlier quadratic form reversed the effect of a soul lead in very long games, and a mid-boss claim is now credited 10 s after the kill. The test split has therefore been looked at under three designs.

Model family per tier (log loss on the recipe's selection split):

| recipe | tier | logistic | LightGBM | chosen |
|---|---|---|---|---|
| dlns | 1 | 0.4971 | 0.5043 | logistic |
| dlns | 2 | 0.4988 | 0.5017 | logistic |
| dlns | 3 | 0.4966 | 0.5050 | logistic |
| highrank | 1 | 0.5817 | 0.5819 | logistic |
| highrank | 2 | 0.5804 | 0.5806 | logistic |
| highrank | 3 | 0.5729 | 0.5727 | logistic |
| highrank-dlnscal | 1 | 0.4877 | 0.4882 | logistic |
| highrank-dlnscal | 2 | 0.4878 | 0.4875 | logistic |
| highrank-dlnscal | 3 | 0.4790 | 0.4787 | logistic |
| mixed | 1 | 0.4925 | 0.4943 | logistic |
| mixed | 2 | 0.4915 | 0.4923 | logistic |
| mixed | 3 | 0.4858 | 0.4844 | logistic |

Paired difference in log loss on the DLNS test split (negative = selected is better; an interval containing 0 means the data cannot tell the two apart):

| comparison | tier | log loss difference, 95 % interval |
|---|---|---|
| `highrank-dlnscal` minus `dlns` | 1 | -0.0046 [-0.0116, +0.0021] |
| `highrank-dlnscal` minus `dlns` | 3 | -0.0133 [-0.0268, +0.0009] |
| `highrank-dlnscal` minus `highrank` | 1 | -0.0145 [-0.0288, +0.0034] |
| `highrank-dlnscal` minus `highrank` | 3 | -0.0130 [-0.0321, +0.0110] |
| `highrank-dlnscal` minus `mixed` | 1 | -0.0029 [-0.0067, +0.0011] |
| `highrank-dlnscal` minus `mixed` | 3 | -0.0016 [-0.0093, +0.0066] |

## 3b. Pre-game context (team strength) and the v4 decision

Context features in the head: `elo_diff`. Elo per registry team from league results strictly before each match (K = 64.0, ratings decay towards the mean with a half-life of 90.0 days; both tuned on DLNS training-period games by Elo's own pre-game log loss). The head `a * z + (c_early * (1 - v) + c_late * v) * elo_diff` replaces Platt scaling when the context is known and is fitted on DLNS train (L2 strength by grouped cross-validation inside DLNS train). Without context the prediction is exactly the Platt one. The full ablation study (draft, side prior, §6.2 state features, LightGBM) is in [model-eval-ablation.md](model-eval-ablation.md).

DLNS **validation** (the decision split), paired by match:

| tier | v2 recipe | with context | difference [95 %] | AUC difference [95 %] |
|---|---|---|---|---|
| 1 | 0.4877 | 0.4727 | -0.0150 [-0.0452, +0.0180] | +0.0109 [-0.0166, +0.0386] |
| 2 | 0.4878 | 0.4725 | -0.0153 [-0.0454, +0.0173] | +0.0113 [-0.0161, +0.0382] |
| 3 | 0.4790 | 0.4621 | -0.0169 [-0.0455, +0.0126] | +0.0132 [-0.0109, +0.0383] |

Mean validation log loss over tiers 1-3: v2 recipe 0.4848, with context 0.4691. Rule fixed before the test split was read: the new model becomes `models/current` only if this mean is lower. Decision: **adopted**. Every interval above includes zero: the gain is a point estimate on 105 matches, not an established improvement.

DLNS test, read once after the decision above (exploratory, see section 3):

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| v2 recipe, tier 1 | 102 | 817 | 0.4932 [0.4433, 0.5505] | 0.1652 [0.1450, 0.1880] | 0.0417 [0.0381, 0.1033] | 0.8379 [0.7893, 0.8817] | 0.7564 [0.7035, 0.8041] |
| with context, tier 1 | 102 | 817 | 0.4720 [0.4079, 0.5455] | 0.1556 [0.1301, 0.1833] | 0.0504 [0.0441, 0.1115] | 0.8543 [0.8018, 0.9020] | 0.7699 [0.7141, 0.8216] |
| v2 recipe, tier 2 | 102 | 817 | 0.4953 [0.4437, 0.5526] | 0.1659 [0.1455, 0.1887] | 0.0406 [0.0338, 0.0999] | 0.8360 [0.7881, 0.8796] | 0.7564 [0.7062, 0.8040] |
| with context, tier 2 | 102 | 817 | 0.4738 [0.4099, 0.5480] | 0.1563 [0.1316, 0.1838] | 0.0436 [0.0408, 0.1074] | 0.8525 [0.8005, 0.9002] | 0.7674 [0.7128, 0.8193] |
| v2 recipe, tier 3 | 102 | 817 | 0.4936 [0.4394, 0.5560] | 0.1645 [0.1437, 0.1880] | 0.0347 [0.0297, 0.0962] | 0.8385 [0.7911, 0.8815] | 0.7576 [0.7084, 0.8036] |
| with context, tier 3 | 102 | 817 | 0.4710 [0.4067, 0.5476] | 0.1547 [0.1307, 0.1822] | 0.0408 [0.0397, 0.1024] | 0.8556 [0.8047, 0.9001] | 0.7711 [0.7202, 0.8198] |

| tier | test log loss difference [95 %] | test AUC difference [95 %] |
|---|---|---|
| 1 | -0.0212 [-0.0537, +0.0128] | +0.0164 [-0.0119, +0.0435] |
| 2 | -0.0216 [-0.0539, +0.0126] | +0.0165 [-0.0112, +0.0426] |
| 3 | -0.0225 [-0.0527, +0.0094] | +0.0170 [-0.0079, +0.0399] |

First 15 minutes, tier 2 (the live tier), without / with context:

| split | minute | rows | log loss | log loss ctx | AUC | AUC ctx | ECE | ECE ctx |
|---|---|---|---|---|---|---|---|---|
| val | 3 | 105 | 0.6867 | 0.6591 | 0.568 | 0.643 | 0.082 | 0.080 |
| val | 6 | 105 | 0.6331 | 0.6160 | 0.673 | 0.711 | 0.061 | 0.079 |
| val | 9 | 105 | 0.5750 | 0.5433 | 0.766 | 0.806 | 0.166 | 0.126 |
| val | 12 | 105 | 0.5473 | 0.5243 | 0.802 | 0.816 | 0.093 | 0.103 |
| val | 15 | 105 | 0.5378 | 0.5194 | 0.815 | 0.819 | 0.101 | 0.096 |
| test | 3 | 102 | 0.6654 | 0.6129 | 0.622 | 0.727 | 0.071 | 0.087 |
| test | 6 | 102 | 0.6325 | 0.5927 | 0.714 | 0.765 | 0.112 | 0.113 |
| test | 9 | 102 | 0.5781 | 0.5482 | 0.761 | 0.784 | 0.114 | 0.082 |
| test | 12 | 102 | 0.5198 | 0.4976 | 0.823 | 0.837 | 0.113 | 0.109 |
| test | 15 | 101 | 0.5031 | 0.4863 | 0.838 | 0.845 | 0.130 | 0.076 |

## 4. Ranked-to-professional generalization

| evaluation | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| ranked-only model on Eternus test, tier 1 | 2929 | 22455 | 0.5828 [0.5741, 0.5914] | 0.2018 [0.1982, 0.2054] | 0.0121 [0.0086, 0.0235] | 0.7471 [0.7375, 0.7577] | 0.6704 [0.6607, 0.6800] |
| ranked-only model on Eternus test, tier 2 | 2929 | 22455 | 0.5807 [0.5722, 0.5890] | 0.2011 [0.1974, 0.2046] | 0.0128 [0.0095, 0.0238] | 0.7490 [0.7393, 0.7594] | 0.6716 [0.6618, 0.6813] |
| ranked-only model on Eternus test, tier 3 | 2929 | 22455 | 0.5746 [0.5657, 0.5832] | 0.1988 [0.1951, 0.2024] | 0.0116 [0.0087, 0.0225] | 0.7546 [0.7450, 0.7648] | 0.6761 [0.6665, 0.6857] |
| ranked-only model on DLNS test, tier 1 | 102 | 817 | 0.5076 [0.4705, 0.5494] | 0.1695 [0.1533, 0.1871] | 0.0703 [0.0471, 0.1203] | 0.8379 [0.7893, 0.8817] | 0.7552 [0.7047, 0.8032] |
| ranked-only model on DLNS test, tier 2 | 102 | 817 | 0.5098 [0.4735, 0.5497] | 0.1704 [0.1545, 0.1875] | 0.0703 [0.0476, 0.1198] | 0.8360 [0.7881, 0.8796] | 0.7540 [0.7033, 0.8005] |
| ranked-only model on DLNS test, tier 3 | 102 | 817 | 0.5066 [0.4696, 0.5462] | 0.1692 [0.1537, 0.1864] | 0.0712 [0.0467, 0.1177] | 0.8385 [0.7911, 0.8815] | 0.7589 [0.7101, 0.8040] |
| ranked-only model on ALL DLNS games, tier 1 | 548 | 4262 | 0.5109 [0.4916, 0.5304] | 0.1709 [0.1628, 0.1792] | 0.0626 [0.0444, 0.0804] | 0.8338 [0.8117, 0.8545] | 0.7506 [0.7296, 0.7708] |
| ranked-only model on ALL DLNS games, tier 2 | 548 | 4262 | 0.5106 [0.4918, 0.5299] | 0.1708 [0.1628, 0.1791] | 0.0646 [0.0462, 0.0824] | 0.8343 [0.8122, 0.8549] | 0.7511 [0.7310, 0.7710] |
| ranked-only model on ALL DLNS games, tier 3 | 548 | 4262 | 0.5055 [0.4883, 0.5234] | 0.1691 [0.1617, 0.1767] | 0.0673 [0.0490, 0.0849] | 0.8385 [0.8179, 0.8585] | 0.7536 [0.7323, 0.7733] |
| DLNS-only model on Eternus test, tier 1 | 2929 | 22455 | 0.5995 [0.5874, 0.6110] | 0.2076 [0.2028, 0.2121] | 0.0571 [0.0483, 0.0664] | 0.7442 [0.7342, 0.7550] | 0.6710 [0.6613, 0.6809] |
| DLNS-only model on Eternus test, tier 2 | 2929 | 22455 | 0.6031 [0.5888, 0.6164] | 0.2084 [0.2030, 0.2136] | 0.0674 [0.0583, 0.0771] | 0.7459 [0.7349, 0.7576] | 0.6711 [0.6610, 0.6819] |
| DLNS-only model on Eternus test, tier 3 | 2929 | 22455 | 0.6011 [0.5875, 0.6146] | 0.2074 [0.2022, 0.2126] | 0.0660 [0.0573, 0.0757] | 0.7481 [0.7373, 0.7593] | 0.6727 [0.6629, 0.6826] |

The ranked-only model never saw a professional game, so all 548 DLNS games are out of sample for it. Platt slope of the ranked scores when recalibrated on DLNS train (1.0 = already calibrated for pro play; above 1 = ranked-trained scores are under-confident for pro games): tier 1: 1.40, tier 2: 1.44, tier 3: 1.56.

### Strictly chronological variant

Above, the ranked models were fitted on ranked games that are mostly later than the DLNS test games. No label can leak (ranked and private-lobby matches are disjoint), but those models have seen later game versions. Here the cut is the ranked season boundary 2026-11-05 00:00 UTC: ranked models are fitted only on the 14390 Eternus matches before it (last one 2026-11-04 23:59), DLNS recalibration and the DLNS-only model use only DLNS games before it, and the test set is the 43 DLNS matches after it. Small test set, wide intervals.

| model (tested on DLNS games after the cut) | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| strict dlns, tier 1 (logistic) | 43 | 342 | 0.5029 [0.4006, 0.6237] | 0.1650 [0.1267, 0.2088] | 0.0680 [0.0631, 0.1577] | 0.8353 [0.7416, 0.9157] | 0.7719 [0.6971, 0.8406] |
| strict dlns, tier 2 (logistic) | 43 | 342 | 0.5093 [0.4035, 0.6344] | 0.1672 [0.1284, 0.2117] | 0.0517 [0.0486, 0.1520] | 0.8300 [0.7357, 0.9121] | 0.7573 [0.6825, 0.8264] |
| strict dlns, tier 3 (logistic) | 43 | 342 | 0.5113 [0.4131, 0.6223] | 0.1695 [0.1330, 0.2104] | 0.0683 [0.0596, 0.1515] | 0.8286 [0.7416, 0.9067] | 0.7485 [0.6772, 0.8176] |
| strict highrank, tier 1 (logistic) | 43 | 342 | 0.5121 [0.4416, 0.5934] | 0.1703 [0.1411, 0.2027] | 0.0986 [0.0682, 0.1708] | 0.8370 [0.7482, 0.9116] | 0.7836 [0.7122, 0.8512] |
| strict highrank, tier 2 (logistic) | 43 | 342 | 0.5145 [0.4420, 0.5959] | 0.1714 [0.1419, 0.2041] | 0.0943 [0.0701, 0.1699] | 0.8332 [0.7467, 0.9092] | 0.7778 [0.7066, 0.8464] |
| strict highrank, tier 3 (logistic) | 43 | 342 | 0.5101 [0.4411, 0.5906] | 0.1702 [0.1421, 0.2024] | 0.0893 [0.0683, 0.1657] | 0.8367 [0.7523, 0.9118] | 0.7749 [0.7064, 0.8426] |
| strict highrank-dlnscal, tier 1 (logistic) | 43 | 342 | 0.5021 [0.4077, 0.6129] | 0.1657 [0.1306, 0.2060] | 0.0591 [0.0526, 0.1473] | 0.8370 [0.7482, 0.9116] | 0.7719 [0.6971, 0.8406] |
| strict highrank-dlnscal, tier 2 (logistic) | 43 | 342 | 0.5056 [0.4078, 0.6183] | 0.1672 [0.1315, 0.2070] | 0.0593 [0.0524, 0.1497] | 0.8332 [0.7467, 0.9092] | 0.7690 [0.6994, 0.8383] |
| strict highrank-dlnscal, tier 3 (logistic) | 43 | 342 | 0.5012 [0.4018, 0.6190] | 0.1652 [0.1292, 0.2071] | 0.0656 [0.0541, 0.1464] | 0.8367 [0.7523, 0.9118] | 0.7749 [0.7037, 0.8423] |
| strict mixed, tier 1 (logistic) | 43 | 342 | 0.5070 [0.4037, 0.6313] | 0.1664 [0.1266, 0.2117] | 0.0776 [0.0617, 0.1667] | 0.8356 [0.7450, 0.9137] | 0.7719 [0.6863, 0.8479] |
| strict mixed, tier 2 (logistic) | 43 | 342 | 0.5097 [0.4027, 0.6361] | 0.1676 [0.1273, 0.2132] | 0.0711 [0.0581, 0.1669] | 0.8330 [0.7443, 0.9122] | 0.7632 [0.6772, 0.8376] |
| strict mixed, tier 3 (logistic) | 43 | 342 | 0.5079 [0.4014, 0.6315] | 0.1675 [0.1286, 0.2118] | 0.0796 [0.0571, 0.1686] | 0.8357 [0.7506, 0.9104] | 0.7485 [0.6637, 0.8280] |

## 5. High-rank games: Eternus test split

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| baseline: constant 50 % | 2929 | 22455 | 0.6931 [0.6931, 0.6931] | 0.2500 [0.2500, 0.2500] | 0.0092 [0.0006, 0.0276] | 0.5000 [0.5000, 0.5000] | 0.4908 [0.4724, 0.5091] |
| baseline: logistic(time, soul diff), ranked train | 2929 | 22455 | 0.5858 [0.5774, 0.5941] | 0.2027 [0.1993, 0.2060] | 0.0184 [0.0135, 0.0261] | 0.7456 [0.7361, 0.7557] | 0.6721 [0.6624, 0.6812] |
| highrank, tier 1 | 2929 | 22455 | 0.5828 [0.5741, 0.5914] | 0.2018 [0.1982, 0.2054] | 0.0121 [0.0086, 0.0235] | 0.7471 [0.7375, 0.7577] | 0.6704 [0.6607, 0.6800] |
| highrank, tier 2 | 2929 | 22455 | 0.5807 [0.5722, 0.5890] | 0.2011 [0.1974, 0.2046] | 0.0128 [0.0095, 0.0238] | 0.7490 [0.7393, 0.7594] | 0.6716 [0.6618, 0.6813] |
| highrank, tier 3 | 2929 | 22455 | 0.5746 [0.5657, 0.5832] | 0.1988 [0.1951, 0.2024] | 0.0116 [0.0087, 0.0225] | 0.7546 [0.7450, 0.7648] | 0.6761 [0.6665, 0.6857] |
| mixed, tier 1 | 2929 | 22455 | 0.5955 [0.5833, 0.6071] | 0.2062 [0.2014, 0.2106] | 0.0548 [0.0459, 0.0641] | 0.7462 [0.7365, 0.7569] | 0.6705 [0.6610, 0.6805] |
| mixed, tier 2 | 2929 | 22455 | 0.5951 [0.5829, 0.6071] | 0.2059 [0.2010, 0.2105] | 0.0575 [0.0486, 0.0671] | 0.7483 [0.7381, 0.7592] | 0.6729 [0.6635, 0.6830] |
| mixed, tier 3 | 2929 | 22455 | 0.5939 [0.5812, 0.6067] | 0.2051 [0.2003, 0.2099] | 0.0636 [0.0555, 0.0731] | 0.7525 [0.7423, 0.7629] | 0.6754 [0.6661, 0.6847] |
| highrank-dlnscal, tier 1 | 2929 | 22455 | 0.5951 [0.5832, 0.6067] | 0.2056 [0.2009, 0.2099] | 0.0538 [0.0454, 0.0634] | 0.7471 [0.7375, 0.7577] | 0.6710 [0.6613, 0.6809] |
| highrank-dlnscal, tier 2 | 2929 | 22455 | 0.5947 [0.5825, 0.6065] | 0.2053 [0.2005, 0.2097] | 0.0564 [0.0478, 0.0657] | 0.7490 [0.7393, 0.7594] | 0.6727 [0.6633, 0.6827] |
| highrank-dlnscal, tier 3 | 2929 | 22455 | 0.5956 [0.5822, 0.6087] | 0.2046 [0.1998, 0.2093] | 0.0651 [0.0571, 0.0743] | 0.7546 [0.7450, 0.7648] | 0.6771 [0.6683, 0.6867] |
| dlns, tier 1 | 2929 | 22455 | 0.5995 [0.5874, 0.6110] | 0.2076 [0.2028, 0.2121] | 0.0571 [0.0483, 0.0664] | 0.7442 [0.7342, 0.7550] | 0.6710 [0.6613, 0.6809] |
| dlns, tier 2 | 2929 | 22455 | 0.6031 [0.5888, 0.6164] | 0.2084 [0.2030, 0.2136] | 0.0674 [0.0583, 0.0771] | 0.7459 [0.7349, 0.7576] | 0.6711 [0.6610, 0.6819] |
| dlns, tier 3 | 2929 | 22455 | 0.6011 [0.5875, 0.6146] | 0.2074 [0.2022, 0.2126] | 0.0660 [0.0573, 0.0757] | 0.7481 [0.7373, 0.7593] | 0.6727 [0.6629, 0.6826] |

### Lobby-average Eternus versus all twelve players Eternus

The eligibility criterion is the lobby average (see `docs/data.md`); it admits Ascendant players. 7034 of the 19521 matches have twelve Eternus players (6089 in the training window, 722 in validation, 223 in test). Models trained on each set, same time windows, evaluated on the same test sets:

| model / evaluation | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| trained on lobby-average Eternus, tier 1, on Eternus test | 2929 | 22455 | 0.5828 [0.5741, 0.5914] | 0.2018 [0.1982, 0.2054] | 0.0121 [0.0086, 0.0235] | 0.7471 [0.7375, 0.7577] | 0.6704 [0.6607, 0.6800] |
| trained on lobby-average Eternus, tier 1, on all-12 Eternus test | 223 | 1724 | 0.6011 [0.5700, 0.6339] | 0.2098 [0.1965, 0.2238] | 0.0286 [0.0220, 0.0851] | 0.7255 [0.6853, 0.7645] | 0.6502 [0.6147, 0.6860] |
| trained on all-12 Eternus only, tier 1, on Eternus test | 2929 | 22455 | 0.5829 [0.5751, 0.5908] | 0.2018 [0.1983, 0.2051] | 0.0117 [0.0085, 0.0263] | 0.7471 [0.7375, 0.7577] | 0.6710 [0.6613, 0.6809] |
| trained on all-12 Eternus only, tier 1, on all-12 Eternus test | 223 | 1724 | 0.5988 [0.5698, 0.6296] | 0.2088 [0.1966, 0.2219] | 0.0165 [0.0184, 0.0743] | 0.7255 [0.6853, 0.7645] | 0.6526 [0.6167, 0.6876] |
| trained on lobby-average Eternus, DLNS-recalibrated, tier 1, on DLNS test | 102 | 817 | 0.4932 [0.4433, 0.5505] | 0.1652 [0.1450, 0.1880] | 0.0417 [0.0381, 0.1033] | 0.8379 [0.7893, 0.8817] | 0.7564 [0.7035, 0.8041] |
| trained on all-12 Eternus only, DLNS-recalibrated, tier 1, on DLNS test | 102 | 817 | 0.4933 [0.4440, 0.5499] | 0.1653 [0.1453, 0.1879] | 0.0442 [0.0387, 0.1077] | 0.8377 [0.7896, 0.8814] | 0.7564 [0.7035, 0.8041] |
| trained on lobby-average Eternus, tier 3, on Eternus test | 2929 | 22455 | 0.5746 [0.5657, 0.5832] | 0.1988 [0.1951, 0.2024] | 0.0116 [0.0087, 0.0225] | 0.7546 [0.7450, 0.7648] | 0.6761 [0.6665, 0.6857] |
| trained on lobby-average Eternus, tier 3, on all-12 Eternus test | 223 | 1724 | 0.5952 [0.5648, 0.6291] | 0.2078 [0.1949, 0.2216] | 0.0358 [0.0239, 0.0834] | 0.7295 [0.6898, 0.7669] | 0.6566 [0.6222, 0.6915] |
| trained on all-12 Eternus only, tier 3, on Eternus test | 2929 | 22455 | 0.5750 [0.5668, 0.5830] | 0.1989 [0.1954, 0.2022] | 0.0121 [0.0087, 0.0259] | 0.7544 [0.7449, 0.7644] | 0.6770 [0.6678, 0.6864] |
| trained on all-12 Eternus only, tier 3, on all-12 Eternus test | 223 | 1724 | 0.5943 [0.5656, 0.6262] | 0.2073 [0.1951, 0.2206] | 0.0210 [0.0209, 0.0735] | 0.7288 [0.6897, 0.7668] | 0.6543 [0.6195, 0.6896] |
| trained on lobby-average Eternus, DLNS-recalibrated, tier 3, on DLNS test | 102 | 817 | 0.4936 [0.4394, 0.5560] | 0.1645 [0.1437, 0.1880] | 0.0347 [0.0297, 0.0962] | 0.8385 [0.7911, 0.8815] | 0.7576 [0.7084, 0.8036] |
| trained on all-12 Eternus only, DLNS-recalibrated, tier 3, on DLNS test | 102 | 817 | 0.4926 [0.4396, 0.5539] | 0.1643 [0.1436, 0.1878] | 0.0375 [0.0306, 0.0979] | 0.8386 [0.7919, 0.8807] | 0.7576 [0.7089, 0.8030] |

## 6. Shipped model (`highrank-dlnscal` + context) in depth

Side advantage in its fit data: amber won 0.560 of 341 matches (two-sided p = 0.026); not significant at 0.01, so no side prior is used and the model is exactly antisymmetric: swapping the sides turns p into 1 - p.

| recipe (side-test data) | matches | amber win rate | p value |
|---|---|---|---|
| dlns | 206 | 0.587 | 0.012 |
| highrank | 13664 | 0.512 | 0.007 |
| highrank-dlnscal | 341 | 0.560 | 0.026 |
| mixed | 13870 | 0.513 | 0.003 |

### Calibration

| split | tier | ECE raw | ECE calibrated | log loss raw | log loss calibrated | Platt slope | Platt intercept |
|---|---|---|---|---|---|---|---|
| DLNS test | 1 | 0.0610 | 0.0504 | 0.5034 | 0.4720 | 1.291 | 0.000 |
| DLNS test | 2 | 0.0614 | 0.0436 | 0.5054 | 0.4738 | 1.324 | 0.000 |
| DLNS test | 3 | 0.0594 | 0.0408 | 0.5025 | 0.4710 | 1.431 | 0.000 |
| Eternus test | 1 | 0.0211 | 0.0538 | 0.5839 | 0.5951 | 1.291 | 0.000 |
| Eternus test | 2 | 0.0210 | 0.0564 | 0.5818 | 0.5947 | 1.324 | 0.000 |
| Eternus test | 3 | 0.0235 | 0.0651 | 0.5758 | 0.5956 | 1.431 | 0.000 |

![Reliability curve](reliability.png)

Reliability table, DLNS test (102 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 113 | 0.037 | 0.088 |
| 0.1-0.2 | 86 | 0.150 | 0.140 |
| 0.2-0.3 | 88 | 0.254 | 0.330 |
| 0.3-0.4 | 73 | 0.352 | 0.342 |
| 0.4-0.5 | 75 | 0.452 | 0.400 |
| 0.5-0.6 | 75 | 0.551 | 0.520 |
| 0.6-0.7 | 73 | 0.646 | 0.644 |
| 0.7-0.8 | 66 | 0.752 | 0.803 |
| 0.8-0.9 | 65 | 0.855 | 0.985 |
| 0.9-1.0 | 103 | 0.962 | 0.951 |

Reliability table, Eternus test (2929 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 2459 | 0.037 | 0.099 |
| 0.1-0.2 | 1637 | 0.151 | 0.266 |
| 0.2-0.3 | 2077 | 0.252 | 0.364 |
| 0.3-0.4 | 2464 | 0.351 | 0.430 |
| 0.4-0.5 | 2609 | 0.450 | 0.476 |
| 0.5-0.6 | 2730 | 0.548 | 0.541 |
| 0.6-0.7 | 2314 | 0.649 | 0.611 |
| 0.7-0.8 | 1971 | 0.749 | 0.651 |
| 0.8-0.9 | 1727 | 0.850 | 0.743 |
| 0.9-1.0 | 2467 | 0.964 | 0.907 |

### By game minute

DLNS test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 102 | 0.6127 | 0.729 | 0.6129 | 0.727 | 0.6123 | 0.726 | 0.075 |
| 6 | 102 | 0.5915 | 0.769 | 0.5927 | 0.765 | 0.5941 | 0.767 | 0.106 |
| 9 | 102 | 0.5498 | 0.783 | 0.5482 | 0.784 | 0.5480 | 0.784 | 0.085 |
| 12 | 102 | 0.4929 | 0.840 | 0.4976 | 0.837 | 0.4988 | 0.835 | 0.118 |
| 15 | 101 | 0.4842 | 0.844 | 0.4863 | 0.845 | 0.4837 | 0.848 | 0.080 |
| 20 | 101 | 0.3744 | 0.915 | 0.3831 | 0.913 | 0.3829 | 0.913 | 0.055 |
| 25 | 92 | 0.3546 | 0.921 | 0.3544 | 0.922 | 0.3586 | 0.922 | 0.113 |
| 30 | 63 | 0.3155 | 0.943 | 0.3263 | 0.938 | 0.3454 | 0.936 | 0.143 |
| 35 | 36 | 0.2203 | 0.988 | 0.2237 | 0.988 | 0.1418 | 0.997 | 0.110 |
| 40 | 12 | 0.4870 | 0.857 | 0.4495 | 0.886 | 0.4039 | 0.914 | 0.117 |
| 45 | 3 | 1.0408 | n/a | 0.9352 | n/a | 0.8843 | n/a | 0.569 |
| 50 | 1 | 0.3062 | n/a | 0.2016 | n/a | 0.1228 | n/a | 0.116 |

![Log loss by minute, DLNS test](by-minute-dlns.png)

Eternus test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 2929 | 0.6926 | 0.573 | 0.6936 | 0.573 | 0.6958 | 0.573 | 0.048 |
| 6 | 2929 | 0.6821 | 0.622 | 0.6839 | 0.622 | 0.6908 | 0.622 | 0.076 |
| 9 | 2927 | 0.6615 | 0.664 | 0.6637 | 0.664 | 0.6723 | 0.664 | 0.080 |
| 12 | 2927 | 0.6295 | 0.708 | 0.6303 | 0.709 | 0.6353 | 0.710 | 0.062 |
| 15 | 2922 | 0.6088 | 0.742 | 0.6112 | 0.742 | 0.6151 | 0.743 | 0.070 |
| 20 | 2857 | 0.5323 | 0.827 | 0.5350 | 0.828 | 0.5346 | 0.831 | 0.079 |
| 25 | 2554 | 0.4541 | 0.878 | 0.4492 | 0.881 | 0.4488 | 0.888 | 0.071 |
| 30 | 1596 | 0.4414 | 0.883 | 0.4327 | 0.887 | 0.4184 | 0.905 | 0.062 |
| 35 | 620 | 0.4835 | 0.851 | 0.4712 | 0.859 | 0.4379 | 0.884 | 0.051 |
| 40 | 166 | 0.4811 | 0.847 | 0.4447 | 0.873 | 0.3749 | 0.913 | 0.088 |
| 45 | 26 | 0.5532 | 0.824 | 0.5409 | 0.836 | 0.4759 | 0.873 | 0.175 |
| 50 | 2 | 0.1978 | 1.000 | 0.1900 | 1.000 | 0.6665 | 1.000 | 0.400 |

![Log loss by minute, Eternus test](by-minute-highrank.png)

### By gameplay patch

Eternus test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-11-30-6890 | 2929 | 22455 | 0.5956 | 0.2046 | 0.0651 | 0.755 | 0.677 |

DLNS test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-09-16-6694 | 8 | 63 | 0.4183 | 0.1297 | 0.0710 | 0.892 | 0.825 |
| 2026-09-29-6712 | 28 | 220 | 0.4165 | 0.1377 | 0.0576 | 0.889 | 0.777 |
| 2026-10-16-6790 | 6 | 53 | 0.4344 | 0.1447 | 0.1483 | 0.881 | 0.755 |
| 2026-10-20-6801 | 13 | 103 | 0.4975 | 0.1657 | 0.1419 | 0.854 | 0.757 |
| 2026-10-30-6826 | 6 | 52 | 0.5108 | 0.1774 | 0.2027 | 0.812 | 0.750 |
| 2026-11-04-6851 | 26 | 207 | 0.4927 | 0.1583 | 0.0848 | 0.852 | 0.778 |
| 2026-11-30-6890 | 15 | 119 | 0.5380 | 0.1780 | 0.1107 | 0.791 | 0.748 |

DLNS, all games (ranked-only model, out of sample), tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2025-07-29-5706 | 6 | 38 | 0.4353 | 0.1342 | 0.2611 | 0.962 | 0.842 |
| 2025-08-18-5747 | 20 | 137 | 0.5957 | 0.2044 | 0.0962 | 0.733 | 0.686 |
| 2025-09-04-5902 | 28 | 192 | 0.4977 | 0.1647 | 0.1165 | 0.868 | 0.786 |
| 2025-10-02-5920 | 20 | 135 | 0.4943 | 0.1652 | 0.2568 | 0.853 | 0.763 |
| 2025-10-24-5958 | 30 | 198 | 0.4867 | 0.1599 | 0.1307 | 0.861 | 0.813 |
| 2025-11-21-5983 | 19 | 143 | 0.5004 | 0.1675 | 0.1247 | 0.840 | 0.748 |
| 2025-12-16-6044 | 6 | 44 | 0.3897 | 0.1189 | 0.3021 | n/a | 0.909 |
| 2025-12-29-6064 | 19 | 137 | 0.4626 | 0.1509 | 0.1692 | 0.900 | 0.810 |
| 2026-01-22-6127 | 6 | 45 | 0.4568 | 0.1499 | 0.1483 | 0.887 | 0.778 |
| 2026-01-30-6211 | 32 | 265 | 0.5393 | 0.1815 | 0.0669 | 0.809 | 0.732 |
| 2026-03-06-6359 | 15 | 123 | 0.5552 | 0.1910 | 0.1996 | 0.833 | 0.691 |
| 2026-03-21-6403 | 4 | 36 | 0.4717 | 0.1522 | 0.2262 | 0.919 | 0.806 |
| 2026-03-25-6413 | 16 | 128 | 0.5210 | 0.1766 | 0.0980 | 0.816 | 0.734 |
| 2026-04-10-6444 | 20 | 164 | 0.5369 | 0.1851 | 0.1450 | 0.796 | 0.671 |
| 2026-04-30-6468 | 19 | 150 | 0.4759 | 0.1571 | 0.1139 | 0.869 | 0.740 |
| 2026-05-22-6514 | 95 | 755 | 0.5061 | 0.1707 | 0.0615 | 0.833 | 0.747 |
| 2026-06-30-6601 | 58 | 485 | 0.4861 | 0.1607 | 0.0869 | 0.860 | 0.771 |
| 2026-08-12-6677 | 10 | 82 | 0.4995 | 0.1691 | 0.1197 | 0.814 | 0.707 |
| 2026-08-22-6684 | 20 | 163 | 0.5150 | 0.1725 | 0.1437 | 0.854 | 0.730 |
| 2026-09-16-6694 | 11 | 88 | 0.5389 | 0.1799 | 0.1106 | 0.829 | 0.739 |
| 2026-09-29-6712 | 28 | 220 | 0.4833 | 0.1606 | 0.0832 | 0.859 | 0.768 |
| 2026-10-16-6790 | 6 | 53 | 0.4460 | 0.1445 | 0.1209 | 0.906 | 0.811 |
| 2026-10-20-6801 | 13 | 103 | 0.5382 | 0.1832 | 0.1728 | 0.827 | 0.718 |
| 2026-10-30-6826 | 6 | 52 | 0.5449 | 0.1879 | 0.0898 | 0.763 | 0.692 |
| 2026-11-04-6851 | 26 | 207 | 0.5205 | 0.1741 | 0.1092 | 0.841 | 0.773 |
| 2026-11-30-6890 | 15 | 119 | 0.4957 | 0.1644 | 0.1245 | 0.848 | 0.782 |

Patches with a handful of matches are noise; they are listed for completeness.

### Missing and noisy observations (simulated broadcast input)

Simulated, not measured on footage. `souls_round_1k`: team souls read as whole thousands; `souls_pm5`: every soul reading off by an independent uniform +-5 % (the 180 s gain is recomputed from two noisy readings); `kills_pm1`: each kill count off by -1/0/+1; `alive_unknown_6`: respawn timers unread, all assumed alive. Dropping features is the tier fallback: tier 2 = no minimap/objectives, tier 1 = souls and clock only (kills missing), tier 0 = clock only.

DLNS test (102 matches, 817 rows):

| input | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|
| clean, tier 3 | 0.4710 | 0.1547 | 0.0408 | 0.8556 | 0.7711 |
| clean, tier 2 | 0.4738 | 0.1563 | 0.0436 | 0.8525 | 0.7674 |
| clean, tier 1 | 0.4720 | 0.1556 | 0.0504 | 0.8543 | 0.7699 |
| clean, tier 0 | 0.6931 | 0.2500 | 0.0018 | 0.5000 | 0.5018 |
| souls_round_1k, tier 3 | 0.4717 | 0.1551 | 0.0363 | 0.8547 | 0.7699 |
| souls_round_1k, tier 2 | 0.4744 | 0.1566 | 0.0388 | 0.8524 | 0.7625 |
| souls_round_1k, tier 1 | 0.4726 | 0.1559 | 0.0455 | 0.8537 | 0.7674 |
| souls_pm5, tier 3 | 0.4893 | 0.1603 | 0.0631 | 0.8449 | 0.7613 |
| souls_pm5, tier 2 | 0.4970 | 0.1636 | 0.0620 | 0.8384 | 0.7491 |
| souls_pm5, tier 1 | 0.4974 | 0.1640 | 0.0612 | 0.8375 | 0.7479 |
| kills_pm1, tier 3 | 0.4713 | 0.1548 | 0.0436 | 0.8555 | 0.7736 |
| kills_pm1, tier 2 | 0.4739 | 0.1563 | 0.0429 | 0.8524 | 0.7687 |
| alive_unknown_6, tier 3 | 0.4685 | 0.1539 | 0.0414 | 0.8573 | 0.7736 |
| alive_unknown_6, tier 2 | 0.4725 | 0.1556 | 0.0498 | 0.8543 | 0.7687 |

Eternus test (2929 matches, 22455 rows):

| input | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|
| clean, tier 3 | 0.5956 | 0.2046 | 0.0651 | 0.7546 | 0.6771 |
| clean, tier 2 | 0.5947 | 0.2053 | 0.0564 | 0.7490 | 0.6727 |
| clean, tier 1 | 0.5951 | 0.2056 | 0.0538 | 0.7471 | 0.6710 |
| clean, tier 0 | 0.6931 | 0.2500 | 0.0092 | 0.5000 | 0.4908 |
| souls_round_1k, tier 3 | 0.5968 | 0.2051 | 0.0669 | 0.7536 | 0.6741 |
| souls_round_1k, tier 2 | 0.5959 | 0.2058 | 0.0579 | 0.7479 | 0.6696 |
| souls_round_1k, tier 1 | 0.5963 | 0.2061 | 0.0555 | 0.7458 | 0.6658 |
| souls_pm5, tier 3 | 0.6109 | 0.2092 | 0.0764 | 0.7473 | 0.6706 |
| souls_pm5, tier 2 | 0.6170 | 0.2121 | 0.0719 | 0.7370 | 0.6634 |
| souls_pm5, tier 1 | 0.6197 | 0.2132 | 0.0705 | 0.7335 | 0.6613 |
| kills_pm1, tier 3 | 0.5956 | 0.2046 | 0.0651 | 0.7546 | 0.6770 |
| kills_pm1, tier 2 | 0.5947 | 0.2053 | 0.0568 | 0.7490 | 0.6723 |
| alive_unknown_6, tier 3 | 0.5959 | 0.2050 | 0.0631 | 0.7524 | 0.6749 |
| alive_unknown_6, tier 2 | 0.5946 | 0.2054 | 0.0533 | 0.7476 | 0.6722 |

## 7. Inference latency

`model.predict(features[, context])` on one feature mapping, arm64 CPU, Python 3.12.7, single thread, model loaded from disk (`v4`); the saved model reproduces the in-memory predictions to 1e-9.

| tier used | calls | median ms | p99 ms | max ms |
|---|---|---|---|---|
| 0 | 1500 | 0.005 | 0.005 | 0.006 |
| 1 | 1500 | 0.022 | 0.023 | 0.223 |
| 2 | 1500 | 0.039 | 0.042 | 0.063 |
| 3 | 1500 | 0.056 | 0.064 | 0.095 |
| 3 + context | 500 | 0.068 | 0.075 | 0.100 |

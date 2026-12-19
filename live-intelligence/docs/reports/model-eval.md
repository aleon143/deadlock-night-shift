# Model evaluation

Generated 2026-12-19T10:48:34+00:00 by `uv run python scripts/ml_report.py --name v1` (seed 7). Every number below was computed by that command; intervals are 95 % percentile bootstraps that resample whole matches (1000 resamples). DLNS match data originates from the dlns-stats community project.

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
- Splits are verified by `assert_no_leakage` (no shared match or series, strictly increasing start times). Test parts are used for nothing but the tables below.
- A snapshot row exists at 3, 6, 9, 12, 15, 20, 25, 30, ... minutes (the API's stats samples); the end-of-match sample is never used.

## 2. Professional games: DLNS test split

The untouched, most recent 20 % of DLNS series. This is the number that matters for the broadcast. The set is small: read the intervals, not the third decimal.

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| baseline: constant 50 % | 102 | 817 | 0.6931 [0.6931, 0.6931] | 0.2500 [0.2500, 0.2500] | 0.0018 [0.0012, 0.1125] | 0.5000 [0.5000, 0.5000] | 0.5018 [0.4017, 0.6012] |
| baseline: logistic(time, soul diff), DLNS train | 102 | 817 | 0.5093 [0.4688, 0.5538] | 0.1723 [0.1556, 0.1901] | 0.0780 [0.0545, 0.1233] | 0.8322 [0.7846, 0.8761] | 0.7319 [0.6873, 0.7751] |
| baseline: logistic(time, soul diff), ranked train | 102 | 817 | 0.5146 [0.4810, 0.5514] | 0.1739 [0.1598, 0.1891] | 0.0736 [0.0557, 0.1261] | 0.8324 [0.7843, 0.8753] | 0.7503 [0.6990, 0.7965] |
| dlns, tier 1 (logistic) | 102 | 817 | 0.4978 [0.4487, 0.5556] | 0.1659 [0.1448, 0.1902] | 0.0411 [0.0384, 0.1063] | 0.8364 [0.7859, 0.8809] | 0.7564 [0.7035, 0.8041] |
| dlns, tier 2 (logistic) | 102 | 817 | 0.4996 [0.4428, 0.5615] | 0.1666 [0.1430, 0.1919] | 0.0379 [0.0361, 0.1027] | 0.8338 [0.7823, 0.8812] | 0.7479 [0.6984, 0.7955] |
| dlns, tier 3 (logistic) | 102 | 817 | 0.5031 [0.4476, 0.5636] | 0.1688 [0.1465, 0.1935] | 0.0407 [0.0342, 0.1006] | 0.8290 [0.7776, 0.8750] | 0.7405 [0.6865, 0.7899] |
| highrank, tier 1 (logistic) | 102 | 817 | 0.5062 [0.4690, 0.5476] | 0.1691 [0.1528, 0.1868] | 0.0678 [0.0462, 0.1192] | 0.8377 [0.7895, 0.8813] | 0.7552 [0.7029, 0.8041] |
| highrank, tier 2 (logistic) | 102 | 817 | 0.5045 [0.4673, 0.5450] | 0.1683 [0.1525, 0.1860] | 0.0702 [0.0507, 0.1230] | 0.8395 [0.7912, 0.8832] | 0.7576 [0.7060, 0.8057] |
| highrank, tier 3 (logistic) | 102 | 817 | 0.5016 [0.4639, 0.5419] | 0.1672 [0.1511, 0.1848] | 0.0680 [0.0452, 0.1182] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8082] |
| highrank-dlnscal, tier 1 (logistic) | 102 | 817 | 0.4927 [0.4434, 0.5496] | 0.1652 [0.1450, 0.1880] | 0.0438 [0.0392, 0.1050] | 0.8377 [0.7895, 0.8813] | 0.7564 [0.7035, 0.8041] |
| highrank-dlnscal, tier 2 (logistic) | 102 | 817 | 0.4899 [0.4385, 0.5484] | 0.1638 [0.1435, 0.1872] | 0.0361 [0.0326, 0.1003] | 0.8395 [0.7912, 0.8832] | 0.7576 [0.7057, 0.8044] |
| highrank-dlnscal, tier 3 (logistic) | 102 | 817 | 0.4889 [0.4334, 0.5528] | 0.1626 [0.1415, 0.1869] | 0.0376 [0.0330, 0.0961] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8078] |
| mixed, tier 1 (logistic) | 102 | 817 | 0.4958 [0.4458, 0.5523] | 0.1654 [0.1450, 0.1891] | 0.0447 [0.0400, 0.1061] | 0.8378 [0.7877, 0.8820] | 0.7515 [0.6968, 0.8002] |
| mixed, tier 2 (logistic) | 102 | 817 | 0.4932 [0.4402, 0.5537] | 0.1644 [0.1424, 0.1892] | 0.0361 [0.0344, 0.1004] | 0.8387 [0.7881, 0.8845] | 0.7503 [0.6966, 0.7993] |
| mixed, tier 3 (lgbm) | 102 | 817 | 0.4988 [0.4451, 0.5611] | 0.1669 [0.1455, 0.1918] | 0.0558 [0.0482, 0.1076] | 0.8323 [0.7828, 0.8770] | 0.7552 [0.7031, 0.8022] |

Recipes: `dlns` = DLNS only (fit on the first 70 % of DLNS train, calibrated on the last 30 %); `highrank` = ranked only (fit + calibrate on Eternus; zero pro games seen); `highrank-dlnscal` = ranked fit, Platt recalibrated on all of DLNS train; `mixed` = ranked train + first 70 % of DLNS train (50 % weight each), calibrated on the last 30 % of DLNS train.

![Log loss by recipe on the DLNS test split](dlns-test-recipes.png)

## 3. Model selection (DLNS validation split only)

| recipe | tier 1 | tier 2 | tier 3 | mean |  |
|---|---|---|---|---|---|
| dlns | 0.4954 | 0.4977 | 0.4953 | 0.4962 |  |
| highrank | 0.5069 | 0.5072 | 0.4992 | 0.5044 |  |
| highrank-dlnscal | 0.4870 | 0.4860 | 0.4775 | 0.4835 | **selected** |
| mixed | 0.4920 | 0.4920 | 0.4835 | 0.4892 |  |

The production recipe is the one with the lowest mean log loss over tiers 1-3 on the DLNS validation split: **`highrank-dlnscal`**. No recipe fits, tunes or calibrates on that split (the DLNS-based recipes calibrate on the last 30 % of DLNS train), and the test split plays no part.

History, for transparency: a first run of this report (commit `c31d40e`) let `dlns` and `mixed` calibrate on the DLNS validation split and then selected on that same split. It picked `mixed` (validation mean 0.4717), which was the worst recipe on the DLNS test split at tier 3 (0.5271 [0.4504, 0.6171]): the selection was biased towards recipes calibrated on the selection data, and Platt scaling on 105 matches was noisy. The design above replaced it. That change was made after seeing test numbers, so treat the test table as a comparison of all four recipes, not as a clean estimate for a model chosen blind; the intervals overlap for every pair but one.

Model family per tier (log loss on the recipe's selection split):

| recipe | tier | logistic | LightGBM | chosen |
|---|---|---|---|---|
| dlns | 1 | 0.4954 | 0.5043 | logistic |
| dlns | 2 | 0.4977 | 0.5017 | logistic |
| dlns | 3 | 0.4953 | 0.5009 | logistic |
| highrank | 1 | 0.5819 | 0.5819 | logistic |
| highrank | 2 | 0.5794 | 0.5806 | logistic |
| highrank | 3 | 0.5716 | 0.5725 | logistic |
| highrank-dlnscal | 1 | 0.4870 | 0.4882 | logistic |
| highrank-dlnscal | 2 | 0.4860 | 0.4875 | logistic |
| highrank-dlnscal | 3 | 0.4775 | 0.4781 | logistic |
| mixed | 1 | 0.4920 | 0.4943 | logistic |
| mixed | 2 | 0.4920 | 0.4923 | logistic |
| mixed | 3 | 0.4862 | 0.4835 | lgbm |

Paired difference in log loss on the DLNS test split (negative = selected is better; an interval containing 0 means the data cannot tell the two apart):

| comparison | tier | log loss difference, 95 % interval |
|---|---|---|
| `highrank-dlnscal` minus `dlns` | 1 | -0.0051 [-0.0120, +0.0018] |
| `highrank-dlnscal` minus `dlns` | 3 | -0.0142 [-0.0283, +0.0004] |
| `highrank-dlnscal` minus `highrank` | 1 | -0.0134 [-0.0272, +0.0038] |
| `highrank-dlnscal` minus `highrank` | 3 | -0.0127 [-0.0323, +0.0113] |
| `highrank-dlnscal` minus `mixed` | 1 | -0.0030 [-0.0070, +0.0011] |
| `highrank-dlnscal` minus `mixed` | 3 | -0.0100 [-0.0189, -0.0010] |

## 4. Ranked-to-professional generalization

| evaluation | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| ranked-only model on Eternus test, tier 1 | 2929 | 22455 | 0.5828 [0.5742, 0.5913] | 0.2019 [0.1982, 0.2054] | 0.0127 [0.0089, 0.0237] | 0.7470 [0.7375, 0.7576] | 0.6707 [0.6609, 0.6802] |
| ranked-only model on Eternus test, tier 2 | 2929 | 22455 | 0.5804 [0.5717, 0.5890] | 0.2009 [0.1972, 0.2045] | 0.0122 [0.0085, 0.0235] | 0.7496 [0.7398, 0.7603] | 0.6730 [0.6632, 0.6831] |
| ranked-only model on Eternus test, tier 3 | 2929 | 22455 | 0.5744 [0.5654, 0.5831] | 0.1987 [0.1950, 0.2023] | 0.0111 [0.0078, 0.0220] | 0.7549 [0.7452, 0.7651] | 0.6770 [0.6675, 0.6871] |
| ranked-only model on DLNS test, tier 1 | 102 | 817 | 0.5062 [0.4690, 0.5476] | 0.1691 [0.1528, 0.1868] | 0.0678 [0.0462, 0.1192] | 0.8377 [0.7895, 0.8813] | 0.7552 [0.7029, 0.8041] |
| ranked-only model on DLNS test, tier 2 | 102 | 817 | 0.5045 [0.4673, 0.5450] | 0.1683 [0.1525, 0.1860] | 0.0702 [0.0507, 0.1230] | 0.8395 [0.7912, 0.8832] | 0.7576 [0.7060, 0.8057] |
| ranked-only model on DLNS test, tier 3 | 102 | 817 | 0.5016 [0.4639, 0.5419] | 0.1672 [0.1511, 0.1848] | 0.0680 [0.0452, 0.1182] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8082] |
| ranked-only model on ALL DLNS games, tier 1 | 548 | 4262 | 0.5101 [0.4907, 0.5299] | 0.1706 [0.1625, 0.1789] | 0.0609 [0.0430, 0.0794] | 0.8338 [0.8117, 0.8544] | 0.7511 [0.7296, 0.7715] |
| ranked-only model on ALL DLNS games, tier 2 | 548 | 4262 | 0.5083 [0.4890, 0.5285] | 0.1700 [0.1618, 0.1784] | 0.0622 [0.0442, 0.0807] | 0.8358 [0.8139, 0.8566] | 0.7513 [0.7300, 0.7712] |
| ranked-only model on ALL DLNS games, tier 3 | 548 | 4262 | 0.5024 [0.4847, 0.5202] | 0.1680 [0.1603, 0.1756] | 0.0670 [0.0470, 0.0848] | 0.8403 [0.8192, 0.8605] | 0.7565 [0.7342, 0.7764] |
| DLNS-only model on Eternus test, tier 1 | 2929 | 22455 | 0.5984 [0.5868, 0.6096] | 0.2074 [0.2026, 0.2119] | 0.0541 [0.0456, 0.0637] | 0.7437 [0.7338, 0.7545] | 0.6710 [0.6613, 0.6809] |
| DLNS-only model on Eternus test, tier 2 | 2929 | 22455 | 0.6009 [0.5872, 0.6139] | 0.2080 [0.2025, 0.2132] | 0.0660 [0.0565, 0.0758] | 0.7464 [0.7354, 0.7582] | 0.6720 [0.6619, 0.6826] |
| DLNS-only model on Eternus test, tier 3 | 2929 | 22455 | 0.5982 [0.5849, 0.6116] | 0.2069 [0.2016, 0.2122] | 0.0646 [0.0561, 0.0753] | 0.7485 [0.7374, 0.7596] | 0.6726 [0.6626, 0.6832] |

The ranked-only model never saw a professional game, so all 548 DLNS games are out of sample for it. Platt slope of the ranked scores when recalibrated on DLNS train (1.0 = already calibrated for pro play; above 1 = ranked-trained scores are under-confident for pro games): tier 1: 1.38, tier 2: 1.43, tier 3: 1.54.

### Strictly chronological variant

Above, the ranked models were fitted on ranked games that are mostly later than the DLNS test games. No label can leak (ranked and private-lobby matches are disjoint), but those models have seen later game versions. Here the cut is the ranked season boundary 2026-11-05 00:00 UTC: ranked models are fitted only on the 14390 Eternus matches before it (last one 2026-11-04 23:59), DLNS recalibration and the DLNS-only model use only DLNS games before it, and the test set is the 43 DLNS matches after it. Small test set, wide intervals.

| model (tested on DLNS games after the cut) | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| strict dlns, tier 1 (logistic) | 43 | 342 | 0.5019 [0.4054, 0.6132] | 0.1654 [0.1282, 0.2080] | 0.0626 [0.0545, 0.1495] | 0.8344 [0.7419, 0.9143] | 0.7719 [0.6971, 0.8406] |
| strict dlns, tier 2 (logistic) | 43 | 342 | 0.5048 [0.4028, 0.6240] | 0.1666 [0.1280, 0.2109] | 0.0552 [0.0511, 0.1496] | 0.8315 [0.7359, 0.9152] | 0.7661 [0.6919, 0.8354] |
| strict dlns, tier 3 (logistic) | 43 | 342 | 0.5030 [0.4055, 0.6125] | 0.1667 [0.1298, 0.2090] | 0.0506 [0.0461, 0.1468] | 0.8318 [0.7401, 0.9131] | 0.7515 [0.6744, 0.8272] |
| strict highrank, tier 1 (logistic) | 43 | 342 | 0.5118 [0.4414, 0.5928] | 0.1702 [0.1411, 0.2025] | 0.0985 [0.0706, 0.1728] | 0.8370 [0.7480, 0.9127] | 0.7836 [0.7122, 0.8512] |
| strict highrank, tier 2 (logistic) | 43 | 342 | 0.5106 [0.4382, 0.5944] | 0.1698 [0.1398, 0.2034] | 0.0896 [0.0653, 0.1689] | 0.8358 [0.7458, 0.9140] | 0.7749 [0.7000, 0.8444] |
| strict highrank, tier 3 (logistic) | 43 | 342 | 0.5040 [0.4344, 0.5841] | 0.1676 [0.1393, 0.2007] | 0.0863 [0.0600, 0.1672] | 0.8433 [0.7566, 0.9192] | 0.7749 [0.7011, 0.8450] |
| strict highrank-dlnscal, tier 1 (logistic) | 43 | 342 | 0.5020 [0.4085, 0.6116] | 0.1658 [0.1308, 0.2058] | 0.0597 [0.0534, 0.1498] | 0.8370 [0.7480, 0.9127] | 0.7719 [0.6971, 0.8406] |
| strict highrank-dlnscal, tier 2 (logistic) | 43 | 342 | 0.5008 [0.4023, 0.6146] | 0.1654 [0.1286, 0.2066] | 0.0692 [0.0577, 0.1561] | 0.8358 [0.7458, 0.9140] | 0.7661 [0.6895, 0.8358] |
| strict highrank-dlnscal, tier 3 (logistic) | 43 | 342 | 0.4934 [0.3918, 0.6130] | 0.1620 [0.1252, 0.2050] | 0.0617 [0.0516, 0.1473] | 0.8433 [0.7566, 0.9192] | 0.7719 [0.7000, 0.8393] |
| strict mixed, tier 1 (logistic) | 43 | 342 | 0.5065 [0.4042, 0.6281] | 0.1665 [0.1267, 0.2117] | 0.0785 [0.0618, 0.1681] | 0.8359 [0.7448, 0.9139] | 0.7719 [0.6863, 0.8479] |
| strict mixed, tier 2 (logistic) | 43 | 342 | 0.5039 [0.3949, 0.6315] | 0.1656 [0.1247, 0.2127] | 0.0769 [0.0629, 0.1686] | 0.8375 [0.7453, 0.9181] | 0.7632 [0.6751, 0.8401] |
| strict mixed, tier 3 (logistic) | 43 | 342 | 0.5021 [0.3915, 0.6374] | 0.1645 [0.1238, 0.2107] | 0.0809 [0.0649, 0.1703] | 0.8413 [0.7509, 0.9182] | 0.7573 [0.6694, 0.8338] |

## 5. High-rank games: Eternus test split

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| baseline: constant 50 % | 2929 | 22455 | 0.6931 [0.6931, 0.6931] | 0.2500 [0.2500, 0.2500] | 0.0092 [0.0006, 0.0276] | 0.5000 [0.5000, 0.5000] | 0.4908 [0.4724, 0.5091] |
| baseline: logistic(time, soul diff), ranked train | 2929 | 22455 | 0.5858 [0.5774, 0.5941] | 0.2027 [0.1993, 0.2060] | 0.0184 [0.0135, 0.0261] | 0.7456 [0.7361, 0.7557] | 0.6721 [0.6624, 0.6812] |
| highrank, tier 1 | 2929 | 22455 | 0.5828 [0.5742, 0.5913] | 0.2019 [0.1982, 0.2054] | 0.0127 [0.0089, 0.0237] | 0.7470 [0.7375, 0.7576] | 0.6707 [0.6609, 0.6802] |
| highrank, tier 2 | 2929 | 22455 | 0.5804 [0.5717, 0.5890] | 0.2009 [0.1972, 0.2045] | 0.0122 [0.0085, 0.0235] | 0.7496 [0.7398, 0.7603] | 0.6730 [0.6632, 0.6831] |
| highrank, tier 3 | 2929 | 22455 | 0.5744 [0.5654, 0.5831] | 0.1987 [0.1950, 0.2023] | 0.0111 [0.0078, 0.0220] | 0.7549 [0.7452, 0.7651] | 0.6770 [0.6675, 0.6871] |
| mixed, tier 1 | 2929 | 22455 | 0.5945 [0.5827, 0.6058] | 0.2060 [0.2013, 0.2104] | 0.0533 [0.0445, 0.0628] | 0.7460 [0.7363, 0.7568] | 0.6705 [0.6610, 0.6805] |
| mixed, tier 2 | 2929 | 22455 | 0.5946 [0.5821, 0.6068] | 0.2059 [0.2009, 0.2107] | 0.0586 [0.0493, 0.0679] | 0.7483 [0.7382, 0.7594] | 0.6722 [0.6626, 0.6826] |
| mixed, tier 3 | 2929 | 22455 | 0.5878 [0.5764, 0.5997] | 0.2038 [0.1993, 0.2085] | 0.0566 [0.0481, 0.0660] | 0.7515 [0.7414, 0.7617] | 0.6745 [0.6648, 0.6840] |
| highrank-dlnscal, tier 1 | 2929 | 22455 | 0.5943 [0.5825, 0.6059] | 0.2054 [0.2008, 0.2098] | 0.0530 [0.0443, 0.0626] | 0.7470 [0.7375, 0.7576] | 0.6710 [0.6613, 0.6809] |
| highrank-dlnscal, tier 2 | 2929 | 22455 | 0.5938 [0.5816, 0.6058] | 0.2049 [0.2002, 0.2095] | 0.0551 [0.0462, 0.0647] | 0.7496 [0.7398, 0.7603] | 0.6733 [0.6636, 0.6837] |
| highrank-dlnscal, tier 3 | 2929 | 22455 | 0.5950 [0.5814, 0.6080] | 0.2043 [0.1995, 0.2089] | 0.0652 [0.0564, 0.0745] | 0.7549 [0.7452, 0.7651] | 0.6767 [0.6670, 0.6864] |
| dlns, tier 1 | 2929 | 22455 | 0.5984 [0.5868, 0.6096] | 0.2074 [0.2026, 0.2119] | 0.0541 [0.0456, 0.0637] | 0.7437 [0.7338, 0.7545] | 0.6710 [0.6613, 0.6809] |
| dlns, tier 2 | 2929 | 22455 | 0.6009 [0.5872, 0.6139] | 0.2080 [0.2025, 0.2132] | 0.0660 [0.0565, 0.0758] | 0.7464 [0.7354, 0.7582] | 0.6720 [0.6619, 0.6826] |
| dlns, tier 3 | 2929 | 22455 | 0.5982 [0.5849, 0.6116] | 0.2069 [0.2016, 0.2122] | 0.0646 [0.0561, 0.0753] | 0.7485 [0.7374, 0.7596] | 0.6726 [0.6626, 0.6832] |

### Lobby-average Eternus versus all twelve players Eternus

The eligibility criterion is the lobby average (see `docs/data.md`); it admits Ascendant players. 7034 of the 19521 matches have twelve Eternus players (6089 in the training window, 722 in validation, 223 in test). Models trained on each set, same time windows, evaluated on the same test sets:

| model / evaluation | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| trained on lobby-average Eternus, tier 1, on Eternus test | 2929 | 22455 | 0.5828 [0.5742, 0.5913] | 0.2019 [0.1982, 0.2054] | 0.0127 [0.0089, 0.0237] | 0.7470 [0.7375, 0.7576] | 0.6707 [0.6609, 0.6802] |
| trained on lobby-average Eternus, tier 1, on all-12 Eternus test | 223 | 1724 | 0.6010 [0.5701, 0.6336] | 0.2097 [0.1964, 0.2236] | 0.0304 [0.0224, 0.0853] | 0.7255 [0.6851, 0.7647] | 0.6508 [0.6152, 0.6866] |
| trained on all-12 Eternus only, tier 1, on Eternus test | 2929 | 22455 | 0.5837 [0.5760, 0.5914] | 0.2021 [0.1986, 0.2053] | 0.0121 [0.0089, 0.0270] | 0.7466 [0.7368, 0.7570] | 0.6710 [0.6613, 0.6809] |
| trained on all-12 Eternus only, tier 1, on all-12 Eternus test | 223 | 1724 | 0.5991 [0.5707, 0.6301] | 0.2087 [0.1966, 0.2218] | 0.0206 [0.0223, 0.0741] | 0.7255 [0.6856, 0.7649] | 0.6526 [0.6167, 0.6876] |
| trained on lobby-average Eternus, DLNS-recalibrated, tier 1, on DLNS test | 102 | 817 | 0.4927 [0.4434, 0.5496] | 0.1652 [0.1450, 0.1880] | 0.0438 [0.0392, 0.1050] | 0.8377 [0.7895, 0.8813] | 0.7564 [0.7035, 0.8041] |
| trained on all-12 Eternus only, DLNS-recalibrated, tier 1, on DLNS test | 102 | 817 | 0.4956 [0.4474, 0.5508] | 0.1664 [0.1466, 0.1895] | 0.0503 [0.0405, 0.1039] | 0.8352 [0.7856, 0.8801] | 0.7564 [0.7035, 0.8041] |
| trained on lobby-average Eternus, tier 3, on Eternus test | 2929 | 22455 | 0.5744 [0.5654, 0.5831] | 0.1987 [0.1950, 0.2023] | 0.0111 [0.0078, 0.0220] | 0.7549 [0.7452, 0.7651] | 0.6770 [0.6675, 0.6871] |
| trained on lobby-average Eternus, tier 3, on all-12 Eternus test | 223 | 1724 | 0.5962 [0.5648, 0.6297] | 0.2082 [0.1951, 0.2222] | 0.0373 [0.0272, 0.0838] | 0.7283 [0.6877, 0.7661] | 0.6508 [0.6135, 0.6861] |
| trained on all-12 Eternus only, tier 3, on Eternus test | 2929 | 22455 | 0.5752 [0.5669, 0.5831] | 0.1990 [0.1954, 0.2023] | 0.0125 [0.0087, 0.0260] | 0.7543 [0.7447, 0.7644] | 0.6752 [0.6655, 0.6846] |
| trained on all-12 Eternus only, tier 3, on all-12 Eternus test | 223 | 1724 | 0.5942 [0.5661, 0.6260] | 0.2073 [0.1951, 0.2207] | 0.0260 [0.0218, 0.0739] | 0.7288 [0.6890, 0.7665] | 0.6520 [0.6165, 0.6881] |
| trained on lobby-average Eternus, DLNS-recalibrated, tier 3, on DLNS test | 102 | 817 | 0.4889 [0.4334, 0.5528] | 0.1626 [0.1415, 0.1869] | 0.0376 [0.0330, 0.0961] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8078] |
| trained on all-12 Eternus only, DLNS-recalibrated, tier 3, on DLNS test | 102 | 817 | 0.4900 [0.4370, 0.5509] | 0.1632 [0.1429, 0.1869] | 0.0425 [0.0365, 0.0992] | 0.8409 [0.7948, 0.8824] | 0.7576 [0.7089, 0.8040] |

## 6. Selected model `highrank-dlnscal` in depth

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
| DLNS test | 1 | 0.0598 | 0.0438 | 0.5027 | 0.4927 | 1.288 | 0.000 |
| DLNS test | 2 | 0.0601 | 0.0361 | 0.5003 | 0.4899 | 1.317 | 0.000 |
| DLNS test | 3 | 0.0593 | 0.0376 | 0.4980 | 0.4889 | 1.428 | 0.000 |
| Eternus test | 1 | 0.0204 | 0.0530 | 0.5838 | 0.5943 | 1.288 | 0.000 |
| Eternus test | 2 | 0.0196 | 0.0551 | 0.5815 | 0.5938 | 1.317 | 0.000 |
| Eternus test | 3 | 0.0217 | 0.0652 | 0.5755 | 0.5950 | 1.428 | 0.000 |

![Reliability curve](reliability.png)

Reliability table, DLNS test (102 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 104 | 0.035 | 0.067 |
| 0.1-0.2 | 78 | 0.158 | 0.218 |
| 0.2-0.3 | 74 | 0.255 | 0.284 |
| 0.3-0.4 | 82 | 0.355 | 0.293 |
| 0.4-0.5 | 88 | 0.446 | 0.420 |
| 0.5-0.6 | 118 | 0.548 | 0.559 |
| 0.6-0.7 | 68 | 0.651 | 0.691 |
| 0.7-0.8 | 58 | 0.744 | 0.828 |
| 0.8-0.9 | 54 | 0.848 | 0.926 |
| 0.9-1.0 | 93 | 0.966 | 0.968 |

Reliability table, Eternus test (2929 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 2454 | 0.037 | 0.097 |
| 0.1-0.2 | 1629 | 0.151 | 0.265 |
| 0.2-0.3 | 2096 | 0.252 | 0.376 |
| 0.3-0.4 | 2448 | 0.351 | 0.415 |
| 0.4-0.5 | 2658 | 0.450 | 0.485 |
| 0.5-0.6 | 2686 | 0.549 | 0.536 |
| 0.6-0.7 | 2345 | 0.649 | 0.613 |
| 0.7-0.8 | 1972 | 0.749 | 0.655 |
| 0.8-0.9 | 1688 | 0.848 | 0.744 |
| 0.9-1.0 | 2479 | 0.963 | 0.906 |

### By game minute

DLNS test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 102 | 0.6644 | 0.625 | 0.6639 | 0.625 | 0.6627 | 0.627 | 0.052 |
| 6 | 102 | 0.6311 | 0.717 | 0.6303 | 0.717 | 0.6303 | 0.716 | 0.154 |
| 9 | 102 | 0.5798 | 0.757 | 0.5802 | 0.757 | 0.5802 | 0.755 | 0.095 |
| 12 | 102 | 0.5150 | 0.826 | 0.5174 | 0.820 | 0.5156 | 0.821 | 0.103 |
| 15 | 101 | 0.5013 | 0.842 | 0.4925 | 0.844 | 0.4875 | 0.850 | 0.088 |
| 20 | 101 | 0.3764 | 0.915 | 0.3776 | 0.912 | 0.3783 | 0.913 | 0.066 |
| 25 | 92 | 0.3485 | 0.924 | 0.3444 | 0.925 | 0.3551 | 0.920 | 0.082 |
| 30 | 63 | 0.3424 | 0.940 | 0.3580 | 0.932 | 0.3713 | 0.932 | 0.079 |
| 35 | 36 | 0.2015 | 0.991 | 0.1967 | 0.988 | 0.1318 | 0.997 | 0.092 |
| 40 | 12 | 0.4690 | 0.857 | 0.3922 | 0.886 | 0.4023 | 0.914 | 0.104 |
| 45 | 3 | 1.0573 | n/a | 0.7334 | n/a | 0.8770 | n/a | 0.582 |
| 50 | 1 | 0.4331 | n/a | 0.2001 | n/a | 0.0299 | n/a | 0.029 |

![Log loss by minute, DLNS test](by-minute-dlns.png)

Eternus test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 2929 | 0.6944 | 0.573 | 0.6938 | 0.574 | 0.6956 | 0.574 | 0.050 |
| 6 | 2929 | 0.6831 | 0.622 | 0.6830 | 0.623 | 0.6892 | 0.623 | 0.073 |
| 9 | 2927 | 0.6611 | 0.664 | 0.6626 | 0.664 | 0.6684 | 0.665 | 0.078 |
| 12 | 2927 | 0.6285 | 0.708 | 0.6299 | 0.709 | 0.6353 | 0.710 | 0.064 |
| 15 | 2922 | 0.6066 | 0.742 | 0.6066 | 0.744 | 0.6106 | 0.747 | 0.072 |
| 20 | 2857 | 0.5286 | 0.827 | 0.5345 | 0.827 | 0.5370 | 0.831 | 0.078 |
| 25 | 2554 | 0.4514 | 0.878 | 0.4492 | 0.881 | 0.4483 | 0.888 | 0.064 |
| 30 | 1596 | 0.4409 | 0.883 | 0.4331 | 0.887 | 0.4185 | 0.904 | 0.065 |
| 35 | 620 | 0.4855 | 0.851 | 0.4738 | 0.860 | 0.4469 | 0.881 | 0.074 |
| 40 | 166 | 0.4827 | 0.846 | 0.4402 | 0.876 | 0.3827 | 0.910 | 0.092 |
| 45 | 26 | 0.5456 | 0.830 | 0.5085 | 0.836 | 0.5474 | 0.842 | 0.191 |
| 50 | 2 | 0.3232 | 1.000 | 0.4070 | 1.000 | 1.5303 | 1.000 | 0.454 |

![Log loss by minute, Eternus test](by-minute-highrank.png)

### By gameplay patch

Eternus test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-11-30-6890 | 2929 | 22455 | 0.5950 | 0.2043 | 0.0652 | 0.755 | 0.677 |

DLNS test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-09-16-6694 | 8 | 63 | 0.5299 | 0.1704 | 0.0965 | 0.830 | 0.746 |
| 2026-09-29-6712 | 28 | 220 | 0.4506 | 0.1515 | 0.0476 | 0.863 | 0.768 |
| 2026-10-16-6790 | 6 | 53 | 0.4083 | 0.1342 | 0.1084 | 0.901 | 0.792 |
| 2026-10-20-6801 | 13 | 103 | 0.5494 | 0.1872 | 0.1735 | 0.828 | 0.718 |
| 2026-10-30-6826 | 6 | 52 | 0.5303 | 0.1864 | 0.1216 | 0.772 | 0.673 |
| 2026-11-04-6851 | 26 | 207 | 0.5044 | 0.1644 | 0.1080 | 0.849 | 0.787 |
| 2026-11-30-6890 | 15 | 119 | 0.4763 | 0.1566 | 0.1091 | 0.848 | 0.765 |

DLNS, all games (ranked-only model, out of sample), tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2025-07-29-5706 | 6 | 38 | 0.4259 | 0.1299 | 0.2577 | 0.971 | 0.868 |
| 2025-08-18-5747 | 20 | 137 | 0.5965 | 0.2051 | 0.0865 | 0.737 | 0.701 |
| 2025-09-04-5902 | 28 | 192 | 0.4943 | 0.1636 | 0.1324 | 0.866 | 0.786 |
| 2025-10-02-5920 | 20 | 135 | 0.4938 | 0.1653 | 0.2567 | 0.851 | 0.770 |
| 2025-10-24-5958 | 30 | 198 | 0.4831 | 0.1585 | 0.1238 | 0.863 | 0.808 |
| 2025-11-21-5983 | 19 | 143 | 0.4972 | 0.1661 | 0.1178 | 0.841 | 0.748 |
| 2025-12-16-6044 | 6 | 44 | 0.3815 | 0.1153 | 0.2971 | n/a | 0.909 |
| 2025-12-29-6064 | 19 | 137 | 0.4556 | 0.1477 | 0.1842 | 0.913 | 0.803 |
| 2026-01-22-6127 | 6 | 45 | 0.4528 | 0.1487 | 0.1446 | 0.885 | 0.778 |
| 2026-01-30-6211 | 32 | 265 | 0.5381 | 0.1809 | 0.0707 | 0.811 | 0.740 |
| 2026-03-06-6359 | 15 | 123 | 0.5553 | 0.1912 | 0.2017 | 0.832 | 0.707 |
| 2026-03-21-6403 | 4 | 36 | 0.4697 | 0.1519 | 0.1944 | 0.938 | 0.778 |
| 2026-03-25-6413 | 16 | 128 | 0.5150 | 0.1742 | 0.0824 | 0.822 | 0.727 |
| 2026-04-10-6444 | 20 | 164 | 0.5336 | 0.1838 | 0.1455 | 0.798 | 0.689 |
| 2026-04-30-6468 | 19 | 150 | 0.4773 | 0.1580 | 0.1095 | 0.867 | 0.760 |
| 2026-05-22-6514 | 95 | 755 | 0.5032 | 0.1697 | 0.0589 | 0.835 | 0.751 |
| 2026-06-30-6601 | 58 | 485 | 0.4829 | 0.1594 | 0.0814 | 0.861 | 0.773 |
| 2026-08-12-6677 | 10 | 82 | 0.5002 | 0.1697 | 0.1243 | 0.810 | 0.695 |
| 2026-08-22-6684 | 20 | 163 | 0.5125 | 0.1717 | 0.1452 | 0.856 | 0.724 |
| 2026-09-16-6694 | 11 | 88 | 0.5414 | 0.1810 | 0.0935 | 0.829 | 0.727 |
| 2026-09-29-6712 | 28 | 220 | 0.4785 | 0.1589 | 0.0750 | 0.863 | 0.768 |
| 2026-10-16-6790 | 6 | 53 | 0.4463 | 0.1450 | 0.1185 | 0.901 | 0.811 |
| 2026-10-20-6801 | 13 | 103 | 0.5329 | 0.1810 | 0.1693 | 0.828 | 0.718 |
| 2026-10-30-6826 | 6 | 52 | 0.5367 | 0.1846 | 0.0743 | 0.772 | 0.692 |
| 2026-11-04-6851 | 26 | 207 | 0.5131 | 0.1710 | 0.1240 | 0.849 | 0.783 |
| 2026-11-30-6890 | 15 | 119 | 0.4903 | 0.1622 | 0.1150 | 0.848 | 0.773 |

Patches with a handful of matches are noise; they are listed for completeness.

### Missing and noisy observations (simulated broadcast input)

Simulated, not measured on footage. `souls_round_1k`: team souls read as whole thousands; `souls_pm5`: every soul reading off by an independent uniform +-5 % (the 180 s gain is recomputed from two noisy readings); `kills_pm1`: each kill count off by -1/0/+1; `alive_unknown_6`: respawn timers unread, all assumed alive. Dropping features is the tier fallback: tier 2 = no minimap/objectives, tier 1 = souls and clock only (kills missing), tier 0 = clock only.

DLNS test (102 matches, 817 rows):

| input | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|
| clean, tier 3 | 0.4889 | 0.1626 | 0.0376 | 0.8420 | 0.7601 |
| clean, tier 2 | 0.4899 | 0.1638 | 0.0361 | 0.8395 | 0.7576 |
| clean, tier 1 | 0.4927 | 0.1652 | 0.0438 | 0.8377 | 0.7564 |
| clean, tier 0 | 0.6931 | 0.2500 | 0.0018 | 0.5000 | 0.5018 |
| souls_round_1k, tier 3 | 0.4897 | 0.1631 | 0.0302 | 0.8405 | 0.7540 |
| souls_round_1k, tier 2 | 0.4904 | 0.1641 | 0.0283 | 0.8390 | 0.7515 |
| souls_round_1k, tier 1 | 0.4932 | 0.1654 | 0.0346 | 0.8369 | 0.7491 |
| souls_pm5, tier 3 | 0.5101 | 0.1696 | 0.0387 | 0.8285 | 0.7405 |
| souls_pm5, tier 2 | 0.5143 | 0.1724 | 0.0424 | 0.8220 | 0.7344 |
| souls_pm5, tier 1 | 0.5222 | 0.1755 | 0.0451 | 0.8159 | 0.7234 |
| kills_pm1, tier 3 | 0.4890 | 0.1626 | 0.0375 | 0.8419 | 0.7601 |
| kills_pm1, tier 2 | 0.4900 | 0.1638 | 0.0393 | 0.8395 | 0.7601 |
| alive_unknown_6, tier 3 | 0.4873 | 0.1623 | 0.0419 | 0.8426 | 0.7613 |
| alive_unknown_6, tier 2 | 0.4893 | 0.1635 | 0.0425 | 0.8405 | 0.7613 |

Eternus test (2929 matches, 22455 rows):

| input | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|
| clean, tier 3 | 0.5950 | 0.2043 | 0.0652 | 0.7549 | 0.6767 |
| clean, tier 2 | 0.5938 | 0.2049 | 0.0551 | 0.7496 | 0.6733 |
| clean, tier 1 | 0.5943 | 0.2054 | 0.0530 | 0.7470 | 0.6710 |
| clean, tier 0 | 0.6931 | 0.2500 | 0.0092 | 0.5000 | 0.4908 |
| souls_round_1k, tier 3 | 0.5964 | 0.2050 | 0.0681 | 0.7538 | 0.6730 |
| souls_round_1k, tier 2 | 0.5951 | 0.2055 | 0.0579 | 0.7485 | 0.6695 |
| souls_round_1k, tier 1 | 0.5956 | 0.2060 | 0.0547 | 0.7458 | 0.6658 |
| souls_pm5, tier 3 | 0.6108 | 0.2092 | 0.0767 | 0.7474 | 0.6706 |
| souls_pm5, tier 2 | 0.6142 | 0.2113 | 0.0700 | 0.7383 | 0.6644 |
| souls_pm5, tier 1 | 0.6186 | 0.2131 | 0.0698 | 0.7333 | 0.6613 |
| kills_pm1, tier 3 | 0.5950 | 0.2043 | 0.0652 | 0.7549 | 0.6767 |
| kills_pm1, tier 2 | 0.5938 | 0.2049 | 0.0552 | 0.7496 | 0.6733 |
| alive_unknown_6, tier 3 | 0.5968 | 0.2052 | 0.0644 | 0.7524 | 0.6750 |
| alive_unknown_6, tier 2 | 0.5945 | 0.2053 | 0.0542 | 0.7480 | 0.6721 |

## 7. Inference latency

`model.predict(features)` on one feature mapping, arm64 CPU, Python 3.12.7, single thread, model loaded from disk (`v1`); the saved model reproduces the in-memory predictions to 1e-9.

| tier used | calls | median ms | p99 ms | max ms |
|---|---|---|---|---|
| 0 | 1500 | 0.005 | 0.005 | 0.020 |
| 1 | 1500 | 0.016 | 0.021 | 0.047 |
| 2 | 1500 | 0.027 | 0.042 | 0.100 |
| 3 | 1500 | 0.039 | 0.050 | 0.171 |

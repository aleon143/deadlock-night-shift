# Model evaluation

Generated 2026-12-19T10:34:08+00:00 by `uv run python scripts/ml_report.py --name v1` (seed 7). Every number below was computed by that command; intervals are 95 % percentile bootstraps that resample whole matches (1000 resamples). DLNS match data originates from the dlns-stats community project.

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
| dlns, tier 1 (logistic) | 102 | 817 | 0.4938 [0.4345, 0.5616] | 0.1649 [0.1412, 0.1923] | 0.0335 [0.0306, 0.1013] | 0.8370 [0.7868, 0.8813] | 0.7564 [0.7035, 0.8041] |
| dlns, tier 2 (logistic) | 102 | 817 | 0.5103 [0.4522, 0.5726] | 0.1715 [0.1485, 0.1961] | 0.0379 [0.0335, 0.1022] | 0.8235 [0.7715, 0.8707] | 0.7393 [0.6877, 0.7869] |
| dlns, tier 3 (logistic) | 102 | 817 | 0.5040 [0.4472, 0.5701] | 0.1679 [0.1455, 0.1932] | 0.0350 [0.0321, 0.0995] | 0.8312 [0.7814, 0.8757] | 0.7491 [0.6987, 0.7971] |
| highrank, tier 1 (logistic) | 102 | 817 | 0.5062 [0.4690, 0.5476] | 0.1691 [0.1528, 0.1868] | 0.0678 [0.0462, 0.1192] | 0.8377 [0.7895, 0.8813] | 0.7552 [0.7029, 0.8041] |
| highrank, tier 2 (logistic) | 102 | 817 | 0.5045 [0.4673, 0.5450] | 0.1683 [0.1525, 0.1860] | 0.0702 [0.0507, 0.1230] | 0.8395 [0.7912, 0.8832] | 0.7576 [0.7060, 0.8057] |
| highrank, tier 3 (logistic) | 102 | 817 | 0.5016 [0.4639, 0.5419] | 0.1672 [0.1511, 0.1848] | 0.0680 [0.0452, 0.1182] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8082] |
| highrank-dlnscal, tier 1 (logistic) | 102 | 817 | 0.4927 [0.4434, 0.5496] | 0.1652 [0.1450, 0.1880] | 0.0438 [0.0392, 0.1050] | 0.8377 [0.7895, 0.8813] | 0.7564 [0.7035, 0.8041] |
| highrank-dlnscal, tier 2 (logistic) | 102 | 817 | 0.4899 [0.4385, 0.5484] | 0.1638 [0.1435, 0.1872] | 0.0361 [0.0326, 0.1003] | 0.8395 [0.7912, 0.8832] | 0.7576 [0.7057, 0.8044] |
| highrank-dlnscal, tier 3 (logistic) | 102 | 817 | 0.4889 [0.4334, 0.5528] | 0.1626 [0.1415, 0.1869] | 0.0376 [0.0330, 0.0961] | 0.8420 [0.7950, 0.8849] | 0.7601 [0.7101, 0.8078] |
| mixed, tier 1 (logistic) | 102 | 817 | 0.5143 [0.4415, 0.5978] | 0.1720 [0.1452, 0.2032] | 0.0879 [0.0397, 0.1630] | 0.8380 [0.7886, 0.8822] | 0.7454 [0.6888, 0.7961] |
| mixed, tier 2 (logistic) | 102 | 817 | 0.5154 [0.4435, 0.6010] | 0.1722 [0.1452, 0.2044] | 0.0868 [0.0420, 0.1617] | 0.8366 [0.7864, 0.8821] | 0.7454 [0.6862, 0.7959] |
| mixed, tier 3 (lgbm) | 102 | 817 | 0.5271 [0.4504, 0.6171] | 0.1752 [0.1469, 0.2078] | 0.0873 [0.0467, 0.1615] | 0.8303 [0.7814, 0.8742] | 0.7319 [0.6744, 0.7846] |

Recipes: `dlns` = DLNS only (fit DLNS train, calibrate DLNS val); `highrank` = ranked only (fit + calibrate on Eternus; zero pro games seen); `highrank-dlnscal` = ranked fit, Platt recalibrated on DLNS train; `mixed` = ranked train + DLNS train (50 % weight each), calibrate DLNS val.

![Log loss by recipe on the DLNS test split](dlns-test-recipes.png)

## 3. Model selection (DLNS validation split only)

| recipe | tier 1 | tier 2 | tier 3 | mean |  |
|---|---|---|---|---|---|
| dlns | 0.4903 | 0.4955 | 0.4881 | 0.4913 |  |
| highrank | 0.5069 | 0.5072 | 0.4992 | 0.5044 |  |
| highrank-dlnscal | 0.4870 | 0.4860 | 0.4775 | 0.4835 |  |
| mixed | 0.4736 | 0.4766 | 0.4649 | 0.4717 | **selected** |

The production recipe is the one with the lowest mean validation log loss over tiers 1-3: **`mixed`**. Caveat: `dlns` and `mixed` are calibrated on this same validation split (two Platt parameters at most), `highrank-dlnscal` on DLNS train and `highrank` on ranked validation, so the comparison slightly favours the first two. The test split played no part.

Model family per tier (log loss on the recipe's selection split):

| recipe | tier | logistic | LightGBM | chosen |
|---|---|---|---|---|
| dlns | 1 | 0.4903 | 0.4951 | logistic |
| dlns | 2 | 0.4955 | 0.4948 | logistic |
| dlns | 3 | 0.4881 | 0.4888 | logistic |
| highrank | 1 | 0.5819 | 0.5819 | logistic |
| highrank | 2 | 0.5794 | 0.5806 | logistic |
| highrank | 3 | 0.5716 | 0.5725 | logistic |
| highrank-dlnscal | 1 | 0.4870 | 0.4882 | logistic |
| highrank-dlnscal | 2 | 0.4860 | 0.4875 | logistic |
| highrank-dlnscal | 3 | 0.4775 | 0.4781 | logistic |
| mixed | 1 | 0.4736 | 0.4754 | logistic |
| mixed | 2 | 0.4766 | 0.4753 | logistic |
| mixed | 3 | 0.4686 | 0.4649 | lgbm |

Paired difference in log loss on the DLNS test split (negative = selected is better; an interval containing 0 means the data cannot tell the two apart):

| comparison | tier | log loss difference, 95 % interval |
|---|---|---|
| `mixed` minus `dlns` | 1 | +0.0205 [-0.0078, +0.0506] |
| `mixed` minus `dlns` | 3 | +0.0231 [-0.0081, +0.0591] |
| `mixed` minus `highrank` | 1 | +0.0082 [-0.0366, +0.0588] |
| `mixed` minus `highrank` | 3 | +0.0255 [-0.0224, +0.0813] |
| `mixed` minus `highrank-dlnscal` | 1 | +0.0216 [-0.0121, +0.0584] |
| `mixed` minus `highrank-dlnscal` | 3 | +0.0382 [+0.0051, +0.0751] |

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
| DLNS-only model on Eternus test, tier 1 | 2929 | 22455 | 0.6156 [0.6015, 0.6293] | 0.2121 [0.2067, 0.2173] | 0.0836 [0.0745, 0.0930] | 0.7444 [0.7346, 0.7552] | 0.6710 [0.6613, 0.6809] |
| DLNS-only model on Eternus test, tier 2 | 2929 | 22455 | 0.6029 [0.5887, 0.6162] | 0.2079 [0.2025, 0.2130] | 0.0683 [0.0591, 0.0783] | 0.7472 [0.7366, 0.7586] | 0.6722 [0.6623, 0.6826] |
| DLNS-only model on Eternus test, tier 3 | 2929 | 22455 | 0.6006 [0.5865, 0.6146] | 0.2070 [0.2017, 0.2124] | 0.0729 [0.0645, 0.0834] | 0.7513 [0.7402, 0.7624] | 0.6741 [0.6637, 0.6844] |

The ranked-only model never saw a professional game, so all 548 DLNS games are out of sample for it. Platt slope of the ranked scores when recalibrated on DLNS train (1.0 = already calibrated for pro play; above 1 = ranked-trained scores are under-confident for pro games): tier 1: 1.38, tier 2: 1.43, tier 3: 1.54.

### Strictly chronological variant

Above, the ranked models were fitted on ranked games that are mostly later than the DLNS test games. No label can leak (ranked and private-lobby matches are disjoint), but those models have seen later game versions. Here the cut is the ranked season boundary 2026-11-05 00:00 UTC: ranked models are fitted only on the 14390 Eternus matches before it (last one 2026-11-04 23:59), DLNS recalibration and the DLNS-only model use only DLNS games before it, and the test set is the 43 DLNS matches after it. Small test set, wide intervals.

| model (tested on DLNS games after the cut) | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| strict dlns, tier 1 (logistic) | 43 | 342 | 0.5048 [0.3838, 0.6481] | 0.1641 [0.1222, 0.2120] | 0.0524 [0.0497, 0.1491] | 0.8349 [0.7415, 0.9149] | 0.7719 [0.6971, 0.8406] |
| strict dlns, tier 2 (logistic) | 43 | 342 | 0.5109 [0.3933, 0.6523] | 0.1673 [0.1258, 0.2164] | 0.0468 [0.0439, 0.1458] | 0.8286 [0.7299, 0.9140] | 0.7573 [0.6802, 0.8308] |
| strict dlns, tier 3 (logistic) | 43 | 342 | 0.5057 [0.4028, 0.6257] | 0.1673 [0.1294, 0.2100] | 0.0482 [0.0511, 0.1473] | 0.8299 [0.7375, 0.9108] | 0.7485 [0.6723, 0.8226] |
| strict highrank, tier 1 (logistic) | 43 | 342 | 0.5118 [0.4414, 0.5928] | 0.1702 [0.1411, 0.2025] | 0.0985 [0.0706, 0.1728] | 0.8370 [0.7480, 0.9127] | 0.7836 [0.7122, 0.8512] |
| strict highrank, tier 2 (logistic) | 43 | 342 | 0.5106 [0.4382, 0.5944] | 0.1698 [0.1398, 0.2034] | 0.0896 [0.0653, 0.1689] | 0.8358 [0.7458, 0.9140] | 0.7749 [0.7000, 0.8444] |
| strict highrank, tier 3 (logistic) | 43 | 342 | 0.5040 [0.4344, 0.5841] | 0.1676 [0.1393, 0.2007] | 0.0863 [0.0600, 0.1672] | 0.8433 [0.7566, 0.9192] | 0.7749 [0.7011, 0.8450] |
| strict highrank-dlnscal, tier 1 (logistic) | 43 | 342 | 0.5020 [0.4085, 0.6116] | 0.1658 [0.1308, 0.2058] | 0.0597 [0.0534, 0.1498] | 0.8370 [0.7480, 0.9127] | 0.7719 [0.6971, 0.8406] |
| strict highrank-dlnscal, tier 2 (logistic) | 43 | 342 | 0.5008 [0.4023, 0.6146] | 0.1654 [0.1286, 0.2066] | 0.0692 [0.0577, 0.1561] | 0.8358 [0.7458, 0.9140] | 0.7661 [0.6895, 0.8358] |
| strict highrank-dlnscal, tier 3 (logistic) | 43 | 342 | 0.4934 [0.3918, 0.6130] | 0.1620 [0.1252, 0.2050] | 0.0617 [0.0516, 0.1473] | 0.8433 [0.7566, 0.9192] | 0.7719 [0.7000, 0.8393] |
| strict mixed, tier 1 (logistic) | 43 | 342 | 0.5041 [0.3873, 0.6450] | 0.1642 [0.1234, 0.2102] | 0.0513 [0.0477, 0.1443] | 0.8357 [0.7460, 0.9135] | 0.7690 [0.6925, 0.8389] |
| strict mixed, tier 2 (logistic) | 43 | 342 | 0.5039 [0.3856, 0.6455] | 0.1646 [0.1233, 0.2126] | 0.0567 [0.0505, 0.1470] | 0.8350 [0.7413, 0.9167] | 0.7632 [0.6831, 0.8338] |
| strict mixed, tier 3 (logistic) | 43 | 342 | 0.4968 [0.3894, 0.6261] | 0.1627 [0.1239, 0.2081] | 0.0559 [0.0529, 0.1537] | 0.8401 [0.7483, 0.9208] | 0.7632 [0.6868, 0.8348] |

## 5. High-rank games: Eternus test split

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| baseline: constant 50 % | 2929 | 22455 | 0.6931 [0.6931, 0.6931] | 0.2500 [0.2500, 0.2500] | 0.0092 [0.0006, 0.0276] | 0.5000 [0.5000, 0.5000] | 0.4908 [0.4724, 0.5091] |
| baseline: logistic(time, soul diff), ranked train | 2929 | 22455 | 0.5858 [0.5774, 0.5941] | 0.2027 [0.1993, 0.2060] | 0.0184 [0.0135, 0.0261] | 0.7456 [0.7361, 0.7557] | 0.6721 [0.6624, 0.6812] |
| highrank, tier 1 | 2929 | 22455 | 0.5828 [0.5742, 0.5913] | 0.2019 [0.1982, 0.2054] | 0.0127 [0.0089, 0.0237] | 0.7470 [0.7375, 0.7576] | 0.6707 [0.6609, 0.6802] |
| highrank, tier 2 | 2929 | 22455 | 0.5804 [0.5717, 0.5890] | 0.2009 [0.1972, 0.2045] | 0.0122 [0.0085, 0.0235] | 0.7496 [0.7398, 0.7603] | 0.6730 [0.6632, 0.6831] |
| highrank, tier 3 | 2929 | 22455 | 0.5744 [0.5654, 0.5831] | 0.1987 [0.1950, 0.2023] | 0.0111 [0.0078, 0.0220] | 0.7549 [0.7452, 0.7651] | 0.6770 [0.6675, 0.6871] |
| mixed, tier 1 | 2929 | 22455 | 0.6310 [0.6151, 0.6459] | 0.2168 [0.2109, 0.2222] | 0.1021 [0.0917, 0.1130] | 0.7464 [0.7367, 0.7570] | 0.6636 [0.6540, 0.6740] |
| mixed, tier 2 | 2929 | 22455 | 0.6234 [0.6078, 0.6380] | 0.2147 [0.2088, 0.2202] | 0.0977 [0.0868, 0.1089] | 0.7491 [0.7388, 0.7604] | 0.6652 [0.6555, 0.6760] |
| mixed, tier 3 | 2929 | 22455 | 0.6162 [0.6013, 0.6302] | 0.2123 [0.2068, 0.2177] | 0.0956 [0.0848, 0.1059] | 0.7529 [0.7428, 0.7632] | 0.6675 [0.6577, 0.6776] |
| highrank-dlnscal, tier 1 | 2929 | 22455 | 0.5943 [0.5825, 0.6059] | 0.2054 [0.2008, 0.2098] | 0.0530 [0.0443, 0.0626] | 0.7470 [0.7375, 0.7576] | 0.6710 [0.6613, 0.6809] |
| highrank-dlnscal, tier 2 | 2929 | 22455 | 0.5938 [0.5816, 0.6058] | 0.2049 [0.2002, 0.2095] | 0.0551 [0.0462, 0.0647] | 0.7496 [0.7398, 0.7603] | 0.6733 [0.6636, 0.6837] |
| highrank-dlnscal, tier 3 | 2929 | 22455 | 0.5950 [0.5814, 0.6080] | 0.2043 [0.1995, 0.2089] | 0.0652 [0.0564, 0.0745] | 0.7549 [0.7452, 0.7651] | 0.6767 [0.6670, 0.6864] |
| dlns, tier 1 | 2929 | 22455 | 0.6156 [0.6015, 0.6293] | 0.2121 [0.2067, 0.2173] | 0.0836 [0.0745, 0.0930] | 0.7444 [0.7346, 0.7552] | 0.6710 [0.6613, 0.6809] |
| dlns, tier 2 | 2929 | 22455 | 0.6029 [0.5887, 0.6162] | 0.2079 [0.2025, 0.2130] | 0.0683 [0.0591, 0.0783] | 0.7472 [0.7366, 0.7586] | 0.6722 [0.6623, 0.6826] |
| dlns, tier 3 | 2929 | 22455 | 0.6006 [0.5865, 0.6146] | 0.2070 [0.2017, 0.2124] | 0.0729 [0.0645, 0.0834] | 0.7513 [0.7402, 0.7624] | 0.6741 [0.6637, 0.6844] |

Strict subset: test matches where every one of the 12 players has an Eternus display rank (lobby average alone admits Ascendant players, see `docs/data.md`):

| model | matches | rows | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|---|---|
| ranked-only, tier 1, all 12 players Eternus | 223 | 1724 | 0.6010 [0.5701, 0.6336] | 0.2097 [0.1964, 0.2236] | 0.0304 [0.0224, 0.0853] | 0.7255 [0.6851, 0.7647] | 0.6508 [0.6152, 0.6866] |
| ranked-only, tier 2, all 12 players Eternus | 223 | 1724 | 0.5993 [0.5668, 0.6331] | 0.2091 [0.1956, 0.2235] | 0.0364 [0.0253, 0.0859] | 0.7274 [0.6867, 0.7663] | 0.6508 [0.6125, 0.6861] |
| ranked-only, tier 3, all 12 players Eternus | 223 | 1724 | 0.5962 [0.5648, 0.6297] | 0.2082 [0.1951, 0.2222] | 0.0373 [0.0272, 0.0838] | 0.7283 [0.6877, 0.7661] | 0.6508 [0.6135, 0.6861] |

## 6. Selected model `mixed` in depth

Side advantage in its fit data: amber won 0.513 of 14005 matches (two-sided p = 0.002); a side prior is fitted.

| recipe (side-test data) | matches | amber win rate | p value |
|---|---|---|---|
| dlns | 341 | 0.560 | 0.026 |
| highrank | 13664 | 0.512 | 0.007 |
| highrank-dlnscal | 341 | 0.560 | 0.026 |
| mixed | 14005 | 0.513 | 0.002 |

### Calibration

| split | tier | ECE raw | ECE calibrated | log loss raw | log loss calibrated | Platt slope | Platt intercept |
|---|---|---|---|---|---|---|---|
| DLNS test | 1 | 0.0451 | 0.0879 | 0.4970 | 0.5143 | 1.331 | -0.409 |
| DLNS test | 2 | 0.0332 | 0.0868 | 0.4972 | 0.5154 | 1.272 | -0.399 |
| DLNS test | 3 | 0.0356 | 0.0873 | 0.5032 | 0.5271 | 1.126 | -0.391 |
| Eternus test | 1 | 0.0417 | 0.1021 | 0.5898 | 0.6310 | 1.331 | -0.409 |
| Eternus test | 2 | 0.0421 | 0.0977 | 0.5873 | 0.6234 | 1.272 | -0.399 |
| Eternus test | 3 | 0.0603 | 0.0956 | 0.5890 | 0.6162 | 1.126 | -0.391 |

![Reliability curve](reliability.png)

Reliability table, DLNS test (102 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 137 | 0.035 | 0.102 |
| 0.1-0.2 | 116 | 0.142 | 0.267 |
| 0.2-0.3 | 85 | 0.247 | 0.341 |
| 0.3-0.4 | 92 | 0.334 | 0.370 |
| 0.4-0.5 | 85 | 0.462 | 0.635 |
| 0.5-0.6 | 73 | 0.539 | 0.644 |
| 0.6-0.7 | 61 | 0.649 | 0.672 |
| 0.7-0.8 | 53 | 0.748 | 0.906 |
| 0.8-0.9 | 33 | 0.850 | 0.939 |
| 0.9-1.0 | 82 | 0.968 | 0.951 |

Reliability table, Eternus test (2929 matches), tier 3:

| bin | rows | mean predicted | observed |
|---|---|---|---|
| 0.0-0.1 | 3082 | 0.038 | 0.122 |
| 0.1-0.2 | 2804 | 0.151 | 0.341 |
| 0.2-0.3 | 2804 | 0.251 | 0.437 |
| 0.3-0.4 | 2512 | 0.337 | 0.469 |
| 0.4-0.5 | 2256 | 0.462 | 0.539 |
| 0.5-0.6 | 2237 | 0.547 | 0.585 |
| 0.6-0.7 | 1926 | 0.649 | 0.631 |
| 0.7-0.8 | 1630 | 0.751 | 0.699 |
| 0.8-0.9 | 1170 | 0.846 | 0.784 |
| 0.9-1.0 | 2034 | 0.961 | 0.935 |

### By game minute

DLNS test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 102 | 0.6848 | 0.625 | 0.6823 | 0.627 | 0.6793 | 0.617 | 0.107 |
| 6 | 102 | 0.6599 | 0.717 | 0.6552 | 0.719 | 0.6509 | 0.715 | 0.149 |
| 9 | 102 | 0.6129 | 0.757 | 0.6138 | 0.756 | 0.6271 | 0.749 | 0.197 |
| 12 | 102 | 0.5402 | 0.826 | 0.5456 | 0.823 | 0.5592 | 0.809 | 0.138 |
| 15 | 101 | 0.5123 | 0.842 | 0.5097 | 0.844 | 0.5235 | 0.835 | 0.095 |
| 20 | 101 | 0.3924 | 0.915 | 0.3975 | 0.914 | 0.4070 | 0.903 | 0.103 |
| 25 | 92 | 0.3549 | 0.924 | 0.3530 | 0.927 | 0.3868 | 0.913 | 0.088 |
| 30 | 63 | 0.3615 | 0.941 | 0.3873 | 0.923 | 0.4082 | 0.924 | 0.112 |
| 35 | 36 | 0.2246 | 0.991 | 0.2411 | 0.978 | 0.1808 | 0.988 | 0.104 |
| 40 | 12 | 0.5019 | 0.857 | 0.4818 | 0.886 | 0.6000 | 0.886 | 0.202 |
| 45 | 3 | 1.2865 | n/a | 1.1456 | n/a | 1.6402 | n/a | 0.798 |
| 50 | 1 | 0.6651 | n/a | 0.0411 | n/a | 0.0599 | n/a | 0.058 |

![Log loss by minute, DLNS test](by-minute-dlns.png)

Eternus test (one row per match still running at that minute):

| minute | rows | t1 log loss | t1 AUC | t2 log loss | t2 AUC | t3 log loss | t3 AUC | t3 ECE |
|---|---|---|---|---|---|---|---|---|
| 3 | 2929 | 0.7398 | 0.573 | 0.7367 | 0.573 | 0.7270 | 0.572 | 0.124 |
| 6 | 2929 | 0.7354 | 0.622 | 0.7292 | 0.623 | 0.7215 | 0.621 | 0.110 |
| 9 | 2927 | 0.7096 | 0.664 | 0.7039 | 0.664 | 0.7062 | 0.659 | 0.119 |
| 12 | 2927 | 0.6669 | 0.708 | 0.6631 | 0.709 | 0.6641 | 0.707 | 0.110 |
| 15 | 2922 | 0.6447 | 0.742 | 0.6351 | 0.745 | 0.6365 | 0.743 | 0.111 |
| 20 | 2857 | 0.5590 | 0.827 | 0.5526 | 0.827 | 0.5423 | 0.830 | 0.078 |
| 25 | 2554 | 0.4735 | 0.878 | 0.4617 | 0.881 | 0.4496 | 0.887 | 0.066 |
| 30 | 1596 | 0.4565 | 0.883 | 0.4396 | 0.888 | 0.4194 | 0.903 | 0.063 |
| 35 | 620 | 0.4951 | 0.851 | 0.4830 | 0.860 | 0.4473 | 0.885 | 0.069 |
| 40 | 166 | 0.4836 | 0.847 | 0.4460 | 0.882 | 0.3860 | 0.915 | 0.092 |
| 45 | 26 | 0.5147 | 0.824 | 0.5633 | 0.836 | 0.5237 | 0.830 | 0.208 |
| 50 | 2 | 0.3891 | 1.000 | 0.1399 | 1.000 | 0.4100 | 1.000 | 0.297 |

![Log loss by minute, Eternus test](by-minute-highrank.png)

### By gameplay patch

Eternus test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-11-30-6890 | 2929 | 22455 | 0.6162 | 0.2123 | 0.0956 | 0.753 | 0.668 |

DLNS test, tier 3:

| gameplay patch | matches | rows | log loss | Brier | ECE | AUC | accuracy |
|---|---|---|---|---|---|---|---|
| 2026-09-16-6694 | 8 | 63 | 0.5511 | 0.1751 | 0.1359 | 0.815 | 0.714 |
| 2026-09-29-6712 | 28 | 220 | 0.4602 | 0.1558 | 0.0459 | 0.854 | 0.750 |
| 2026-10-16-6790 | 6 | 53 | 0.4299 | 0.1453 | 0.1138 | 0.906 | 0.792 |
| 2026-10-20-6801 | 13 | 103 | 0.6883 | 0.2301 | 0.2379 | 0.800 | 0.660 |
| 2026-10-30-6826 | 6 | 52 | 0.6099 | 0.2139 | 0.1486 | 0.750 | 0.692 |
| 2026-11-04-6851 | 26 | 207 | 0.5525 | 0.1799 | 0.1225 | 0.833 | 0.734 |
| 2026-11-30-6890 | 15 | 119 | 0.4613 | 0.1520 | 0.1119 | 0.846 | 0.756 |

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
| clean, tier 3 | 0.5271 | 0.1752 | 0.0873 | 0.8303 | 0.7319 |
| clean, tier 2 | 0.5154 | 0.1722 | 0.0868 | 0.8366 | 0.7454 |
| clean, tier 1 | 0.5143 | 0.1720 | 0.0879 | 0.8380 | 0.7454 |
| clean, tier 0 | 0.6936 | 0.2502 | 0.0147 | 0.5000 | 0.4982 |
| souls_round_1k, tier 3 | 0.5263 | 0.1753 | 0.0848 | 0.8298 | 0.7368 |
| souls_round_1k, tier 2 | 0.5163 | 0.1728 | 0.0848 | 0.8352 | 0.7381 |
| souls_round_1k, tier 1 | 0.5150 | 0.1723 | 0.0861 | 0.8367 | 0.7417 |
| souls_pm5, tier 3 | 0.5535 | 0.1826 | 0.0847 | 0.8173 | 0.7295 |
| souls_pm5, tier 2 | 0.5439 | 0.1811 | 0.0909 | 0.8196 | 0.7454 |
| souls_pm5, tier 1 | 0.5513 | 0.1834 | 0.0874 | 0.8159 | 0.7356 |
| kills_pm1, tier 3 | 0.5268 | 0.1752 | 0.0847 | 0.8296 | 0.7295 |
| kills_pm1, tier 2 | 0.5156 | 0.1723 | 0.0867 | 0.8364 | 0.7430 |
| alive_unknown_6, tier 3 | 0.5254 | 0.1746 | 0.0862 | 0.8317 | 0.7344 |
| alive_unknown_6, tier 2 | 0.5149 | 0.1720 | 0.0884 | 0.8378 | 0.7454 |

Eternus test (2929 matches, 22455 rows):

| input | log loss | Brier | ECE | ROC-AUC | accuracy |
|---|---|---|---|---|---|
| clean, tier 3 | 0.6162 | 0.2123 | 0.0956 | 0.7529 | 0.6675 |
| clean, tier 2 | 0.6234 | 0.2147 | 0.0977 | 0.7491 | 0.6652 |
| clean, tier 1 | 0.6310 | 0.2168 | 0.1021 | 0.7464 | 0.6636 |
| clean, tier 0 | 0.6930 | 0.2499 | 0.0037 | 0.5000 | 0.5092 |
| souls_round_1k, tier 3 | 0.6181 | 0.2130 | 0.0966 | 0.7519 | 0.6666 |
| souls_round_1k, tier 2 | 0.6254 | 0.2154 | 0.0976 | 0.7477 | 0.6655 |
| souls_round_1k, tier 1 | 0.6331 | 0.2175 | 0.1027 | 0.7449 | 0.6630 |
| souls_pm5, tier 3 | 0.6330 | 0.2170 | 0.1019 | 0.7453 | 0.6624 |
| souls_pm5, tier 2 | 0.6451 | 0.2210 | 0.1101 | 0.7385 | 0.6591 |
| souls_pm5, tier 1 | 0.6610 | 0.2252 | 0.1161 | 0.7325 | 0.6554 |
| kills_pm1, tier 3 | 0.6163 | 0.2124 | 0.0963 | 0.7529 | 0.6684 |
| kills_pm1, tier 2 | 0.6234 | 0.2146 | 0.0977 | 0.7491 | 0.6660 |
| alive_unknown_6, tier 3 | 0.6194 | 0.2133 | 0.0969 | 0.7510 | 0.6663 |
| alive_unknown_6, tier 2 | 0.6239 | 0.2150 | 0.0960 | 0.7476 | 0.6626 |

## 7. Inference latency

`model.predict(features)` on one feature mapping, arm64 CPU, Python 3.12.7, single thread, model loaded from disk (`v1`); the saved model reproduces the in-memory predictions to 1e-9.

| tier used | calls | median ms | p99 ms | max ms |
|---|---|---|---|---|
| 0 | 1500 | 0.005 | 0.044 | 0.194 |
| 1 | 1500 | 0.018 | 0.069 | 0.183 |
| 2 | 1500 | 0.029 | 0.071 | 0.132 |
| 3 | 1500 | 0.327 | 1.261 | 8.494 |

# Significance tests (flow time, one value per run)

76 comparisons. Welch t test and Mann-Whitney U, two sided. Holm adjusted over all 76.
Verdict = Holm adjusted Welch p < 0.05. Both tests are Holm adjusted (Holm p and Holm MW p columns).
With 5 runs per setup no Holm adjusted Mann-Whitney p can be below 0.05 (smallest possible is about 0.6).
Negative diff = the first arm is faster.

## eksB (3 equal nodes, 5 runs)

| Scenario | Compare | n | Means (s) | Diff | Welch p | Holm p | MW p | Holm MW p | Cohen d | Cliff | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| competitive L3 | K0 vs K1 | 5/5 | 95.08 vs 96.36 | -1.28 s (-1.3%) | 0.0025 | 0.1555 | 0.0079 | 0.6032 | -3.43 | -1.0 | significant before correction only |
| competitive L3 | K0 vs K2 | 5/5 | 95.08 vs 95.88 | -0.8 s (-0.8%) | 0.0013 | 0.0829 | 0.0119 | 0.8109 | -3.26 | -1.0 | significant before correction only |
| competitive L3 | K0 vs K3 | 5/5 | 95.08 vs 96.66 | -1.58 s (-1.6%) | 0.0103 | 0.6404 | 0.0278 | 1.0 | -2.69 | -0.88 | significant before correction only |
| competitive L3 | K0 vs K3q | 5/5 | 95.08 vs 96.69 | -1.61 s (-1.7%) | 0.0009 | 0.0602 | 0.0079 | 0.6032 | -4.28 | -1.0 | significant before correction only |
| competitive L3 | K1 vs K2 | 5/5 | 96.36 vs 95.88 | +0.48 s (+0.5%) | 0.1038 | 1.0 | 0.1719 | 1.0 | 1.2 | 0.56 | no significant difference |
| competitive L3 | K1 vs K3 | 5/5 | 96.36 vs 96.66 | -0.3 s (-0.3%) | 0.4959 | 1.0 | 0.1508 | 1.0 | -0.46 | -0.6 | no significant difference |
| competitive L3 | K2 vs K3 | 5/5 | 95.88 vs 96.66 | -0.78 s (-0.8%) | 0.0966 | 1.0 | 0.1425 | 1.0 | -1.29 | -0.6 | no significant difference |
| competitive L3 | K3 vs K3q | 5/5 | 96.66 vs 96.69 | -0.02 s (-0.0%) | 0.9638 | 1.0 | 1.0 | 1.0 | -0.03 | 0.04 | no significant difference |
| competitive conflict | K0 vs K1 | 5/5 | 14.78 vs 16.1 | -1.33 s (-8.2%) | 0.0005 | 0.0354 | 0.0079 | 0.6032 | -4.53 | -1.0 | significant (Holm Welch) |
| competitive conflict | K0 vs K2 | 5/5 | 14.78 vs 15.74 | -0.96 s (-6.1%) | 0.001 | 0.0649 | 0.0119 | 0.8109 | -3.73 | -1.0 | significant before correction only |
| competitive conflict | K0 vs K3 | 5/5 | 14.78 vs 16.18 | -1.4 s (-8.7%) | 0.0003 | 0.0228 | 0.0079 | 0.6032 | -4.89 | -1.0 | significant (Holm Welch) |
| competitive conflict | K0 vs K3q | 5/5 | 14.78 vs 16.14 | -1.37 s (-8.5%) | 0.0008 | 0.0578 | 0.0079 | 0.6032 | -4.27 | -1.0 | significant before correction only |
| competitive conflict | K1 vs K2 | 5/5 | 16.1 vs 15.74 | +0.36 s (+2.3%) | 0.1433 | 1.0 | 0.1679 | 1.0 | 1.03 | 0.56 | no significant difference |
| competitive conflict | K1 vs K3 | 5/5 | 16.1 vs 16.18 | -0.08 s (-0.5%) | 0.7424 | 1.0 | 0.6742 | 1.0 | -0.22 | -0.2 | no significant difference |
| competitive conflict | K2 vs K3 | 5/5 | 15.74 vs 16.18 | -0.44 s (-2.7%) | 0.0795 | 1.0 | 0.1388 | 1.0 | -1.27 | -0.6 | no significant difference |
| competitive conflict | K3 vs K3q | 5/5 | 16.18 vs 16.14 | +0.04 s (+0.2%) | 0.8764 | 1.0 | 0.8413 | 1.0 | 0.1 | 0.12 | no significant difference |
| moderate L3 | K0 vs K1 | 5/5 | 86.75 vs 87.76 | -1.01 s (-1.2%) | 0.0308 | 1.0 | 0.0556 | 1.0 | -1.76 | -0.76 | significant before correction only |
| moderate L3 | K0 vs K2 | 5/5 | 86.75 vs 87.54 | -0.79 s (-0.9%) | 0.2014 | 1.0 | 0.1508 | 1.0 | -0.93 | -0.6 | no significant difference |
| moderate L3 | K0 vs K3 | 5/5 | 86.75 vs 87.94 | -1.19 s (-1.4%) | 0.0273 | 1.0 | 0.0465 | 1.0 | -1.86 | -0.8 | significant before correction only |
| moderate L3 | K0 vs K3q | 5/5 | 86.75 vs 87.89 | -1.14 s (-1.3%) | 0.001 | 0.0682 | 0.0079 | 0.6032 | -3.48 | -1.0 | significant before correction only |
| moderate L3 | K1 vs K2 | 5/5 | 87.76 vs 87.54 | +0.22 s (+0.3%) | 0.7244 | 1.0 | 0.6905 | 1.0 | 0.23 | 0.2 | no significant difference |
| moderate L3 | K1 vs K3 | 5/5 | 87.76 vs 87.94 | -0.18 s (-0.2%) | 0.7131 | 1.0 | 0.5476 | 1.0 | -0.24 | -0.28 | no significant difference |
| moderate L3 | K2 vs K3 | 5/5 | 87.54 vs 87.94 | -0.41 s (-0.5%) | 0.5371 | 1.0 | 0.5476 | 1.0 | -0.41 | -0.28 | no significant difference |
| moderate L3 | K3 vs K3q | 5/5 | 87.94 vs 87.89 | +0.05 s (+0.1%) | 0.9015 | 1.0 | 0.7533 | 1.0 | 0.08 | 0.16 | no significant difference |
| moderate conflict | K0 vs K1 | 5/5 | 14.7 vs 15.64 | -0.95 s (-6.1%) | 0.1191 | 1.0 | 0.0952 | 1.0 | -1.13 | -0.68 | no significant difference |
| moderate conflict | K0 vs K2 | 5/5 | 14.7 vs 15.65 | -0.96 s (-6.1%) | 0.0999 | 1.0 | 0.0317 | 1.0 | -1.28 | -0.84 | no significant difference |
| moderate conflict | K0 vs K3 | 5/5 | 14.7 vs 16.05 | -1.36 s (-8.5%) | 0.0359 | 1.0 | 0.0079 | 0.6032 | -1.85 | -1.0 | significant before correction only |
| moderate conflict | K0 vs K3q | 5/5 | 14.7 vs 16.0 | -1.3 s (-8.1%) | 0.0424 | 1.0 | 0.0079 | 0.6032 | -1.8 | -1.0 | significant before correction only |
| moderate conflict | K1 vs K2 | 5/5 | 15.64 vs 15.65 | -0.01 s (-0.0%) | 0.9883 | 1.0 | 0.6905 | 1.0 | -0.01 | 0.2 | no significant difference |
| moderate conflict | K1 vs K3 | 5/5 | 15.64 vs 16.05 | -0.41 s (-2.6%) | 0.2484 | 1.0 | 0.2222 | 1.0 | -0.82 | -0.52 | no significant difference |
| moderate conflict | K2 vs K3 | 5/5 | 15.65 vs 16.05 | -0.4 s (-2.5%) | 0.0686 | 1.0 | 0.0749 | 1.0 | -1.33 | -0.72 | no significant difference |
| moderate conflict | K3 vs K3q | 5/5 | 16.05 vs 16.0 | +0.06 s (+0.4%) | 0.7082 | 1.0 | 0.6905 | 1.0 | 0.25 | 0.2 | no significant difference |

## eksC (3 equal nodes, relaxed, 3 runs)

| Scenario | Compare | n | Means (s) | Diff | Welch p | Holm p | MW p | Holm MW p | Cohen d | Cliff | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| relaxed L1 | K0 vs K1 | 3/3 | 0.97 vs 2.15 | -1.18 s (-55.0%) | 0.0006 | 0.0448 | 0.1 | 1.0 | -10.96 | -1.0 | significant (Holm Welch) |
| relaxed L1 | K0 vs K2 | 3/3 | 0.97 vs 2.15 | -1.18 s (-55.0%) | 0.0001 | 0.0049 | 0.0765 | 1.0 | -14.49 | -1.0 | significant (Holm Welch) |
| relaxed L1 | K0 vs K3 | 3/3 | 0.97 vs 2.08 | -1.12 s (-53.6%) | 0.0001 | 0.0046 | 0.0765 | 1.0 | -16.49 | -1.0 | significant (Holm Welch) |
| relaxed L1 | K1 vs K2 | 3/3 | 2.15 vs 2.15 | +0.0 s (+0.0%) | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.0 | no significant difference |
| relaxed L1 | K1 vs K3 | 3/3 | 2.15 vs 2.08 | +0.07 s (+3.2%) | 0.4873 | 1.0 | 0.6428 | 1.0 | 0.65 | 0.33 | no significant difference |
| relaxed L1 | K2 vs K3 | 3/3 | 2.15 vs 2.08 | +0.07 s (+3.2%) | 0.3379 | 1.0 | 0.3458 | 1.0 | 0.91 | 0.56 | no significant difference |
| relaxed L2 | K0 vs K1 | 3/3 | 9.77 vs 10.6 | -0.83 s (-7.9%) | 0.0786 | 1.0 | 0.1 | 1.0 | -2.48 | -1.0 | no significant difference |
| relaxed L2 | K0 vs K2 | 3/3 | 9.77 vs 9.95 | -0.18 s (-1.8%) | 0.3612 | 1.0 | 0.5066 | 1.0 | -0.88 | -0.44 | no significant difference |
| relaxed L2 | K0 vs K3 | 3/3 | 9.77 vs 10.2 | -0.43 s (-4.2%) | 0.3932 | 1.0 | 0.7 | 1.0 | -0.87 | -0.33 | no significant difference |
| relaxed L2 | K1 vs K2 | 3/3 | 10.6 vs 9.95 | +0.65 s (+6.5%) | 0.1176 | 1.0 | 0.2 | 1.0 | 1.74 | 0.78 | no significant difference |
| relaxed L2 | K1 vs K3 | 3/3 | 10.6 vs 10.2 | +0.4 s (+3.9%) | 0.4586 | 1.0 | 0.4 | 1.0 | 0.68 | 0.56 | no significant difference |
| relaxed L2 | K2 vs K3 | 3/3 | 9.95 vs 10.2 | -0.25 s (-2.5%) | 0.6073 | 1.0 | 0.7 | 1.0 | -0.48 | -0.33 | no significant difference |
| relaxed L3 | K0 vs K1 | 3/3 | 63.97 vs 64.75 | -0.78 s (-1.2%) | 0.0725 | 1.0 | 0.1 | 1.0 | -1.98 | -1.0 | no significant difference |
| relaxed L3 | K0 vs K2 | 3/3 | 63.97 vs 64.47 | -0.5 s (-0.8%) | 0.2476 | 1.0 | 0.4 | 1.0 | -1.11 | -0.56 | no significant difference |
| relaxed L3 | K0 vs K3 | 3/3 | 63.97 vs 64.48 | -0.52 s (-0.8%) | 0.1418 | 1.0 | 0.2 | 1.0 | -1.62 | -0.78 | no significant difference |
| relaxed L3 | K1 vs K2 | 3/3 | 64.75 vs 64.47 | +0.28 s (+0.4%) | 0.4811 | 1.0 | 1.0 | 1.0 | 0.64 | 0.11 | no significant difference |
| relaxed L3 | K1 vs K3 | 3/3 | 64.75 vs 64.48 | +0.27 s (+0.4%) | 0.3721 | 1.0 | 0.8248 | 1.0 | 0.85 | 0.22 | no significant difference |
| relaxed L3 | K2 vs K3 | 3/3 | 64.47 vs 64.48 | -0.02 s (-0.0%) | 0.9608 | 1.0 | 0.7 | 1.0 | -0.04 | 0.33 | no significant difference |

## E4 (3 equal nodes, load change, 8 runs)

| Scenario | Compare | n | Means (s) | Diff | Welch p | Holm p | MW p | Holm MW p | Cohen d | Cliff | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| moderate shift | K0 vs K1 | 8/8 | 58.74 vs 59.28 | -0.54 s (-0.9%) | 0.6371 | 1.0 | 0.1605 | 1.0 | -0.24 | -0.44 | no significant difference |
| moderate shift | K0 vs K2 | 8/8 | 58.74 vs 59.06 | -0.32 s (-0.5%) | 0.7689 | 1.0 | 0.0829 | 1.0 | -0.15 | -0.53 | no significant difference |
| moderate shift | K0 vs K3 | 8/8 | 58.74 vs 59.47 | -0.73 s (-1.2%) | 0.5232 | 1.0 | 0.065 | 1.0 | -0.33 | -0.56 | no significant difference |
| moderate shift | K0 vs K3q | 8/8 | 58.74 vs 58.64 | +0.1 s (+0.2%) | 0.9249 | 1.0 | 0.1304 | 1.0 | 0.05 | -0.47 | no significant difference |
| moderate shift | K1 vs K2 | 8/8 | 59.28 vs 59.06 | +0.23 s (+0.4%) | 0.7023 | 1.0 | 0.674 | 1.0 | 0.2 | 0.14 | no significant difference |
| moderate shift | K1 vs K3 | 8/8 | 59.28 vs 59.47 | -0.19 s (-0.3%) | 0.7828 | 1.0 | 0.8785 | 1.0 | -0.14 | -0.06 | no significant difference |
| moderate shift | K2 vs K3 | 8/8 | 59.06 vs 59.47 | -0.42 s (-0.7%) | 0.471 | 1.0 | 0.713 | 1.0 | -0.37 | -0.12 | no significant difference |
| moderate shift | K3 vs K3q | 8/8 | 59.47 vs 58.64 | +0.83 s (+1.4%) | 0.1371 | 1.0 | 0.2476 | 1.0 | 0.81 | 0.36 | no significant difference |

## eksH (6 mixed nodes, 5 runs, 2 clusters)

| Scenario | Compare | n | Means (s) | Diff | Welch p | Holm p | MW p | Holm MW p | Cohen d | Cliff | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| relaxed L3 | K0 vs K1 | 5/5 | 60.89 vs 61.83 | -0.93 s (-1.5%) | 0.3181 | 1.0 | 0.1425 | 1.0 | -0.71 | -0.6 | no significant difference |
| relaxed L3 | K0 vs K2 | 5/5 | 60.89 vs 61.58 | -0.69 s (-1.1%) | 0.4452 | 1.0 | 0.1412 | 1.0 | -0.53 | -0.6 | no significant difference |
| relaxed L3 | K0 vs K3 | 5/5 | 60.89 vs 61.55 | -0.65 s (-1.1%) | 0.5621 | 1.0 | 0.0937 | 1.0 | -0.38 | -0.68 | no significant difference |
| relaxed L3 | K1 vs K2 | 5/5 | 61.83 vs 61.58 | +0.25 s (+0.4%) | 0.2754 | 1.0 | 0.2948 | 1.0 | 0.76 | 0.44 | no significant difference |
| relaxed L3 | K1 vs K3 | 5/5 | 61.83 vs 61.55 | +0.28 s (+0.5%) | 0.7195 | 1.0 | 0.1508 | 1.0 | 0.24 | 0.6 | no significant difference |
| relaxed L3 | K2 vs K3 | 5/5 | 61.58 vs 61.55 | +0.03 s (+0.1%) | 0.9633 | 1.0 | 0.1425 | 1.0 | 0.03 | 0.6 | no significant difference |
| relaxed conflict | K0 vs K1 | 5/5 | 8.66 vs 9.33 | -0.67 s (-7.2%) | 0.4196 | 1.0 | 0.8413 | 1.0 | -0.55 | -0.12 | no significant difference |
| relaxed conflict | K0 vs K2 | 5/5 | 8.66 vs 9.02 | -0.36 s (-4.0%) | 0.5899 | 1.0 | 1.0 | 1.0 | -0.36 | -0.04 | no significant difference |
| relaxed conflict | K0 vs K3 | 5/5 | 8.66 vs 8.9 | -0.24 s (-2.8%) | 0.581 | 1.0 | 1.0 | 1.0 | -0.37 | 0.0 | no significant difference |
| relaxed conflict | K1 vs K2 | 5/5 | 9.33 vs 9.02 | +0.31 s (+3.5%) | 0.7198 | 1.0 | 0.4206 | 1.0 | 0.24 | 0.36 | no significant difference |
| relaxed conflict | K1 vs K3 | 5/5 | 9.33 vs 8.9 | +0.43 s (+4.8%) | 0.5651 | 1.0 | 0.7533 | 1.0 | 0.39 | -0.16 | no significant difference |
| relaxed conflict | K2 vs K3 | 5/5 | 9.02 vs 8.9 | +0.12 s (+1.3%) | 0.8355 | 1.0 | 0.3095 | 1.0 | 0.14 | -0.44 | no significant difference |
| relaxed shift | K0 vs K1 | 5/5 | 35.09 vs 44.44 | -9.34 s (-21.0%) | 0.0018 | 0.1169 | 0.0119 | 0.8109 | -4.6 | -1.0 | significant before correction only |
| relaxed shift | K0 vs K2 | 5/5 | 35.09 vs 41.97 | -6.87 s (-16.4%) | 0.0 | 0.0 | 0.0119 | 0.8109 | -24.03 | -1.0 | significant (Holm Welch) |
| relaxed shift | K0 vs K3 | 5/5 | 35.09 vs 42.02 | -6.93 s (-16.5%) | 0.0003 | 0.0222 | 0.0119 | 0.8109 | -7.01 | -1.0 | significant (Holm Welch) |
| relaxed shift | K1 vs K2 | 5/5 | 44.44 vs 41.97 | +2.47 s (+5.9%) | 0.1255 | 1.0 | 0.6905 | 1.0 | 1.21 | 0.2 | no significant difference |
| relaxed shift | K1 vs K3 | 5/5 | 44.44 vs 42.02 | +2.42 s (+5.8%) | 0.1418 | 1.0 | 0.4206 | 1.0 | 1.08 | 0.36 | no significant difference |
| relaxed shift | K2 vs K3 | 5/5 | 41.97 vs 42.02 | -0.05 s (-0.1%) | 0.9351 | 1.0 | 0.1508 | 1.0 | -0.05 | -0.6 | no significant difference |

# Pilot report: eksH

60 runs (60 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| relaxed L3 | 60.9 ± 1.8 | 61.8 ± 0.4 | 61.6 ± 0.2 | 61.5 ± 1.6 | -0.4% noise | -0.5% noise | -0.1% noise | K3 +1.1% noise |
| relaxed conflict | 8.7 ± 0.9 | 9.3 ± 1.5 | 9.0 ± 1.1 | 8.9 ± 0.3 | -3.4% noise | -4.6% noise | -1.3% noise | K3 +2.8% noise |
| relaxed shift | 35.1 ± 0.2 | 44.4 ± 2.9 | 42.0 ± 0.4 | 42.0 ± 1.4 | -5.6% noise | -5.4% noise | +0.1% noise | K2 +19.6% clear |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| relaxed L3 | K0 | 5 | 60.9 | 68.2 | 1.2 | 2.2 | 71.0 | 33.8 | 0.03 | - | 0.0 | 0.58 | 0.18 | 0.20 | 0.0 | - | 0.0 |
| relaxed L3 | K1 | 5 | 61.8 | 69.0 | 2.4 | 3.6 | 72.2 | 33.2 | 1.51 | 3.33 | 0.0 | 0.56 | 0.16 | 0.16 | 0.0 | - | 0.0 |
| relaxed L3 | K2 | 5 | 61.6 | 68.6 | 2.3 | 3.4 | 71.6 | 33.5 | 1.43 | 1.29 | 0.0 | 0.56 | 0.16 | 0.16 | 5.0 | - | 0.0 |
| relaxed L3 | K3 | 5 | 61.5 | 69.4 | 2.7 | 4.0 | 72.2 | 33.3 | 1.54 | 1.55 | 0.0 | 0.61 | 0.19 | 0.22 | 6.6 | 0.85 | 0.0 |
| relaxed conflict | K0 | 5 | 8.7 | 16.0 | 1.1 | 2.6 | 18.4 | 135.0 | 0.18 | - | 0.0 | 0.12 | 0.04 | 0.12 | 0.0 | - | 0.0 |
| relaxed conflict | K1 | 5 | 9.3 | 14.2 | 2.5 | 4.2 | 16.4 | 151.4 | 1.57 | 1.34 | 0.0 | 0.28 | 0.10 | 0.20 | 0.0 | - | 0.0 |
| relaxed conflict | K2 | 5 | 9.0 | 13.2 | 2.4 | 4.0 | 16.2 | 152.4 | 1.50 | 1.28 | 0.0 | 0.27 | 0.10 | 0.18 | 2.0 | - | 0.0 |
| relaxed conflict | K3 | 5 | 8.9 | 12.6 | 2.4 | 3.8 | 15.0 | 160.3 | 1.46 | 1.14 | 0.0 | 0.33 | 0.11 | 0.17 | 3.0 | 0.87 | 0.0 |
| relaxed shift | K0 | 5 | 35.1 | 58.4 | 4.3 | 19.4 | 102.0 | 23.5 | 3.67 | - | 0.0 | 0.23 | 0.10 | 0.17 | 0.0 | - | 0.0 |
| relaxed shift | K1 | 5 | 44.4 | 80.4 | 6.2 | 21.8 | 105.6 | 22.7 | 5.26 | 0.83 | 0.0 | 0.29 | 0.12 | 0.25 | 0.0 | - | 0.0 |
| relaxed shift | K2 | 5 | 42.0 | 73.6 | 5.9 | 21.6 | 103.4 | 23.2 | 5.11 | 0.80 | 0.0 | 0.33 | 0.13 | 0.22 | 7.0 | - | 0.0 |
| relaxed shift | K3 | 5 | 42.0 | 75.8 | 6.1 | 21.6 | 101.6 | 23.6 | 5.26 | 0.99 | 0.0 | 0.30 | 0.13 | 0.22 | 8.6 | 0.89 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- relaxed L3 K0: {"ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-44-12.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-25-140.us-west-2.compute.internal": 6}
- relaxed L3 K1: {"ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 7, "ip-192-168-44-12.us-west-2.compute.internal": 6, "ip-192-168-25-140.us-west-2.compute.internal": 6}
- relaxed L3 K2: {"ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 7, "ip-192-168-44-12.us-west-2.compute.internal": 6, "ip-192-168-25-140.us-west-2.compute.internal": 6}
- relaxed L3 K3: {"ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-44-12.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-25-140.us-west-2.compute.internal": 6}
- relaxed conflict K0: {"ip-192-168-19-156.us-west-2.compute.internal": 6, "ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 9, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-25-140.us-west-2.compute.internal": 6}
- relaxed conflict K1: {"ip-192-168-34-144.us-west-2.compute.internal": 9, "ip-192-168-86-164.us-west-2.compute.internal": 7, "ip-192-168-19-156.us-west-2.compute.internal": 5, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-25-140.us-west-2.compute.internal": 8}
- relaxed conflict K2: {"ip-192-168-34-144.us-west-2.compute.internal": 8, "ip-192-168-86-164.us-west-2.compute.internal": 8, "ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 5, "ip-192-168-44-12.us-west-2.compute.internal": 4, "ip-192-168-25-140.us-west-2.compute.internal": 8}
- relaxed conflict K3: {"ip-192-168-34-144.us-west-2.compute.internal": 7, "ip-192-168-86-164.us-west-2.compute.internal": 8, "ip-192-168-19-156.us-west-2.compute.internal": 8, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-44-12.us-west-2.compute.internal": 6, "ip-192-168-25-140.us-west-2.compute.internal": 5}
- relaxed shift K0: {"ip-192-168-86-164.us-west-2.compute.internal": 9, "ip-192-168-34-144.us-west-2.compute.internal": 9, "ip-192-168-19-156.us-west-2.compute.internal": 7, "ip-192-168-58-3.us-west-2.compute.internal": 5, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-25-140.us-west-2.compute.internal": 5}
- relaxed shift K1: {"ip-192-168-34-144.us-west-2.compute.internal": 10, "ip-192-168-86-164.us-west-2.compute.internal": 9, "ip-192-168-19-156.us-west-2.compute.internal": 6, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-25-140.us-west-2.compute.internal": 4}
- relaxed shift K2: {"ip-192-168-34-144.us-west-2.compute.internal": 9, "ip-192-168-86-164.us-west-2.compute.internal": 9, "ip-192-168-19-156.us-west-2.compute.internal": 6, "ip-192-168-58-3.us-west-2.compute.internal": 6, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-25-140.us-west-2.compute.internal": 5}
- relaxed shift K3: {"ip-192-168-19-156.us-west-2.compute.internal": 6, "ip-192-168-44-12.us-west-2.compute.internal": 5, "ip-192-168-34-144.us-west-2.compute.internal": 9, "ip-192-168-86-164.us-west-2.compute.internal": 8, "ip-192-168-58-3.us-west-2.compute.internal": 7, "ip-192-168-25-140.us-west-2.compute.internal": 5}

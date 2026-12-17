# Pilot report: eksC

36 runs (36 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| relaxed L1 | 1.0 ± 0.1 | 2.1 ± 0.1 | 2.1 ± 0.1 | 2.1 ± 0.1 | +0.0% noise | -3.1% noise | -3.1% noise | K3 +115.5% clear |
| relaxed L2 | 9.8 ± 0.1 | 10.6 ± 0.5 | 9.9 ± 0.3 | 10.2 ± 0.7 | -6.1% noise | -3.8% noise | +2.5% noise | K2 +1.9% noise |
| relaxed L3 | 64.0 ± 0.4 | 64.8 ± 0.4 | 64.5 ± 0.5 | 64.5 ± 0.2 | -0.4% noise | -0.4% noise | +0.0% noise | K2 +0.8% noise |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| relaxed L1 | K0 | 3 | 1.0 | 1.3 | 0.6 | 1.0 | 3.0 | 400.0 | 0.00 | - | 0.0 | 0.13 | 0.02 | 0.04 | 0.0 | - | 0.0 |
| relaxed L1 | K1 | 3 | 2.1 | 3.0 | 1.9 | 2.3 | 4.3 | 280.0 | 1.18 | 1.02 | 0.0 | 0.12 | 0.02 | 0.03 | 0.0 | - | 0.0 |
| relaxed L1 | K2 | 3 | 2.1 | 3.0 | 2.0 | 3.0 | 4.3 | 280.0 | 1.15 | 0.98 | 0.0 | 0.09 | 0.02 | 0.03 | 0.0 | - | 0.0 |
| relaxed L1 | K3 | 3 | 2.1 | 3.0 | 1.9 | 3.0 | 4.0 | 300.0 | 1.08 | 0.90 | 0.0 | 0.09 | 0.02 | 0.03 | 2.3 | 1.59 | 0.0 |
| relaxed L2 | K0 | 3 | 9.8 | 11.0 | 1.0 | 1.7 | 12.0 | 100.0 | 0.07 | - | 0.0 | 0.23 | 0.06 | 0.03 | 0.0 | - | 0.0 |
| relaxed L2 | K1 | 3 | 10.6 | 13.0 | 4.0 | 6.0 | 13.7 | 89.1 | 3.12 | 0.80 | 0.0 | 0.16 | 0.04 | 0.03 | 0.0 | - | 0.0 |
| relaxed L2 | K2 | 3 | 9.9 | 11.7 | 2.9 | 4.7 | 12.7 | 94.9 | 1.92 | 0.80 | 0.0 | 0.11 | 0.02 | 0.05 | 0.7 | - | 0.0 |
| relaxed L2 | K3 | 3 | 10.2 | 11.7 | 2.8 | 4.3 | 13.0 | 92.3 | 1.85 | 0.77 | 0.0 | 0.20 | 0.05 | 0.06 | 2.0 | 1.48 | 0.0 |
| relaxed L3 | K0 | 3 | 64.0 | 69.0 | 1.0 | 1.7 | 70.0 | 17.1 | 0.03 | - | 0.0 | 0.65 | 0.17 | 0.10 | 0.0 | - | 0.0 |
| relaxed L3 | K1 | 3 | 64.8 | 69.3 | 2.1 | 3.0 | 70.3 | 17.1 | 1.23 | 0.87 | 0.0 | 0.57 | 0.15 | 0.06 | 0.0 | - | 0.0 |
| relaxed L3 | K2 | 3 | 64.5 | 69.0 | 1.9 | 3.0 | 70.0 | 17.1 | 1.05 | 0.77 | 0.0 | 0.66 | 0.17 | 0.06 | 5.0 | - | 0.0 |
| relaxed L3 | K3 | 3 | 64.5 | 69.7 | 2.1 | 3.0 | 71.0 | 16.9 | 1.17 | 0.96 | 0.0 | 0.70 | 0.18 | 0.09 | 5.7 | 1.18 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- relaxed L1 K0: {"ip-192-168-24-133.us-west-2.compute.internal": 8, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 5}
- relaxed L1 K1: {"ip-192-168-24-133.us-west-2.compute.internal": 9, "ip-192-168-78-112.us-west-2.compute.internal": 6, "ip-192-168-48-70.us-west-2.compute.internal": 5}
- relaxed L1 K2: {"ip-192-168-24-133.us-west-2.compute.internal": 8, "ip-192-168-78-112.us-west-2.compute.internal": 6, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L1 K3: {"ip-192-168-24-133.us-west-2.compute.internal": 8, "ip-192-168-78-112.us-west-2.compute.internal": 6, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L2 K0: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L2 K1: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L2 K2: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L2 K3: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L3 K0: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L3 K1: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L3 K2: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}
- relaxed L3 K3: {"ip-192-168-24-133.us-west-2.compute.internal": 7, "ip-192-168-78-112.us-west-2.compute.internal": 7, "ip-192-168-48-70.us-west-2.compute.internal": 6}

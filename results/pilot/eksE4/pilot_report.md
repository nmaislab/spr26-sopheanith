# Pilot report: eksE4

32 runs (32 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| moderate shift | 58.7 ± 2.8 | 59.3 ± 1.4 | 59.1 ± 0.9 | 59.5 ± 1.3 | -0.4% noise | +0.3% noise | +0.7% noise | K2 +0.5% noise |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| moderate shift | K0 | 8 | 58.7 | 104.1 | 28.3 | 85.2 | 180.1 | 13.3 | 27.52 | - | 0.0 | 0.61 | 0.47 | 0.22 | 0.0 | - | 0.0 |
| moderate shift | K1 | 8 | 59.3 | 105.5 | 29.3 | 87.0 | 182.8 | 13.1 | 28.53 | 0.59 | 0.0 | 0.60 | 0.45 | 0.22 | 0.0 | - | 0.0 |
| moderate shift | K2 | 8 | 59.1 | 105.4 | 29.1 | 87.0 | 184.4 | 13.0 | 28.32 | 0.58 | 0.0 | 0.59 | 0.46 | 0.22 | 8.2 | - | 0.0 |
| moderate shift | K3 | 8 | 59.5 | 105.9 | 29.3 | 86.9 | 181.8 | 13.2 | 28.60 | 0.64 | 0.0 | 0.60 | 0.46 | 0.23 | 13.6 | 1.04 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- moderate shift K0: {"ip-192-168-78-112.us-west-2.compute.internal": 13, "ip-192-168-24-133.us-west-2.compute.internal": 11, "ip-192-168-48-70.us-west-2.compute.internal": 16}
- moderate shift K1: {"ip-192-168-78-112.us-west-2.compute.internal": 13, "ip-192-168-24-133.us-west-2.compute.internal": 11, "ip-192-168-48-70.us-west-2.compute.internal": 16}
- moderate shift K2: {"ip-192-168-78-112.us-west-2.compute.internal": 13, "ip-192-168-24-133.us-west-2.compute.internal": 11, "ip-192-168-48-70.us-west-2.compute.internal": 16}
- moderate shift K3: {"ip-192-168-78-112.us-west-2.compute.internal": 12, "ip-192-168-48-70.us-west-2.compute.internal": 17, "ip-192-168-24-133.us-west-2.compute.internal": 11}

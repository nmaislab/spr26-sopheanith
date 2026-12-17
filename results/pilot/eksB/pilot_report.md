# Pilot report: eksB

80 runs (80 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| moderate L3 | 86.8 ± 0.4 | 87.8 ± 0.7 | 87.5 ± 1.1 | 87.9 ± 0.8 | -0.3% noise | +0.2% noise | +0.5% noise | K2 +0.9% noise |
| moderate conflict | 14.7 ± 1.0 | 15.6 ± 0.7 | 15.7 ± 0.3 | 16.1 ± 0.3 | +0.0% noise | +2.6% noise | +2.6% noise | K1 +6.5% noise |
| competitive L3 | 95.1 ± 0.2 | 96.4 ± 0.5 | 95.9 ± 0.3 | 96.7 ± 0.8 | -0.5% noise | +0.3% noise | +0.8% noise | K2 +0.8% clear |
| competitive conflict | 14.8 ± 0.2 | 16.1 ± 0.4 | 15.7 ± 0.3 | 16.2 ± 0.4 | -2.2% noise | +0.5% noise | +2.8% noise | K2 +6.5% clear |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| moderate L3 | K0 | 5 | 86.8 | 144.8 | 43.3 | 98.4 | 149.4 | 16.1 | 42.55 | - | 0.0 | 0.74 | 0.38 | 0.25 | 0.0 | - | 0.0 |
| moderate L3 | K1 | 5 | 87.8 | 145.0 | 44.8 | 100.4 | 149.8 | 16.0 | 43.98 | 1.00 | 0.0 | 0.71 | 0.38 | 0.24 | 0.0 | - | 0.0 |
| moderate L3 | K2 | 5 | 87.5 | 145.2 | 44.7 | 100.0 | 150.2 | 16.0 | 43.90 | 0.97 | 0.0 | 0.73 | 0.38 | 0.25 | 5.2 | - | 0.0 |
| moderate L3 | K3 | 5 | 87.9 | 146.2 | 44.8 | 99.8 | 150.6 | 15.9 | 43.99 | 1.07 | 0.0 | 0.72 | 0.38 | 0.25 | 12.2 | 0.85 | 0.0 |
| moderate conflict | K0 | 5 | 14.7 | 21.4 | 5.2 | 16.0 | 26.8 | 89.6 | 4.24 | - | 0.0 | 0.64 | 0.44 | 0.22 | 0.0 | - | 0.0 |
| moderate conflict | K1 | 5 | 15.6 | 22.6 | 6.7 | 18.6 | 28.6 | 83.9 | 5.76 | 0.82 | 0.0 | 0.53 | 0.39 | 0.17 | 0.0 | - | 0.0 |
| moderate conflict | K2 | 5 | 15.7 | 22.6 | 6.5 | 18.6 | 28.6 | 84.0 | 5.62 | 0.78 | 0.0 | 0.51 | 0.38 | 0.14 | 2.6 | - | 0.0 |
| moderate conflict | K3 | 5 | 16.1 | 23.0 | 6.6 | 18.4 | 28.4 | 84.5 | 5.60 | 0.75 | 0.0 | 0.52 | 0.39 | 0.17 | 3.8 | 0.85 | 0.0 |
| competitive L3 | K0 | 5 | 95.1 | 160.4 | 62.2 | 136.8 | 169.4 | 14.2 | 61.48 | - | 0.0 | 0.78 | 0.54 | 0.28 | 0.0 | - | 0.0 |
| competitive L3 | K1 | 5 | 96.4 | 159.8 | 63.6 | 137.0 | 172.6 | 13.9 | 62.95 | 0.76 | 0.0 | 0.78 | 0.54 | 0.29 | 0.0 | - | 0.0 |
| competitive L3 | K2 | 5 | 95.9 | 159.0 | 63.4 | 136.4 | 170.0 | 14.1 | 62.60 | 0.81 | 0.0 | 0.79 | 0.54 | 0.29 | 5.2 | - | 0.0 |
| competitive L3 | K3 | 5 | 96.7 | 161.2 | 63.9 | 137.4 | 171.6 | 14.0 | 63.23 | 0.89 | 0.0 | 0.78 | 0.54 | 0.29 | 13.2 | 0.88 | 0.0 |
| competitive conflict | K0 | 5 | 14.8 | 30.4 | 8.5 | 27.0 | 34.8 | 69.0 | 7.71 | - | 0.0 | 0.76 | 0.56 | 0.29 | 0.0 | - | 0.0 |
| competitive conflict | K1 | 5 | 16.1 | 31.4 | 10.0 | 28.0 | 36.6 | 65.6 | 9.20 | 0.64 | 0.0 | 0.72 | 0.54 | 0.27 | 0.0 | - | 0.0 |
| competitive conflict | K2 | 5 | 15.7 | 31.8 | 9.8 | 28.6 | 37.0 | 64.9 | 8.95 | 0.65 | 0.0 | 0.67 | 0.53 | 0.20 | 3.2 | - | 0.0 |
| competitive conflict | K3 | 5 | 16.2 | 32.0 | 10.1 | 29.0 | 37.0 | 64.9 | 9.30 | 0.60 | 0.0 | 0.69 | 0.55 | 0.20 | 4.0 | 0.88 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- moderate L3 K0: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 12, "ip-192-168-18-96.us-west-2.compute.internal": 13}
- moderate L3 K1: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 12, "ip-192-168-18-96.us-west-2.compute.internal": 13}
- moderate L3 K2: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 12, "ip-192-168-18-96.us-west-2.compute.internal": 13}
- moderate L3 K3: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 12, "ip-192-168-18-96.us-west-2.compute.internal": 13}
- moderate conflict K0: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 14, "ip-192-168-18-96.us-west-2.compute.internal": 11}
- moderate conflict K1: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 15, "ip-192-168-18-96.us-west-2.compute.internal": 10}
- moderate conflict K2: {"ip-192-168-93-169.us-west-2.compute.internal": 16, "ip-192-168-49-82.us-west-2.compute.internal": 13, "ip-192-168-18-96.us-west-2.compute.internal": 11}
- moderate conflict K3: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 14, "ip-192-168-18-96.us-west-2.compute.internal": 11}
- competitive L3 K0: {"ip-192-168-93-169.us-west-2.compute.internal": 17, "ip-192-168-49-82.us-west-2.compute.internal": 15, "ip-192-168-18-96.us-west-2.compute.internal": 8}
- competitive L3 K1: {"ip-192-168-93-169.us-west-2.compute.internal": 17, "ip-192-168-49-82.us-west-2.compute.internal": 15, "ip-192-168-18-96.us-west-2.compute.internal": 8}
- competitive L3 K2: {"ip-192-168-49-82.us-west-2.compute.internal": 16, "ip-192-168-18-96.us-west-2.compute.internal": 8, "ip-192-168-93-169.us-west-2.compute.internal": 16}
- competitive L3 K3: {"ip-192-168-93-169.us-west-2.compute.internal": 17, "ip-192-168-49-82.us-west-2.compute.internal": 15, "ip-192-168-18-96.us-west-2.compute.internal": 8}
- competitive conflict K0: {"ip-192-168-93-169.us-west-2.compute.internal": 12, "ip-192-168-49-82.us-west-2.compute.internal": 19, "ip-192-168-18-96.us-west-2.compute.internal": 9}
- competitive conflict K1: {"ip-192-168-93-169.us-west-2.compute.internal": 14, "ip-192-168-49-82.us-west-2.compute.internal": 18, "ip-192-168-18-96.us-west-2.compute.internal": 8}
- competitive conflict K2: {"ip-192-168-93-169.us-west-2.compute.internal": 12, "ip-192-168-49-82.us-west-2.compute.internal": 18, "ip-192-168-18-96.us-west-2.compute.internal": 10}
- competitive conflict K3: {"ip-192-168-93-169.us-west-2.compute.internal": 12, "ip-192-168-49-82.us-west-2.compute.internal": 19, "ip-192-168-18-96.us-west-2.compute.internal": 9}

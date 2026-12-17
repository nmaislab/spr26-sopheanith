# Pilot report: eksB_qwen

20 runs (20 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| moderate L3 | - | - | - | 87.9 ± 0.2 | - | - | - | K3 - |
| moderate conflict | - | - | - | 16.0 ± 0.2 | - | - | - | K3 - |
| competitive L3 | - | - | - | 96.7 ± 0.5 | - | - | - | K3 - |
| competitive conflict | - | - | - | 16.1 ± 0.4 | - | - | - | K3 - |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| moderate L3 | K3 | 5 | 87.9 | 145.6 | 44.7 | 99.8 | 150.4 | 16.0 | 43.91 | 0.94 | 0.0 | 0.75 | 0.39 | 0.26 | 11.6 | 0.68 | 0.0 |
| moderate conflict | K3 | 5 | 16.0 | 23.2 | 7.0 | 19.6 | 29.8 | 80.6 | 5.97 | 0.73 | 0.0 | 0.56 | 0.40 | 0.17 | 4.2 | 0.68 | 0.0 |
| competitive L3 | K3 | 5 | 96.7 | 158.6 | 63.9 | 134.6 | 171.8 | 14.0 | 63.22 | 0.81 | 0.0 | 0.78 | 0.54 | 0.28 | 13.8 | 0.71 | 0.0 |
| competitive conflict | K3 | 5 | 16.1 | 31.4 | 10.1 | 28.2 | 37.4 | 64.3 | 9.18 | 0.64 | 0.0 | 0.69 | 0.54 | 0.22 | 4.4 | 0.83 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- moderate L3 K3: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 12, "ip-192-168-18-96.us-west-2.compute.internal": 13}
- moderate conflict K3: {"ip-192-168-93-169.us-west-2.compute.internal": 15, "ip-192-168-49-82.us-west-2.compute.internal": 15, "ip-192-168-18-96.us-west-2.compute.internal": 10}
- competitive L3 K3: {"ip-192-168-93-169.us-west-2.compute.internal": 16, "ip-192-168-49-82.us-west-2.compute.internal": 16, "ip-192-168-18-96.us-west-2.compute.internal": 8}
- competitive conflict K3: {"ip-192-168-93-169.us-west-2.compute.internal": 13, "ip-192-168-49-82.us-west-2.compute.internal": 19, "ip-192-168-18-96.us-west-2.compute.internal": 8}

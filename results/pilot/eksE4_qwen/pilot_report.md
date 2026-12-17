# Pilot report: eksE4_qwen

8 runs (8 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| moderate shift | - | - | - | 58.6 ± 0.6 | - | - | - | K3 - |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| moderate shift | K3 | 8 | 58.6 | 104.4 | 28.9 | 86.0 | 184.6 | 13.0 | 28.14 | 0.54 | 0.0 | 0.59 | 0.46 | 0.22 | 13.6 | 0.72 | 0.0 |

## Failures and problem runs

None: every run finished and every job succeeded.

## Where jobs went (run 1)

- moderate shift K3: {"ip-192-168-78-112.us-west-2.compute.internal": 13, "ip-192-168-24-133.us-west-2.compute.internal": 11, "ip-192-168-48-70.us-west-2.compute.internal": 16}

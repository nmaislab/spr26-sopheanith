# Pilot report: eksA

6 runs (6 with results). Times in seconds, mean over runs (± std). Flow = job created to finished.

## Main result: job flow time (completion time)

| Scenario | K0 | K1 | K2 | K3 | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |
|---|---|---|---|---|---|---|---|---|
| competitive L3 | 94.0 ± - | 94.3 ± - | 96.0 ± - | - | +1.8% (1 run) | - | - | K1 +0.3% (1 run) |
| competitive conflict | 14.8 ± - | 15.6 ± - | 16.1 ± - | - | +3.2% (1 run) | - | - | K1 +5.1% (1 run) |

Negative % = faster than the arm it is compared with.

## All metrics per scenario and arm

| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| competitive L3 | K0 | 1 | 94.0 | 161.0 | 61.0 | 130.0 | 167.0 | 14.4 | 60.42 | - | 0.0 | 0.78 | 0.54 | 0.30 | 0.0 | - | 0.0 |
| competitive L3 | K1 | 1 | 94.3 | 152.0 | 62.4 | 127.0 | 166.0 | 14.5 | 61.62 | 3.62 | 0.0 | 0.82 | 0.55 | 0.32 | 0.0 | - | 0.0 |
| competitive L3 | K2 | 1 | 96.0 | 155.0 | 63.4 | 136.0 | 172.0 | 14.0 | 62.67 | 4.37 | 0.0 | 0.78 | 0.54 | 0.29 | 8.0 | - | 0.0 |
| competitive conflict | K0 | 1 | 14.8 | 30.0 | 8.4 | 27.0 | 35.0 | 68.6 | 7.58 | - | 0.0 | 0.76 | 0.56 | 0.29 | 0.0 | - | 0.0 |
| competitive conflict | K1 | 1 | 15.6 | 31.0 | 9.4 | 28.0 | 37.0 | 64.9 | 8.57 | 1.51 | 0.0 | 0.65 | 0.52 | 0.20 | 0.0 | - | 0.0 |
| competitive conflict | K2 | 1 | 16.1 | 32.0 | 9.8 | 28.0 | 37.0 | 64.9 | 8.82 | 1.49 | 0.0 | 0.67 | 0.54 | 0.21 | 3.0 | - | 0.0 |

## Failures and problem runs

- competitive L3 run 1 K2: status failed, failures 0, reasons {}, error None

## Where jobs went (run 1)

- competitive L3 K0: {"ip-192-168-83-244.us-west-2.compute.internal": 18, "ip-192-168-38-44.us-west-2.compute.internal": 15, "ip-192-168-16-15.us-west-2.compute.internal": 7}
- competitive L3 K1: {"ip-192-168-83-244.us-west-2.compute.internal": 18, "ip-192-168-38-44.us-west-2.compute.internal": 15, "ip-192-168-16-15.us-west-2.compute.internal": 7}
- competitive L3 K2: {"ip-192-168-16-15.us-west-2.compute.internal": 8, "ip-192-168-83-244.us-west-2.compute.internal": 17, "ip-192-168-38-44.us-west-2.compute.internal": 15}
- competitive conflict K0: {"ip-192-168-83-244.us-west-2.compute.internal": 13, "ip-192-168-38-44.us-west-2.compute.internal": 19, "ip-192-168-16-15.us-west-2.compute.internal": 8}
- competitive conflict K1: {"ip-192-168-83-244.us-west-2.compute.internal": 13, "ip-192-168-38-44.us-west-2.compute.internal": 18, "ip-192-168-16-15.us-west-2.compute.internal": 9}
- competitive conflict K2: {"ip-192-168-83-244.us-west-2.compute.internal": 12, "ip-192-168-38-44.us-west-2.compute.internal": 19, "ip-192-168-16-15.us-west-2.compute.internal": 9}

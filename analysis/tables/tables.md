# Report tables (built by analysis/make_tables.py)

### table09_equal_nodes.csv

| Scenario | Time | K0 | K1 | K2 | K3 Ministral | K3 Qwen |
|---|---|---|---|---|---|---|
| Moderate, L3 | flow | 86.8 +/- 0.4 | 87.8 +/- 0.7 | 87.5 +/- 1.1 | 87.9 +/- 0.8 | 87.9 +/- 0.2 |
|  | after placement | 44.2 +/- 0.2 | 43.8 +/- 0.4 | 43.6 +/- 0.6 | 44.0 +/- 0.5 | 44.0 +/- 0.3 |
| Moderate, conflict | flow | 14.7 +/- 1.0 | 15.6 +/- 0.7 | 15.7 +/- 0.3 | 16.1 +/- 0.3 | 16.0 +/- 0.2 |
|  | after placement | 10.5 +/- 0.7 | 9.9 +/- 0.6 | 10.0 +/- 0.3 | 10.5 +/- 0.4 | 10.0 +/- 0.3 |
| Competitive, L3 | flow | 95.1 +/- 0.2 | 96.4 +/- 0.5 | 95.9 +/- 0.3 | 96.7 +/- 0.8 | 96.7 +/- 0.5 |
|  | after placement | 33.6 +/- 0.1 | 33.4 +/- 0.3 | 33.3 +/- 0.2 | 33.4 +/- 0.4 | 33.5 +/- 0.2 |
| Competitive, conflict | flow | 14.8 +/- 0.2 | 16.1 +/- 0.4 | 15.7 +/- 0.3 | 16.2 +/- 0.4 | 16.1 +/- 0.4 |
|  | after placement | 7.1 +/- 0.1 | 6.9 +/- 0.1 | 6.8 +/- 0.2 | 6.9 +/- 0.2 | 7.0 +/- 0.2 |

### table10_weight_writes.csv

| Scenario | K2 writes | K3 Ministral writes | K3 Qwen writes | LLM answer (s), mean of the faster model to mean of the slower model |
|---|---|---|---|---|
| Moderate, L3 | 5.2 | 12.2 | 11.6 | 0.68 to 0.85 |
| Moderate, conflict | 2.6 | 3.8 | 4.2 | 0.68 to 0.85 |
| Competitive, L3 | 5.2 | 13.2 | 13.8 | 0.71 to 0.88 |
| Competitive, conflict | 3.2 | 4.0 | 4.4 | 0.83 to 0.88 |

### table11_mixed_nodes.csv

| Workload | Time | K0 | K1 | K2 | K3 |
|---|---|---|---|---|---|
| L3 | flow | 60.9 +/- 1.8 | 61.8 +/- 0.4 | 61.6 +/- 0.2 | 61.5 +/- 1.6 |
|  | after placement | 60.9 +/- 1.8 | 60.3 +/- 0.6 | 60.1 +/- 0.2 | 60.0 +/- 1.5 |
| Conflict | flow | 8.7 +/- 0.9 | 9.3 +/- 1.5 | 9.0 +/- 1.1 | 8.9 +/- 0.3 |
|  | after placement | 8.5 +/- 0.9 | 7.8 +/- 1.3 | 7.5 +/- 1.2 | 7.4 +/- 0.4 |
| Load change | flow | 35.1 +/- 0.2 | 44.4 +/- 2.9 | 42.0 +/- 0.4 | 42.0 +/- 1.4 |
|  | after placement | 31.4 +/- 0.2 | 39.2 +/- 2.6 | 36.9 +/- 0.2 | 36.8 +/- 1.3 |

### table12b_mixed_runtime_by_node_type.csv

| Setup | Node type | SM jobs (5 runs) | Mean run time (s) | Run time range (s) | Mean CPU used (cores) |
|---|---|---|---|---|---|
| K0 default | cpu-rich | 10 | 16.3 | 16 to 17 | 1.00 |
| K0 default | balanced | 30 | 25.7 | 19 to 31 | 1.00 |
| K0 default | mem-rich | 60 | 56.9 | 56 to 58 | 0.66 |
| K1 fixed | cpu-rich | 7 | 16.6 | 16 to 17 | 1.00 |
| K1 fixed | balanced | 20 | 18.5 | 18 to 19 | 1.00 |
| K1 fixed | mem-rich | 73 | 72.2 | 59 to 85 | 0.53 |
| K2 rule | cpu-rich | 10 | 16.3 | 16 to 17 | 1.00 |
| K2 rule | balanced | 20 | 18.5 | 18 to 19 | 1.00 |
| K2 rule | mem-rich | 70 | 68.3 | 61 to 73 | 0.56 |
| K3 LLM | cpu-rich | 10 | 16.3 | 16 to 17 | 1.00 |
| K3 LLM | balanced | 21 | 19.3 | 18 to 28 | 1.00 |
| K3 LLM | mem-rich | 69 | 68.3 | 56 to 76 | 0.56 |

### table12_mixed_placement.csv

| Setup | Run | Cluster | SM jobs CPU-rich / balanced / memory-rich (of 20) | Mean SM job run time (s) | Flow time (s) |
|---|---|---|---|---|---|
| K0 default | 1 | A | 2 / 6 / 12 | 43.4 | 34.9 |
| K0 default | 2 | A | 2 / 6 / 12 | 43.5 | 35.0 |
| K0 default | 3 | A | 2 / 6 / 12 | 43.2 | 35.0 |
| K0 default | 4 | B | 2 / 6 / 12 | 43.7 | 35.1 |
| K0 default | 5 | B | 2 / 6 / 12 | 43.8 | 35.4 |
| K1 fixed | 1 | A | 1 / 4 / 15 | 61.5 | 46.9 |
| K1 fixed | 2 | A | 1 / 4 / 15 | 61.1 | 46.5 |
| K1 fixed | 3 | A | 1 / 4 / 15 | 61.0 | 46.2 |
| K1 fixed | 4 | B | 2 / 4 / 14 | 52.1 | 41.3 |
| K1 fixed | 5 | B | 2 / 4 / 14 | 52.3 | 41.3 |
| K2 rule | 1 | A | 2 / 4 / 14 | 52.3 | 41.4 |
| K2 rule | 2 | A | 2 / 4 / 14 | 53.6 | 42.2 |
| K2 rule | 3 | A | 2 / 4 / 14 | 53.4 | 41.9 |
| K2 rule | 4 | B | 2 / 4 / 14 | 53.4 | 42.1 |
| K2 rule | 5 | B | 2 / 4 / 14 | 53.2 | 42.2 |
| K3 LLM | 1 | A | 2 / 5 / 13 | 48.5 | 39.6 |
| K3 LLM | 2 | A | 2 / 4 / 14 | 54.1 | 42.5 |
| K3 LLM | 3 | A | 2 / 4 / 14 | 54.0 | 42.4 |
| K3 LLM | 4 | B | 2 / 4 / 14 | 53.4 | 42.5 |
| K3 LLM | 5 | B | 2 / 4 / 14 | 54.1 | 43.1 |

### table13_cloud_llms.csv

| Model | Sensible (temp 0) | Spread at temp 0 | Spread at temp 2 | Valid (temp 2) | Median answer time, temp 0 to 1 (s) |
|---|---|---|---|---|---|
| Ministral 3 8B | 14/15 | 0.12 | 0.39 | 16/20 | 0.83 to 0.88 |
| Qwen3 32B | 13/15 | 0.18 | 0.38 | 20/20 | 0.71 to 0.76 |

### table14_local_llms.csv

| Model | Memory | Median answer (s) | Sensible v1 | Sensible v2 |
|---|---|---|---|---|
| qwen2.5:1.5b | 1.17 GB | 2.67 to 2.82 | 5/15 | 5/15 |
| gemma2:2b | 1.93 GB | 3.28 to 3.76 | 5/15 | 15/15 |
| qwen2.5:3b | 2.16 GB | 2.97 to 3.22 | 5/15 | 10/15 |
| llama3.2:3b | 2.56 GB | 3.15 to 3.51 | 5/15 | 10/15 |
| phi3.5 | 3.81 GB | 4.24 to 4.27 | 5/15 | 6/15 |
| mistral:7b | 5.08 GB | 5.71 to 7.71 | 10/15 | 4/15 |
| qwen2.5:7b | 5.15 GB | 4.94 to 5.48 | 10/15 | 10/15 |

### after_placement_all.csv

| Experiment | Condition | Workload | Setup | Runs | Flow (s) | After placement (s) |
|---|---|---|---|---|---|---|
| E1 | competitive | L3 | K0 | 5 | 95.1 +/- 0.2 | 33.6 +/- 0.1 |
| E1 | competitive | L3 | K1 | 5 | 96.4 +/- 0.5 | 33.4 +/- 0.3 |
| E1 | competitive | L3 | K2 | 5 | 95.9 +/- 0.3 | 33.3 +/- 0.2 |
| E1 | competitive | L3 | K3 | 5 | 96.7 +/- 0.8 | 33.4 +/- 0.4 |
| E1 | competitive | L3 | K3 Qwen | 5 | 96.7 +/- 0.5 | 33.5 +/- 0.2 |
| E1 | competitive | conflict | K0 | 5 | 14.8 +/- 0.2 | 7.1 +/- 0.1 |
| E1 | competitive | conflict | K1 | 5 | 16.1 +/- 0.4 | 6.9 +/- 0.1 |
| E1 | competitive | conflict | K2 | 5 | 15.7 +/- 0.3 | 6.8 +/- 0.2 |
| E1 | competitive | conflict | K3 | 5 | 16.2 +/- 0.4 | 6.9 +/- 0.2 |
| E1 | competitive | conflict | K3 Qwen | 5 | 16.1 +/- 0.4 | 7.0 +/- 0.2 |
| E1 | moderate | L3 | K0 | 5 | 86.8 +/- 0.4 | 44.2 +/- 0.2 |
| E1 | moderate | L3 | K1 | 5 | 87.8 +/- 0.7 | 43.8 +/- 0.4 |
| E1 | moderate | L3 | K2 | 5 | 87.5 +/- 1.1 | 43.6 +/- 0.6 |
| E1 | moderate | L3 | K3 | 5 | 87.9 +/- 0.8 | 44.0 +/- 0.5 |
| E1 | moderate | L3 | K3 Qwen | 5 | 87.9 +/- 0.2 | 44.0 +/- 0.3 |
| E1 | moderate | conflict | K0 | 5 | 14.7 +/- 1.0 | 10.5 +/- 0.7 |
| E1 | moderate | conflict | K1 | 5 | 15.6 +/- 0.7 | 9.9 +/- 0.6 |
| E1 | moderate | conflict | K2 | 5 | 15.7 +/- 0.3 | 10.0 +/- 0.3 |
| E1 | moderate | conflict | K3 | 5 | 16.1 +/- 0.3 | 10.5 +/- 0.4 |
| E1 | moderate | conflict | K3 Qwen | 5 | 16.0 +/- 0.2 | 10.0 +/- 0.3 |
| E2 | relaxed | L1 | K0 | 3 | 1.0 +/- 0.1 | 1.0 +/- 0.1 |
| E2 | relaxed | L1 | K1 | 3 | 2.1 +/- 0.1 | 1.0 +/- 0.1 |
| E2 | relaxed | L1 | K2 | 3 | 2.1 +/- 0.1 | 1.0 +/- 0.1 |
| E2 | relaxed | L1 | K3 | 3 | 2.1 +/- 0.1 | 1.0 +/- 0.1 |
| E2 | relaxed | L2 | K0 | 3 | 9.8 +/- 0.1 | 9.7 +/- 0.1 |
| E2 | relaxed | L2 | K1 | 3 | 10.6 +/- 0.5 | 7.5 +/- 2.6 |
| E2 | relaxed | L2 | K2 | 3 | 10.0 +/- 0.3 | 8.0 +/- 0.9 |
| E2 | relaxed | L2 | K3 | 3 | 10.2 +/- 0.7 | 8.3 +/- 1.2 |
| E2 | relaxed | L3 | K0 | 3 | 64.0 +/- 0.4 | 63.9 +/- 0.4 |
| E2 | relaxed | L3 | K1 | 3 | 64.8 +/- 0.4 | 63.5 +/- 0.3 |
| E2 | relaxed | L3 | K2 | 3 | 64.5 +/- 0.5 | 63.4 +/- 0.4 |
| E2 | relaxed | L3 | K3 | 3 | 64.5 +/- 0.2 | 63.3 +/- 0.3 |
| E3 | moderate | shift | K0 | 8 | 58.7 +/- 2.8 | 31.2 +/- 1.0 |
| E3 | moderate | shift | K1 | 8 | 59.3 +/- 1.4 | 30.7 +/- 0.7 |
| E3 | moderate | shift | K2 | 8 | 59.1 +/- 0.9 | 30.7 +/- 0.3 |
| E3 | moderate | shift | K3 | 8 | 59.5 +/- 1.3 | 30.9 +/- 0.6 |
| E3 | moderate | shift | K3 Qwen | 8 | 58.6 +/- 0.6 | 30.5 +/- 0.2 |
| E4 | relaxed | L3 | K0 | 5 | 60.9 +/- 1.8 | 60.9 +/- 1.8 |
| E4 | relaxed | L3 | K1 | 5 | 61.8 +/- 0.4 | 60.3 +/- 0.6 |
| E4 | relaxed | L3 | K2 | 5 | 61.6 +/- 0.2 | 60.1 +/- 0.2 |
| E4 | relaxed | L3 | K3 | 5 | 61.5 +/- 1.6 | 60.0 +/- 1.5 |
| E4 | relaxed | conflict | K0 | 5 | 8.7 +/- 0.9 | 8.5 +/- 0.9 |
| E4 | relaxed | conflict | K1 | 5 | 9.3 +/- 1.5 | 7.8 +/- 1.3 |
| E4 | relaxed | conflict | K2 | 5 | 9.0 +/- 1.1 | 7.5 +/- 1.2 |
| E4 | relaxed | conflict | K3 | 5 | 8.9 +/- 0.3 | 7.4 +/- 0.4 |
| E4 | relaxed | shift | K0 | 5 | 35.1 +/- 0.2 | 31.4 +/- 0.2 |
| E4 | relaxed | shift | K1 | 5 | 44.4 +/- 2.9 | 39.2 +/- 2.6 |
| E4 | relaxed | shift | K2 | 5 | 42.0 +/- 0.4 | 36.9 +/- 0.2 |
| E4 | relaxed | shift | K3 | 5 | 42.0 +/- 1.4 | 36.8 +/- 1.3 |

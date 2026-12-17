# Report figures

Rebuild them any time from the repository root, no cluster needed:

```
pip install -r requirements.txt
python figures/make_fig1_architecture.py   # Fig. 1 (PNG + editable .drawio)
python figures/make_figures.py             # Figs. 3 to 7 (+ the numbers behind them)
python analysis/make_tables.py             # Tables IX to XIV -> analysis/tables/
python analysis/stats_tests.py             # Table XV and Appendix A (76 comparisons) -> analysis/stats_tests.csv, .md
```

Checked Dec 9, 2026: from a fresh copy with every output deleted, these four commands rebuilt all 22 output files byte for byte.

The file names match the figure numbers in the capstone report.

| Report | File | Made by | Data it reads |
|---|---|---|---|
| Fig. 1 | fig1_architecture.png (+ fig1_architecture.drawio, editable in diagrams.net) | make_fig1_architecture.py | none (boxes and arrows are listed in the script) |
| Fig. 2 | text box in the report | copied from results/advisor/pilot_eksH_relaxed_L3_r4_K3.jsonl | that log |
| Fig. 3 | fig3_flow_time.png (+ fig3_flow_time.csv) | make_figures.py | results/pilot/*/pilot_runs.csv |
| Fig. 4 | fig4_pickup_gap.png (+ fig4_pickup_gap.csv) | make_figures.py | results/pilot/*/pilot_runs.csv |
| Fig. 5 | fig5_weights_over_time.png | make_figures.py | results/topsis/pilot_eksE4/moderate_shift/K2 and K3 run 1 (job times) and results/advisor/pilot_eksE4_moderate_shift_r1_K2.jsonl, _K3.jsonl (weights) |
| Fig. 6 | fig6_mixed_nodes.png (+ fig6_mixed_nodes.csv) | make_figures.py | results/pilot/eksH/pilot_runs.csv (flow time), results/default and results/topsis /pilot_eksH/relaxed_shift (job placement), notes/eksH-nodes*.txt (node type of each node) |
| Fig. 7 | fig7_temperature.png (+ fig7_temperature.csv) | make_figures.py | results/llm_eval/*_noseed_summary.csv |

## Details

| File | What it shows | Main point |
|---|---|---|
| fig3_flow_time.png | Job flow time (mean, error bar = std across runs) for K0 default, K1 fixed, K2 rule, K3 Ministral, K3 Qwen in 8 scenarios on EKS | K1, K2 and K3 tie in every scenario. K0 is a little faster, clearly only for tiny L1 jobs |
| fig4_pickup_gap.png | For each scenario, how much slower TOPSIS (K1) is than K0 in flow time, next to how much later it places jobs (scheduling latency) | The flow time gap is about the same size as (or smaller than) the pickup gap, so the gap comes from my scheduler's 1 s job pickup, not TOPSIS |
| fig7_temperature.png | Sensible answers and repeat spread vs temperature (0 to 2) for Ministral 3 8B and Qwen3 32B | Best at temperature 0; answers get less consistent as temperature goes up; Ministral breaks down at 2 |
| fig5_weights_over_time.png | free_cpu, free_memory and balance weights during load change run 1, for K2 and K3 | K2 moves smoothly (memory up in the memory phase, CPU up after the CPU jobs). K3 jumps around and mostly favors balance, so it changes the weights much more, but placement barely changes |
| fig3_flow_time.csv | The numbers behind Fig. 3 | |
| fig4_pickup_gap.csv | The numbers behind Fig. 4 | |
| fig7_temperature.csv | The numbers behind Fig. 7 (sensible, valid, spread, latency) | |

Note for Fig. 5 (and a limitation of the load change test): the script checks whether it is time to send the CPU heavy jobs only once per sampling loop (every 15 s), so the second half was sent 60 to 79 s after the first half instead of exactly 60 s (32 runs: about 76 s in most runs, 60 to 61 s in some). In run 1 it was about 76 s. This timing varied between runs and arms, which adds a little noise to the load change results.

## fig6_mixed_nodes.png (Fig. 6, eksH)
Left: flow time on 6 mixed nodes (2 CPU rich, 2 balanced, 2 memory rich), 5 runs over 2 clusters. L3 and conflict: no difference. Load change: default 35.1 s, fixed 44.4, rule 42.0, LLM 42.0.
Right: where the 20 memory heavy jobs went per run in the load change test. TOPSIS (any weights) puts 14 to 15 on the 32 GB nodes, the default 12. Those jobs ask 100m CPU but use about 0.5 cores, so they run 53 to 58 s instead of 44 s.
Fixed weights look worse only because of cluster A (runs 1 to 3, one extra job on a memory rich node, 46.5 s); on cluster B fixed = rule (41.3 vs 42.1).
Numbers: fig6_mixed_nodes.csv.

## Older file names
Before Dec 9 the script used other names (fig1_flow_time_by_setup.png and so on). The old files are in _old_names/ and are byte for byte the same as the new ones.

## Significance tests
analysis/stats_tests.py -> analysis/stats_tests.md and .csv (76 comparisons, Welch t + Mann-Whitney, Holm adjusted).

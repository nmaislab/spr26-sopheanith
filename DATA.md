# Data dictionary

All raw data from the capstone runs is in `results/`. Times from Kubernetes timestamps have one-second resolution; times measured by the scheduler (`*_ms`) are in milliseconds.

## Setups (arms)

| Code | Scheduler | Weights |
|---|---|---|
| K0 | default kube-scheduler | advisor runs in dry-run mode only (same monitoring load) |
| K1 | TOPSIS 2.4 | fixed, 0.2 for each criterion |
| K2 | TOPSIS 2.4 | rule |
| K3 | TOPSIS 2.4 | LLM (Ministral 3 8B; `_qwen` tags use Qwen3 32B) |

## Folders

| Folder | Contents |
|---|---|
| `results/pilot/<tag>/` | One folder per experiment: `manifest.jsonl`, `pilot_runs.csv`, `pilot_summary.csv`, `pilot_report.md`, and one `.out.txt` console log per run. |
| `results/topsis/pilot_<tag>/<condition>_<workload>/<arm>/`, `results/default/pilot_<tag>/<condition>_<workload>/` | Per pod records for each run (`.json` and `.csv`) and, for TOPSIS, the saved scheduler logs (`scheduler_logs/*.log`). |
| `results/advisor/` | Advisor logs, one `.jsonl` per run: `pilot_<tag>_<condition>_<workload>_r<run>_<arm>.jsonl`. |
| `results/failures/eksF/` | Failure tests: one `.json` per test and setup, plus `failures_report.md`. |
| `results/llm_eval/` | Cloud LLM offline tests (Bedrock): every answer (`.jsonl`) and a summary (`_summary.csv`). The file name has the prompt (`v2`), temperature (`t0`, `t0.5`, ...), and `noseed` when no seed was set. |
| `results/llm_eval_local/` | Local model offline tests (Ollama, 7 models, prompts v1 and v2). |

## `manifest.jsonl`

One JSON object per line. The first line (`"type": "start"`) has the exact command line (`argv`) and all settings. Then one line per run with its status, the scheduler image, and the output files. Use it to see exactly how a run was made.

## `pilot_runs.csv` (one row per run)

| Column | Meaning |
|---|---|
| `tag`, `condition`, `workload`, `arm`, `run` | Which run this is |
| `jobs`, `status` | Number of jobs and whether the run finished |
| `flow_mean_s`, `flow_p95_s` | Job flow time (created to finished), mean and 95th percentile. **Main measure.** |
| `sched_latency_mean_s` | Time to placement (created to placed). Time after placement = `flow_mean_s` minus this. |
| `wait_mean_s`, `wait_p95_s` | Waiting time before the container started |
| `exec_mean_s` | Mean container run time |
| `makespan_s`, `throughput_per_min` | First job created to last job finished, and jobs per minute |
| `decision_median_ms` | Median TOPSIS decision time (room check + ranking), TOPSIS setups only |
| `failed`, `never_scheduled`, `missing`, `fail_reasons`, `timed_out`, `failures_total` | Failures (0 in every report run) |
| `nodes` | Jobs placed on each node |
| `weights_versions` | Weight versions used and how many pods each placed |
| `looks`, `writes` | Advisor looks and ConfigMap writes during the run |
| `advisor_read_ms`, `write_ms` | Time for one advisor look and one ConfigMap write |
| `llm_calls`, `llm_failures`, `llm_latency_s` | K3 only: LLM calls, failures, mean answer time |
| `req_cpu_util`, `req_mem_util`, `node_spread`, `real_cpu_pct_mean` | Reserved CPU and memory, spread across nodes, real CPU use |
| `decided_by` | Which scheduler placed the pods |

`pilot_summary.csv` has the same measures averaged over runs, with a `_std` column for each.

## Per pod records (`.json` files in `results/topsis/` and `results/default/`)

Each file has `experiment`, `cluster`, `summary`, `usage_summary`, `usage_samples`, and `jobs` (one entry per pod). Main fields of each job:

| Field | Meaning |
|---|---|
| `job_name`, `pod_name`, `level`, `node` | The job, its type, and where it ran |
| `created`, `scheduled`, `container_started`, `container_finished` | Kubernetes timestamps |
| `scheduling_latency_s`, `waiting_time_s`, `completion_time_s`, `execution_time_s` | Times derived from them |
| `cpu_time_s`, `cpu_utilization_cores`, `peak_memory_mb` | What the job really used (from the job's own result line) |
| `weights`, `weights_version`, `weights_source` | The weights the scheduler used for this pod and where they came from |
| `ranking`, `topsis_closeness` | Full TOPSIS ranking of the candidate nodes and the winner's score |
| `filter_ms`, `topsis_math_ms`, `decision_ms`, `bind_ms` | Scheduler timing for this pod |
| `queue_wait_ms`, `end_to_end_ms` and other `t_*_ms` fields | Fine-grained timing from the scheduler's TIMING log line |

## Advisor logs (`results/advisor/*.jsonl`)

One JSON object per line. The first line is the setup (mode, model, prompt, timeout). Then one line per look with these fields: `snapshot` (per node allocatable, requested, and used CPU and memory), `signals` (CPU pressure, memory pressure, imbalance), `llm` (K3 only: the raw answer, reason, and answer time), `target` (the weights asked for), `new` (after smoothing), `change`, `reason`, `written` (true if a new version was written), `version`, `write_ms`, and `loop_ms`.

## Analysis outputs

| File | Made by | What |
|---|---|---|
| `analysis/stats_tests.csv`, `.md` | `analysis/stats_tests.py` | All 76 comparisons: means, Welch and Mann-Whitney p values, both Holm corrected, Cohen's d, Cliff's delta, verdict (Appendix A of the report) |
| `analysis/tables/*.csv`, `tables.md` | `analysis/make_tables.py` | Tables IX to XIV and the time after placement for every scenario |
| `figures/fig*.png`, `figures/fig*.csv` | `figures/make_figures.py`, `make_fig1_architecture.py` | Figs. 1 and 3 to 7 and the numbers behind them |

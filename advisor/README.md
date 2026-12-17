# ReasonPod advisor (monitoring + dynamic weights)

    monitoring snapshot  ->  advisor (fixed / rule / later LLM)  ->  check  ->  ConfigMap  ->  TOPSIS scheduler (weights-2.1+)
      every 15 s               K1 / K2 / K3                         5 numbers, >= 0, sum 1    kube-system/reasonpod-weights

Files
- reasonpod_advisor.py  the loop (monitor, advise, check, smooth, write, log)
- weights_trail.py      evidence report: each weights version -> when the scheduler used it -> pods placed with it

Modes
- fixed  K1: always 0.2 each, only records the monitoring data
- rule   K2: my rule-based weights (below)
- llm    K3: later, same inputs and same check, LLM picks the weights

## Monitoring data (every 15 s)
Per node: allocatable CPU and memory, CPU and memory REQUESTED by running and
pending pods, real usage from kubectl top (metrics-server), number of pods,
ready, control plane. Cluster: pods waiting for TOPSIS and for default.
Every snapshot is saved in results/advisor/<mode>_<date>.jsonl.

## K2 rule (rule_weights in reasonpod_advisor.py)
Idea: give more weight to whatever is scarce right now.
1. For each node: CPU use = requested CPU / allocatable, memory use = requested memory / allocatable.
   Requests by default (--signal requests), because the TOPSIS criteria and the
   room check also work with requests. --signal usage or max are options to test later.
2. Signals: CPU pressure = CPU use on the busiest node; memory pressure = memory
   use on the busiest node; imbalance = busiest node average minus least busy node average.
3. Target weights: start at 0.2 each, add (gain x pressure) to free_cpu, free_memory
   and balance; execution_time and energy stay at 0.2; scale to sum 1.
4. Smoothing: move half way to the target each look (--alpha 0.5), at most 0.15 per
   weight per look (--max-step), and only write if a weight changes by 0.02 or more
   (--min-change). This stops one noisy snapshot from swinging the scheduler and
   keeps ConfigMap writes rare.
Write rule: if the gap to the target is under --min-change, keep; if under 2x, jump to the target; otherwise smooth (fixed after the Nov 21 demo, where weights stopped about 0.03 short).
Examples (offline): quiet cluster 0.171,0.171,0.231,0.220,0.207; memory-hot m03
0.100,0.100,0.135,0.420,0.244; CPU-hot m02 0.094,0.094,0.418,0.126,0.269.

Why this rule: simple, deterministic, explainable; uses exactly the data the LLM
will get, so K2 vs K3 shows whether the LLM adds anything beyond a simple rule.
Limits: only reacts to the busiest node; on identical nodes execution_time and
energy never differ, so their weight has no effect.

## Load files (../load)
- namespace.yaml   create once
- memory-hot.yaml  m03 reserves 5000Mi memory
- cpu-hot.yaml     m02 reserves 8 CPU

## LLM test (llm_eval.py, for choosing the K3 model)
Sends the same real snapshots (quiet, memory-hot, CPU-hot from the advisor logs,
plus a made-up both-hot trade-off) to each Ollama model with the same prompt,
asks for the 5 weights in JSON, checks them with the advisor's own check, and
repeats each case. Reports response time (median, p95), first load time,
valid answers, stability between repeats, whether the weights make sense, the
distance from the K2 rule, and model memory. Saves results/llm_eval/.

## K3: LLM mode (Dec 1)

```
python advisor\reasonpod_advisor.py --mode llm --model gemma2:2b --real-cpu 2 --real-mem-mi 3072
```
Every look sends the same cluster snapshot to the LLM, using prompt v2 from `llm_eval.py`, and asks for 5 weights as JSON. Then:
1. **Answer check.** The answer must arrive within `--llm-timeout` seconds (default 30) and pass the same check as K2: 5 numbers ≥ 0, scaled so they add up to 1. With `--max-weight`, no single weight may go above that value.
2. **Smoothing.** The same smoothing as K2 (alpha 0.5, max step 0.15, min change 0.02), so one odd answer cannot swing the scheduler.
3. **When the LLM fails.**
   - `--fallback keep` (the default) writes nothing, so the scheduler keeps its last good weights.
   - `--fallback rule` uses the K2 rule for that look.
4. **Logging.** Each look is logged in `results\advisor\llm_*.jsonl` with the model, prompt, latency, raw answer, reason, whether the answer was valid, and what decided the weights (`llm`, `keep` or `rule-fallback`). Each write gets a version `llm-XXXX`, which the scheduler stamps on every pod. `weights_trail.py` then links each LLM answer to the pods it placed.

**Cloud model**, for example Azure AI Foundry or Azure OpenAI (key in an environment variable):
```
$env:REASONPOD_LLM_KEY = "<key>"
python advisor\reasonpod_advisor.py --mode llm --provider openai --model <deployment name> --api-url "https://<resource>.openai.azure.com/openai/v1/chat/completions" --real-cpu 2 --real-mem-mi 3072
```
`--no-llm-check` skips the start-up check. Only the llm-down failure test uses it.

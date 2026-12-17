"""Compare local LLMs (through Ollama) as the ReasonPod weight advisor (K3).

Before running:
  1. Install Ollama for Windows from https://ollama.com/download and open it.
  2. Download the models to test, for example:
       ollama pull qwen2.5:1.5b
       ollama pull qwen2.5:3b
       ollama pull qwen2.5:7b
       ollama pull mistral:7b
  3. Have at least one advisor log in results\\advisor (the K2 demo made one).

Run (from the Nov24 folder):
    python advisor\\llm_eval.py --models qwen2.5:1.5b qwen2.5:3b
    python advisor\\llm_eval.py --models qwen2.5:3b --repeats 5 --temperature 0

What it does, for every model:
  - picks real snapshots from the advisor logs: quiet, memory-hot, CPU-hot
    (plus one made-up "both hot" case where CPU and memory pull different ways)
  - sends each one to the model with the same prompt, asks for 5 weights in JSON
  - checks the answer with the SAME check as the advisor (5 numbers >= 0, sum 1)
  - repeats each case to see if the answer stays the same
Measures: response time (median, p95), first load time, valid JSON rate,
stability (how much each weight moves between repeats), whether the weights
make sense (memory-hot -> free_memory > free_cpu; CPU-hot -> free_cpu >
free_memory), distance from the K2 rule for the same snapshot, model memory.
Saves results\\llm_eval\\<date>.jsonl (every answer) and <date>_summary.csv.
Uses only the Python standard library.
"""
import argparse
import csv
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import reasonpod_advisor as adv  # noqa: E402  same criteria, check and rule as the advisor

OLLAMA = "http://localhost:11434"
# DEC7: None = do not send "think"; False = ask thinking models (qwen3) to answer directly, no long reasoning
THINK = None

SYSTEM_PROMPT = """You help a Kubernetes scheduler that ranks nodes with TOPSIS.
TOPSIS scores every node on five criteria. You choose how much each criterion matters right now:
- execution_time: prefer nodes where the job finishes fastest
- energy: prefer nodes that use less energy for the job
- free_cpu: prefer nodes with more unreserved CPU
- free_memory: prefer nodes with more unreserved memory
- balance: prefer nodes whose CPU and memory use are even, and spread load across nodes
You get the current cluster state. Give more weight to what is scarce or uneven right now.
All nodes are the same machine type. Reply with JSON only:
{"execution_time": w1, "energy": w2, "free_cpu": w3, "free_memory": w4, "balance": w5, "reason": "one short sentence"}
Each weight is a number between 0 and 1 and the five weights add up to 1."""

SYSTEM_PROMPT_V2 = """You help a Kubernetes scheduler that ranks nodes with TOPSIS.
TOPSIS scores every node on five criteria. You choose how much each criterion matters right now:
- execution_time: prefer nodes where the job finishes fastest
- energy: prefer nodes that use less energy for the job
- free_cpu: prefer nodes with more unreserved CPU
- free_memory: prefer nodes with more unreserved memory
- balance: prefer nodes whose CPU and memory use are even, and spread load across nodes
Facts: all nodes are the same machine type, so execution_time and energy are the same on every node right now.
You get a short summary and the full cluster state. Think about which resource is scarce or uneven, then decide.
Reply with JSON only, reason first:
{"reason": "one or two short sentences", "execution_time": w1, "energy": w2, "free_cpu": w3, "free_memory": w4, "balance": w5}
Each weight is a number between 0 and 1 and the five weights add up to 1."""

SCHEMA_V2 = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, **{k: {"type": "number"} for k in adv.CRITERIA}},
    "required": ["reason"] + adv.CRITERIA,
}


def summary_text(snap):
    """Plain facts for prompt v2 (which node and resource is under pressure). Not the K2 rule itself."""
    sig = adv.pressure(snap)
    return (f"Summary: the busiest node for CPU is {sig['cpu_hot_node']} with {sig['cpu_pressure']:.0%} of its CPU reserved. "
            f"The busiest node for memory is {sig['mem_hot_node']} with {sig['mem_pressure']:.0%} of its memory reserved. "
            f"The difference between the most and least loaded node is {sig['imbalance']:.0%}.")


SCHEMA = {
    "type": "object",
    "properties": {**{k: {"type": "number"} for k in adv.CRITERIA}, "reason": {"type": "string"}},
    "required": adv.CRITERIA + ["reason"],
}


def http(path, body=None, timeout=600):
    if body is not None and path == "/api/chat" and THINK is not None:
        body = {**body, "think": THINK}  # DEC7
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def clean_json(text):
    """DEC7: strip Qwen3 <think> blocks and ``` fences so json.loads works on cloud answers."""
    import re
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[4:] if text.lower().startswith("json") else text
    return text.strip()


def compact(snap):
    """Small, readable version of a monitoring snapshot for the prompt."""
    nodes = {}
    for n, d in snap["nodes"].items():
        nodes[n] = {"control_plane": d.get("control_plane", False),
                    "cpu_reserved_pct": round(100 * d["req_cpu_util"], 1),
                    "memory_reserved_pct": round(100 * d["req_mem_util"], 1),
                    "cpu_used_pct": None if d.get("use_cpu_util") is None else round(100 * d["use_cpu_util"], 1),
                    "memory_used_pct": None if d.get("use_mem_util") is None else round(100 * d["use_mem_util"], 1),
                    "pods": d.get("pods")}
    return {"nodes": nodes, "jobs_waiting": snap.get("waiting_for_topsis", 0)}


def pick_cases(log_dir):
    """quiet / memory-hot / cpu-hot snapshots from real advisor logs, plus one made-up trade-off case."""
    best = {}
    files = [log_dir] if log_dir.is_file() else sorted(log_dir.glob("*.jsonl"))  # DEC7: one file is fine too
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            sig, snap = r.get("signals"), r.get("snapshot")
            if not sig or not snap:
                continue
            if sig["mem_pressure"] >= 0.5 and sig["cpu_pressure"] < 0.3:
                kind = "memory_hot"
            elif sig["cpu_pressure"] >= 0.5 and sig["mem_pressure"] < 0.3:
                kind = "cpu_hot"
            elif sig["cpu_pressure"] < 0.2 and sig["mem_pressure"] < 0.2:
                kind = "quiet"
            else:
                continue
            best.setdefault(kind, (snap, f.name))
    cases = {k: {"snapshot": v[0], "from": v[1]} for k, v in best.items()}
    # made-up trade-off: one node CPU hot, another memory hot
    if "quiet" in cases:
        snap = json.loads(json.dumps(cases["quiet"]["snapshot"]))
        names = sorted(snap["nodes"])
        if len(names) >= 3:
            a, b = names[1], names[2]
            snap["nodes"][a].update(req_cpu_util=0.70, req_mem_util=0.05)
            snap["nodes"][b].update(req_cpu_util=0.02, req_mem_util=0.65)
            cases["both_hot"] = {"snapshot": snap, "from": f"made up from quiet ({a} CPU 70%, {b} memory 65%)"}
    return cases


def sensible(kind, w):
    c, m = w[2], w[3]
    if kind == "memory_hot":
        return m > c
    if kind == "cpu_hot":
        return c > m
    if kind == "quiet":
        return max(w) <= 0.4
    return None  # both_hot: no single right answer


def p95(vals):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))] if vals else None


def main():
    global OLLAMA, THINK  # DEC7
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42,
                    help="DEC7: -1 = send no seed, so repeats are independent (use for the temperature test)")
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v1",
                    help="v1: raw cluster state; v2: adds a short factual summary and asks for the reason first")
    ap.add_argument("--ollama", default=OLLAMA, help="DEC7: Ollama address, e.g. http://<LLM machine IP>:11434")
    ap.add_argument("--no-think", action="store_true", help="DEC7: turn off thinking mode (use for qwen3)")
    ap.add_argument("--provider", choices=["ollama", "openai"], default="ollama",
                    help="DEC7: openai = OpenAI style API (Amazon Bedrock, Azure Foundry)")
    ap.add_argument("--api-url", help="DEC7: provider openai, full chat completions URL")
    ap.add_argument("--api-key-env", default="REASONPOD_LLM_KEY", help="DEC7: env variable with the API key")
    ap.add_argument("--cases-from", help="DEC7: folder or .jsonl with advisor snapshots for the test cases "
                                         "(default results/advisor)")
    args = ap.parse_args()
    OLLAMA = args.ollama.rstrip("/")
    if args.no_think:
        THINK = False

    cloud = args.provider == "openai"  # DEC7
    if cloud:
        if not args.api_url:
            print("--provider openai needs --api-url")
            return
        have = set(args.models)
        print(f"Cloud API {args.api_url}; key from ${args.api_key_env}")
    else:
        try:
            have = {m["name"] for m in http("/api/tags")["models"]}
            version = http("/api/version").get("version")
        except (urllib.error.URLError, ConnectionError) as e:
            print(f"Cannot reach Ollama at {OLLAMA} ({e}). Is the Ollama app running?")
            return
        print(f"Ollama {version}; models installed: {sorted(have)}")

    cases = pick_cases(Path(args.cases_from) if args.cases_from else ROOT / "results" / "advisor")
    if not cases:
        print("No usable snapshots in results\\advisor. Run the advisor first.")
        return
    for k, v in cases.items():
        print(f"case {k}: from {v['from']}")

    out_dir = ROOT / "results" / "llm_eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{args.prompt}_t{args.temperature:g}" + ("_noseed" if args.seed < 0 else "")
    raw_file = out_dir / f"{stamp}.jsonl"
    summary = []

    for model in args.models:
        if model not in have and f"{model}:latest" not in have:
            print(f"\n{model}: not installed, run: ollama pull {model}")
            continue
        print(f"\n=== {model} ===")
        seed = None if args.seed < 0 else args.seed  # DEC7
        options = {"temperature": args.temperature} if seed is None else {"temperature": args.temperature, "seed": seed}
        # warm up (loads the model into memory; timed separately, not counted)
        t0 = time.time()
        mem_gb = None
        if cloud:  # DEC7: no model to load; one tiny call to check the key and the model id
            try:
                adv.openai_chat(args.api_url, args.api_key_env, model,
                                [{"role": "user", "content": "Reply with the word ok."}], None, 0.0, None, timeout=120)
            except Exception as e:  # noqa: BLE001
                body = getattr(e, "read", lambda: b"")().decode(errors="replace")[:300]
                print(f"  cannot use {model}: {e} {body}")
                continue
            load_s = round(time.time() - t0, 2)
            print(f"  first call {load_s} s (cloud, memory not measured)")
        else:
            warm = http("/api/chat", {"model": model, "stream": False, "options": options,
                                      "messages": [{"role": "user", "content": "Reply with the word ok."}]})
            load_s = round(time.time() - t0, 2)
            try:
                for m in http("/api/ps").get("models", []):
                    if m.get("name", "").startswith(model.split(":")[0]):
                        mem_gb = round(m.get("size", 0) / 1e9, 2)
            except Exception:  # noqa: BLE001
                pass
            print(f"  first load {load_s} s (model load {round(warm.get('load_duration', 0) / 1e9, 2)} s), memory about {mem_gb} GB")

        lat, valid, total, sens_ok, sens_n, dist = [], 0, 0, 0, 0, []
        spread = []
        for kind, case in cases.items():
            user = "Current cluster state:\n" + json.dumps(compact(case["snapshot"]), indent=1)
            system, schema = SYSTEM_PROMPT, SCHEMA
            if args.prompt == "v2":
                user = summary_text(case["snapshot"]) + "\n\n" + user
                system, schema = SYSTEM_PROMPT_V2, SCHEMA_V2
            sig = adv.pressure(case["snapshot"])
            rule = adv.check_and_normalize(adv.rule_weights(sig)[0])
            answers = []
            for i in range(args.repeats):
                total += 1
                t0 = time.time()
                rec = {"model": model, "case": kind, "repeat": i + 1, "temperature": args.temperature,
                       "prompt": args.prompt}
                try:
                    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
                    if cloud:  # DEC7
                        if THINK is False:
                            msgs[-1]["content"] += "\n/no_think"  # Qwen3 switch to answer without thinking
                        text, tokens = adv.openai_chat(args.api_url, args.api_key_env, model, msgs, schema,
                                                       args.temperature, seed, timeout=120)
                    else:
                        r = http("/api/chat", {"model": model, "stream": False, "format": schema, "options": options,
                                               "messages": msgs})
                        text, tokens = r["message"]["content"], r.get("eval_count")
                    rec["latency_s"] = round(time.time() - t0, 3)
                    rec["eval_tokens"] = tokens
                    rec["raw"] = text[:500]
                    obj = json.loads(clean_json(text))
                    w = adv.check_and_normalize([obj[k] for k in adv.CRITERIA])
                    rec.update(valid=True, weights=[round(x, 4) for x in w], reason=str(obj.get("reason", ""))[:200],
                               raw_sum=round(sum(float(obj[k]) for k in adv.CRITERIA), 4))
                    valid += 1
                    lat.append(rec["latency_s"])
                    answers.append(w)
                    s = sensible(kind, w)
                    if s is not None:
                        sens_n += 1
                        sens_ok += int(s)
                    rec["sensible"] = s
                    rec["dist_from_rule"] = round(sum(abs(a - b) for a, b in zip(w, rule)), 4)
                    dist.append(rec["dist_from_rule"])
                except Exception as e:  # noqa: BLE001
                    body = getattr(e, "read", lambda: b"")().decode(errors="replace")[:200]  # DEC7: API error text
                    rec.update(valid=False, error=(str(e) + " " + body)[:400], latency_s=round(time.time() - t0, 3))
                with raw_file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
            if len(answers) >= 2:
                spread.append(max(statistics.pstdev(col) for col in zip(*answers)))
            first = answers[0] if answers else None
            print(f"  {kind:<11} {len(answers)}/{args.repeats} valid | first answer "
                  f"{adv.fmt(first) if first else '-'} | K2 rule {adv.fmt(rule)}")
        row = {"model": model, "prompt": args.prompt, "temperature": args.temperature, "seed": seed, "first_load_s": load_s, "memory_gb": mem_gb,
               "latency_median_s": round(statistics.median(lat), 3) if lat else None,
               "latency_p95_s": p95(lat), "valid_rate": f"{valid}/{total}",
               "sensible_rate": f"{sens_ok}/{sens_n}",
               "max_weight_std_between_repeats": round(max(spread), 4) if spread else None,
               "avg_distance_from_k2_rule": round(statistics.mean(dist), 3) if dist else None}
        summary.append(row)
        # unload this model before the next one (small RAM: never two models in memory)
        if not cloud:
            try:
                http("/api/generate", {"model": model, "keep_alive": 0})
            except Exception:  # noqa: BLE001
                pass
        print(f"  -> median {row['latency_median_s']} s, p95 {row['latency_p95_s']} s, valid {row['valid_rate']}, "
              f"sensible {row['sensible_rate']}, repeat spread {row['max_weight_std_between_repeats']}, "
              f"distance from K2 {row['avg_distance_from_k2_rule']}")

    if summary:
        out = out_dir / f"{stamp}_summary.csv"
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(summary[0]))
            w.writeheader()
            w.writerows(summary)
        print(f"\nSaved {raw_file}\nSaved {out}")


if __name__ == "__main__":
    main()

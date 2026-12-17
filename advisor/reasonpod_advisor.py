"""ReasonPod advisor: monitoring + dynamic TOPSIS weights.

Every few seconds it:
  1. MONITOR  reads the cluster (nodes, pod requests, kubectl top usage)
  2. ADVISE   turns that snapshot into 5 TOPSIS weights
                 fixed  -> always 0.2 each (K1, only monitors)
                 rule   -> my rule-based strategy (K2), see rule_weights()
                 llm    -> K3: a local LLM (Ollama) picks the weights from the
                           same snapshot, see llm_weights()
  3. CHECK    weights must be 5 numbers >= 0, scaled to add up to 1
  4. WRITE    saves them to ConfigMap kube-system/reasonpod-weights with a
              version, so the scheduler (weights-2.1 or newer) picks them up
              without a rebuild or restart
  5. LOG      one line per update + every snapshot in a .jsonl file, so each
              weight change can be traced to the data that caused it

Run (from the Nov24 folder, in its own PowerShell window):
    python advisor\\reasonpod_advisor.py --mode rule --real-cpu 2 --real-mem-mi 3072
    python advisor\\reasonpod_advisor.py --mode fixed           # only monitor
    python advisor\\reasonpod_advisor.py --mode rule --once --dry-run   # one look, no write
    python advisor\\reasonpod_advisor.py --mode llm --model gemma2:2b --real-cpu 2 --real-mem-mi 3072
    # K3 with a cloud model (Azure AI Foundry / Azure OpenAI / any OpenAI style API):
    $env:REASONPOD_LLM_KEY = "<key>"
    python advisor\\reasonpod_advisor.py --mode llm --provider openai --model <deployment name> ^
        --api-url "https://<resource>.openai.azure.com/openai/v1/chat/completions"
Stop with Ctrl+C. The scheduler keeps the last weights it read.

K3 (--mode llm) safety, in order:
  1. the LLM must answer within --llm-timeout seconds, as JSON with 5 numbers
  2. the same check as K2 (5 numbers >= 0, not all 0, scaled to sum 1), plus
     --max-weight if set (no single weight above it)
  3. the same smoothing as K2, so one odd answer cannot swing the scheduler
  4. if 1 or 2 fails: --fallback keep (default) writes nothing, so the
     scheduler keeps the last good weights; --fallback rule uses the K2 rule
     for that look instead. Either way the failure is logged.
  5. the scheduler itself checks the ConfigMap again (weights-2.1+), so even a
     bad write can never stop scheduling
Every look is logged with the model, prompt, latency, the raw answer and the
LLM's reason, and each write gets a version (llm-0001-...) that the scheduler
stamps on every pod it places, so weights_trail.py links answers to placements.

--real-cpu / --real-mem-mi: on Minikube each node really has 2 CPUs and 3 GB,
but Kubernetes reports 12 CPUs and 7.7 GB. These only affect the usage numbers
from kubectl top. Leave them out on GKE.
"""
import argparse
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CRITERIA = ["execution_time", "energy", "free_cpu", "free_memory", "balance"]
BASE = [0.2, 0.2, 0.2, 0.2, 0.2]
CONFIGMAP = "reasonpod-weights"
NAMESPACE = "kube-system"


# ---------------------------------------------------------------- helpers
def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def kubectl(args, input_text=None, timeout=60):
    r = subprocess.run(["kubectl"] + args, input=input_text, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def cpu_cores(q):
    """'100m' -> 0.1, '2' -> 2.0, '1500000n' -> 0.0015"""
    q = str(q).strip()
    if q.endswith("n"):
        return float(q[:-1]) / 1e9
    if q.endswith("u"):
        return float(q[:-1]) / 1e6
    if q.endswith("m"):
        return float(q[:-1]) / 1000
    return float(q)


def mem_mi(q):
    """'64Mi' -> 64, '1Gi' -> 1024, '7864320Ki' -> 7680, '500M' -> 476.8"""
    q = str(q).strip()
    units = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024, "Ti": 1024 * 1024,
             "k": 1000 / 1048576, "K": 1000 / 1048576, "M": 1e6 / 1048576, "G": 1e9 / 1048576, "T": 1e12 / 1048576}
    for u in ("Ki", "Mi", "Gi", "Ti", "k", "K", "M", "G", "T"):
        if q.endswith(u):
            return float(q[: -len(u)]) * units[u]
    return float(q) / 1048576  # plain bytes


# ---------------------------------------------------------------- 1. MONITOR
def take_snapshot(real_cpu=None, real_mem_mi=None):
    """What the cluster looks like right now, per node."""
    t0 = time.time()
    nodes = json.loads(kubectl(["get", "nodes", "-o", "json"]))["items"]
    pods = json.loads(kubectl(["get", "pods", "-A", "-o", "json"]))["items"]
    snap = {"time": datetime.now(timezone.utc).isoformat(), "epoch_ms": int(t0 * 1000), "nodes": {},
            "waiting_for_topsis": 0, "waiting_for_default": 0}
    for n in nodes:
        name = n["metadata"]["name"]
        alloc = n["status"]["allocatable"]
        labels = n["metadata"].get("labels", {})
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"].get("conditions", []))
        snap["nodes"][name] = {
            "ready": ready,
            "control_plane": "node-role.kubernetes.io/control-plane" in labels,
            "alloc_cpu": cpu_cores(alloc["cpu"]), "alloc_mem_mi": mem_mi(alloc["memory"]),
            "req_cpu": 0.0, "req_mem_mi": 0.0, "pods": 0,
            "use_cpu": None, "use_mem_mi": None,
        }
    for p in pods:
        phase = p.get("status", {}).get("phase")
        node = p["spec"].get("nodeName")
        if not node:
            if phase == "Pending":
                key = "waiting_for_topsis" if p["spec"].get("schedulerName") == "topsis-scheduler" else "waiting_for_default"
                snap[key] += 1
            continue
        if phase not in ("Running", "Pending") or node not in snap["nodes"]:
            continue
        d = snap["nodes"][node]
        d["pods"] += 1
        for c in p["spec"].get("containers", []):
            req = (c.get("resources") or {}).get("requests") or {}
            if "cpu" in req:
                d["req_cpu"] += cpu_cores(req["cpu"])
            if "memory" in req:
                d["req_mem_mi"] += mem_mi(req["memory"])
    # real usage from metrics-server (may be missing for a while after start)
    try:
        for line in kubectl(["top", "nodes", "--no-headers"], timeout=30).splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] in snap["nodes"]:
                snap["nodes"][parts[0]]["use_cpu"] = cpu_cores(parts[1])
                snap["nodes"][parts[0]]["use_mem_mi"] = mem_mi(parts[3])
    except Exception as e:  # noqa: BLE001
        snap["top_error"] = str(e)[:200]
    # utilization 0..1 per node
    for d in snap["nodes"].values():
        d["req_cpu_util"] = d["req_cpu"] / d["alloc_cpu"] if d["alloc_cpu"] else 0
        d["req_mem_util"] = d["req_mem_mi"] / d["alloc_mem_mi"] if d["alloc_mem_mi"] else 0
        cap_cpu = real_cpu or d["alloc_cpu"]
        cap_mem = real_mem_mi or d["alloc_mem_mi"]
        d["use_cpu_util"] = d["use_cpu"] / cap_cpu if d["use_cpu"] is not None else None
        d["use_mem_util"] = d["use_mem_mi"] / cap_mem if d["use_mem_mi"] is not None else None
    snap["read_ms"] = round((time.time() - t0) * 1000, 1)
    return snap


# ---------------------------------------------------------------- 2. ADVISE (K2 rule)
def pressure(snap, signal="requests"):
    """Cluster signals the rule looks at (all 0..1).

    signal=requests: what is RESERVED. This is what the TOPSIS criteria and the
                     room check use (free CPU/memory = allocatable - requests).
    signal=usage:    what is really USED (kubectl top).
    signal=max:      the larger of the two.
    """
    def util(d, res):
        req = d[f"req_{res}_util"]
        use = d[f"use_{res}_util"]
        if signal == "usage":
            return use if use is not None else req
        if signal == "max":
            return max(req, use) if use is not None else req
        return req
    nodes = {n: d for n, d in snap["nodes"].items() if d["ready"]}
    if not nodes:
        return None
    cpu = {n: min(1.0, util(d, "cpu")) for n, d in nodes.items()}
    mem = {n: min(1.0, util(d, "mem")) for n, d in nodes.items()}
    avg = {n: (cpu[n] + mem[n]) / 2 for n in nodes}
    hot_cpu = max(cpu, key=cpu.get)
    hot_mem = max(mem, key=mem.get)
    return {"cpu_pressure": cpu[hot_cpu], "cpu_hot_node": hot_cpu,
            "mem_pressure": mem[hot_mem], "mem_hot_node": hot_mem,
            "imbalance": max(avg.values()) - min(avg.values()),
            "per_node": {n: {"cpu": round(cpu[n], 4), "mem": round(mem[n], 4)} for n in nodes}}


def rule_weights(sig, gain=1.0):
    """K2: give more weight to what is scarce right now.

    Start from 0.2 each. Add gain x pressure to:
      free_cpu    <- CPU pressure on the busiest node
      free_memory <- memory pressure on the busiest node
      balance     <- how uneven the nodes are (busiest minus least busy)
    execution_time and energy stay at the base 0.2 (they are about the job and
    the node type, not about current load). Then scale so they add up to 1.
    """
    raw = [BASE[0], BASE[1],
           BASE[2] + gain * sig["cpu_pressure"],
           BASE[3] + gain * sig["mem_pressure"],
           BASE[4] + gain * sig["imbalance"]]
    reasons = []
    if sig["cpu_pressure"] >= 0.3:
        reasons.append(f"CPU {sig['cpu_pressure']:.0%} on {sig['cpu_hot_node']}")
    if sig["mem_pressure"] >= 0.3:
        reasons.append(f"memory {sig['mem_pressure']:.0%} on {sig['mem_hot_node']}")
    if sig["imbalance"] >= 0.2:
        reasons.append(f"imbalance {sig['imbalance']:.0%}")
    return raw, ("; ".join(reasons) or "cluster quiet, close to base weights")


# ---------------------------------------------------------------- 2b. ADVISE (K3 LLM)
def llm_setup(model, ollama, timeout, provider="ollama", api_url=None, api_key_env="REASONPOD_LLM_KEY"):
    """Check the LLM is reachable before the loop starts.
    ollama: Ollama is up and the model is there, then load it once (so the first
            real decision is not slowed down by loading).
    openai: one tiny request to the API (Azure AI Foundry, Azure OpenAI, Groq...)."""
    t0 = time.time()
    if provider == "openai":
        if not api_url:
            raise RuntimeError("--provider openai needs --api-url")
        openai_chat(api_url, api_key_env, model, [{"role": "user", "content": "Reply with the word ok."}],
                    None, 0.0, None, timeout=max(timeout, 60))
        return {"provider": "openai", "api_url": api_url, "load_s": round(time.time() - t0, 2)}
    import llm_eval as le  # prompts, schema and HTTP helper from the offline LLM test
    le.OLLAMA = ollama.rstrip("/")
    have = {m["name"] for m in le.http("/api/tags", timeout=timeout)["models"]}
    if model not in have and f"{model}:latest" not in have:
        raise RuntimeError(f"model {model} is not installed, run: ollama pull {model}")
    le.http("/api/chat", {"model": model, "stream": False, "keep_alive": "30m",
                          "messages": [{"role": "user", "content": "Reply with the word ok."}]}, timeout=300)
    return {"provider": "ollama", "ollama_version": le.http("/api/version", timeout=timeout).get("version"),
            "load_s": round(time.time() - t0, 2)}


def openai_chat(api_url, api_key_env, model, messages, schema, temperature, seed, timeout=30):
    """One chat call to an OpenAI style API. Sends the key both ways (Azure uses
    'api-key', OpenAI/Groq use 'Authorization: Bearer'). Returns (text, tokens)."""
    import os
    import urllib.request
    key = os.environ.get(api_key_env, "")
    body = {"model": model, "messages": messages, "temperature": temperature}
    if seed is not None:
        body["seed"] = seed
    if schema is not None:
        body["response_format"] = {"type": "json_schema",
                                   "json_schema": {"name": "weights", "schema": schema}}
    headers = {"Content-Type": "application/json"}
    if key:
        headers.update({"api-key": key, "Authorization": f"Bearer {key}"})
    req = urllib.request.Request(api_url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read().decode())
    return out["choices"][0]["message"]["content"], (out.get("usage") or {}).get("completion_tokens")


def llm_weights(snap, model, prompt="v2", ollama="http://localhost:11434", timeout=30,
                temperature=0.0, seed=42, max_weight=None, provider="ollama", api_url=None,
                api_key_env="REASONPOD_LLM_KEY"):
    """K3: ask the LLM for 5 weights for this snapshot.

    Same prompt and output format as the offline test (llm_eval.py, prompt v2 by
    default). Returns (weights, reason, info). Raises if the answer is late,
    not JSON, or fails the check; info is attached to the error for the log.
    """
    import llm_eval as le
    le.OLLAMA = ollama.rstrip("/")
    user = "Current cluster state:\n" + json.dumps(le.compact(snap), indent=1)
    system, schema = le.SYSTEM_PROMPT, le.SCHEMA
    if prompt == "v2":
        user = le.summary_text(snap) + "\n\n" + user
        system, schema = le.SYSTEM_PROMPT_V2, le.SCHEMA_V2
    info = {"provider": provider, "model": model, "prompt": prompt, "temperature": temperature, "seed": seed}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    t0 = time.time()
    try:
        if provider == "openai":
            if getattr(le, "THINK", None) is False:  # DEC7: Qwen3 on a cloud API, answer without thinking
                messages[-1]["content"] += "\n/no_think"
            text, tokens = openai_chat(api_url, api_key_env, model, messages, schema, temperature, seed, timeout)
        else:
            r = le.http("/api/chat", {"model": model, "stream": False, "format": schema, "keep_alive": "30m",
                                      "options": {"temperature": temperature, "seed": seed},
                                      "messages": messages}, timeout=timeout)
            text, tokens = r["message"]["content"], r.get("eval_count")
        info["latency_s"] = round(time.time() - t0, 3)
        info["eval_tokens"] = tokens
        info["raw"] = text[:600]
        if time.time() - t0 > timeout:
            raise TimeoutError(f"answer took {time.time() - t0:.1f} s (limit {timeout} s)")
        obj = json.loads(le.clean_json(text))  # DEC7: strips <think> and ``` if a cloud model adds them
        w = check_and_normalize([obj[k] for k in CRITERIA])
        if max_weight and max(w) > max_weight:
            raise ValueError(f"weight {max(w):.3f} above --max-weight {max_weight}")
        return w, str(obj.get("reason", "")).strip()[:300] or "no reason given", info
    except Exception as e:  # noqa: BLE001
        info.setdefault("latency_s", round(time.time() - t0, 3))
        e.llm_info = info
        raise


# ---------------------------------------------------------------- 3. CHECK + smooth
def check_and_normalize(w):
    if len(w) != 5:
        raise ValueError("need 5 weights")
    for x in w:
        if x is None or isinstance(x, bool) or not math.isfinite(float(x)) or float(x) < 0:
            raise ValueError(f"bad weight {x}")
    s = sum(float(x) for x in w)
    if s <= 0:
        raise ValueError("weights add up to 0")
    return [float(x) / s for x in w]


def smooth(prev, target, alpha=0.5, max_step=0.15):
    """Move part of the way to the target (alpha), never more than max_step per
    weight per update, so one noisy snapshot cannot swing the scheduler."""
    if prev is None:
        return target
    out = []
    for p, t in zip(prev, target):
        step = alpha * (t - p)
        step = max(-max_step, min(max_step, step))
        out.append(p + step)
    return check_and_normalize(out)


# ---------------------------------------------------------------- 4. WRITE
def read_current_weights():
    try:
        cm = json.loads(kubectl(["-n", NAMESPACE, "get", "configmap", CONFIGMAP, "-o", "json"]))
        data = cm.get("data") or {}
        return check_and_normalize([float(data[k]) for k in CRITERIA]), data.get("version")
    except Exception:  # noqa: BLE001
        return None, None


def write_weights(w, version, reason, mode):
    body = {"apiVersion": "v1", "kind": "ConfigMap",
            "metadata": {"name": CONFIGMAP, "namespace": NAMESPACE},
            "data": {**{k: f"{v:.4f}" for k, v in zip(CRITERIA, w)},
                     "version": version, "source": mode, "reason": reason[:200],
                     "updated_at_ms": str(int(time.time() * 1000))}}
    t0 = time.time()
    kubectl(["apply", "-f", "-"], input_text=json.dumps(body))
    return round((time.time() - t0) * 1000, 1)


def fmt(w):
    return ",".join(f"{x:.3f}" for x in w)


# ---------------------------------------------------------------- main loop
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["fixed", "rule", "llm"], default="rule")
    ap.add_argument("--model", default="gemma2:2b", help="llm mode: model name (Ollama model, or the cloud deployment name)")
    ap.add_argument("--provider", choices=["ollama", "openai"], default="ollama",
                    help="llm mode: ollama = local Ollama, openai = any OpenAI style API (Azure AI Foundry, Azure OpenAI, Groq)")
    ap.add_argument("--api-url", help="llm mode, provider openai: full chat completions URL")
    ap.add_argument("--api-key-env", default="REASONPOD_LLM_KEY", help="environment variable that holds the API key")
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v2", help="llm mode: prompt version (default v2)")
    ap.add_argument("--ollama", default="http://localhost:11434", help="llm mode: Ollama address")
    ap.add_argument("--no-think", action="store_true", help="DEC7: llm mode, turn off thinking mode (qwen3)")
    ap.add_argument("--llm-timeout", type=float, default=30, help="llm mode: seconds to wait for an answer")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-weight", type=float, default=None,
                    help="llm mode: reject answers with any weight above this (off by default)")
    ap.add_argument("--fallback", choices=["keep", "rule"], default="keep",
                    help="llm mode, when the LLM fails: keep = write nothing (scheduler keeps the last good "
                         "weights), rule = use the K2 rule for that look")
    ap.add_argument("--interval", type=float, default=15, help="seconds between looks (default 15)")
    ap.add_argument("--signal", choices=["requests", "usage", "max"], default="requests")
    ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("--alpha", type=float, default=0.5, help="smoothing, 1 = jump straight to target")
    ap.add_argument("--max-step", type=float, default=0.15)
    ap.add_argument("--min-change", type=float, default=0.02, help="only write if a weight moves at least this much")
    ap.add_argument("--real-cpu", type=float, help="real CPUs per node (Minikube: 2)")
    ap.add_argument("--real-mem-mi", type=float, help="real memory per node in Mi (Minikube: 3072)")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="never write the ConfigMap")
    ap.add_argument("--tag", default=None, help="name for the log file")
    ap.add_argument("--no-llm-check", action="store_true",
                    help="llm mode: skip the start-up check (used by the llm-down failure test)")
    args = ap.parse_args()

    out_dir = ROOT / "results" / "advisor"
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = args.tag or f"{args.mode}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    log_file = out_dir / f"{tag}.jsonl"
    log(f"ReasonPod advisor mode={args.mode} signal={args.signal} every {args.interval}s -> {log_file}")
    log(f"criteria order: {','.join(CRITERIA)}")
    if args.mode == "llm" and args.no_llm_check:
        log("LLM start-up check skipped (--no-llm-check)")
    elif args.mode == "llm":
        if args.no_think:  # DEC7
            import llm_eval as le
            le.THINK = False
        setup = llm_setup(args.model, args.ollama, args.llm_timeout, args.provider, args.api_url, args.api_key_env)
        where = f"Ollama {setup.get('ollama_version')}" if args.provider == "ollama" else args.api_url
        log(f"LLM ready: {args.model} prompt {args.prompt} ({where}, first answer {setup['load_s']} s), "
            f"timeout {args.llm_timeout} s, fallback {args.fallback}")
        with log_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"mode": "llm", "setup": {**setup, "model": args.model, "prompt": args.prompt,
                                                         "fallback": args.fallback, "timeout_s": args.llm_timeout,
                                                         "max_weight": args.max_weight}}) + "\n")

    current, cur_version = read_current_weights()
    log(f"weights in ConfigMap now: {fmt(current) if current else 'none'} (version {cur_version})")
    count = 0
    llm_calls = llm_fail = 0
    while True:
        tick = time.time()
        rec = {"mode": args.mode}
        try:
            snap = take_snapshot(args.real_cpu, args.real_mem_mi)
            rec["snapshot"] = snap
            sig = pressure(snap, args.signal)
            rec["signals"] = sig
            source = args.mode
            if args.mode == "fixed":
                target, reason = list(BASE), "fixed weights (K1)"
            elif args.mode == "rule":
                raw, reason = rule_weights(sig, args.gain)
                target = check_and_normalize(raw)
            else:
                llm_calls += 1
                try:
                    target, reason, info = llm_weights(snap, args.model, args.prompt, args.ollama, args.llm_timeout,
                                                       args.temperature, args.seed, args.max_weight,
                                                       args.provider, args.api_url, args.api_key_env)
                    rec["llm"] = {**info, "valid": True, "weights": [round(x, 4) for x in target]}
                    rec["decided_by"] = "llm"
                    log(f"llm    {info['latency_s']} s -> {fmt(target)} ({reason[:120]})")
                except Exception as e:  # noqa: BLE001
                    llm_fail += 1
                    rec["llm"] = {**getattr(e, "llm_info", {}), "valid": False, "error": str(e)[:300]}
                    log(f"LLM FAILED ({str(e)[:150]}) [{llm_fail}/{llm_calls} so far]")
                    if args.fallback == "rule":
                        raw, rule_reason = rule_weights(sig, args.gain)
                        target = check_and_normalize(raw)
                        reason, source = f"LLM failed, K2 rule used: {rule_reason}", "llm-fallback-rule"
                        rec["decided_by"] = "rule-fallback"
                    else:
                        target = current or list(BASE)
                        reason = "LLM failed, kept last weights"
                        rec["decided_by"] = "keep"
            # How far the weights in use are from where the rule wants them.
            # (Fix from the Nov 21 demo: deciding on the size of each smoothed step
            # left the weights stuck about 0.03 short of the target, because a
            # half-way step became smaller than --min-change.)
            gap = max(abs(a - b) for a, b in zip(target, current)) if current else 1.0
            if args.mode == "fixed" or current is None:
                new = target
            elif gap < 2 * args.min_change:
                new = target  # close enough: go straight to the target
            else:
                new = smooth(current, target, args.alpha, args.max_step)
            change = gap
            rec.update({"target": target, "new": new, "change": round(change, 4), "reason": reason})
            short = ", ".join(f"{n.replace('minikube-', '')} cpu {v['cpu']:.0%} mem {v['mem']:.0%}"
                              for n, v in sig["per_node"].items())
            log(f"look: {short} | waiting topsis {snap['waiting_for_topsis']} | read {snap['read_ms']} ms")
            if change >= args.min_change and not args.dry_run:
                count += 1
                version = f"{args.mode}-{count:04d}-{datetime.now().strftime('%H%M%S')}"
                write_ms = write_weights(new, version, reason, source)
                current, cur_version = new, version
                rec.update({"written": True, "version": version, "write_ms": write_ms, "source": source})
                log(f"UPDATE version={version} weights={fmt(new)} ({reason}) write {write_ms} ms")
            else:
                rec["written"] = False
                why = "dry run" if args.dry_run else f"change {change:.3f} < {args.min_change}"
                log(f"keep   weights={fmt(current) if current else fmt(new)} target={fmt(target)} ({why})")
        except Exception as e:  # noqa: BLE001
            rec["error"] = str(e)[:300]
            log(f"ERROR {e} (scheduler keeps its last good weights)")
        rec["loop_ms"] = round((time.time() - tick) * 1000, 1)
        with log_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        if args.once:
            break
        time.sleep(max(0.0, args.interval - (time.time() - tick)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("stopped (the scheduler keeps the last weights it read)")
        sys.exit(0)

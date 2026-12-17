"""Runs ONE experiment and saves the results.

Example:
    python run_experiment.py --mode unified --level L1 --jobs 10 --scheduler topsis --run 1
    python run_experiment.py --mode hybrid --jobs 20 --scheduler default --run 2

What it does, in order:
  1. Cleans up any jobs left from an earlier run (so TOPSIS doesn't count them).
  2. Uploads the workload code (workloads/ folder) as a ConfigMap.
  3. Creates N jobs at the same time, all with the same settings. The only
     difference between schedulers is the schedulerName line.
  4. Every 15 seconds, records node CPU/memory and the scheduler pods' CPU/memory.
  5. When every job is done (or the timeout hits), collects:
       - Kubernetes timestamps: created, scheduled, started, finished
       - the RESULT_JSON line each job printed (execution time, CPU, memory)
       - the TOPSIS timing annotations (topsisTimeMs, bindingTimeMs, ...)
  6. Saves results/<scheduler>/<name>.json and .csv, then cleans up.

Only uses the Python standard library and kubectl. Works on Windows.
"""
import argparse
import csv
import json
import os
import random
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import experiments as cfg

HERE = Path(__file__).resolve().parent
KUBECTL = os.environ.get("KUBECTL", "kubectl")
MANAGED_LABEL = "reasonpod/managed=true"


# ---------------------------------------------------------------- kubectl helpers

def kubectl(args, input_text=None, check=True, timeout=300):
    proc = subprocess.run([KUBECTL] + args, input=input_text, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args)} failed:\n{proc.stderr.strip()}")
    return proc.stdout


def kubectl_json(args):
    return json.loads(kubectl(args + ["-o", "json"]))


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def parse_ts(value):
    """Kubernetes timestamps look like 2026-10-31T06:12:03Z (whole seconds)."""
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat() if epoch else None


# ---------------------------------------------------------------- setup and cleanup

def cleanup(wait=True, timeout=300):
    """Delete every job this tool created and wait until their pods are gone."""
    kubectl(["delete", "jobs", "-n", cfg.NAMESPACE, "-l", MANAGED_LABEL,
             "--ignore-not-found", "--wait=false"], check=False)
    if not wait:
        return
    deadline = time.time() + timeout
    while time.time() < deadline:
        pods = kubectl_json(["get", "pods", "-n", cfg.NAMESPACE, "-l", MANAGED_LABEL])["items"]
        if not pods:
            return
        kubectl(["delete", "pods", "-n", cfg.NAMESPACE, "-l", MANAGED_LABEL,
                 "--ignore-not-found", "--wait=false"], check=False)
        time.sleep(3)
    log("WARNING: some old pods are still terminating")


def warn_about_leftover_pods():
    """Finished pods that are not ours still count as 'used' inside TOPSIS."""
    pods = kubectl_json(["get", "pods", "-A"])["items"]
    leftovers = [f"{p['metadata']['namespace']}/{p['metadata']['name']}" for p in pods
                 if p["status"].get("phase") in ("Succeeded", "Failed")]
    if leftovers:
        log(f"WARNING: {len(leftovers)} finished pods from earlier tests are still in the cluster.")
        log("  TOPSIS counts these as using CPU/memory, which can bias its choices.")
        log("  Delete them once before experiments, e.g.: " + ", ".join(leftovers[:5]))


def sync_workload_code():
    """Upload workloads/*.py as a ConfigMap so every job runs the exact same code."""
    manifest = kubectl(["create", "configmap", cfg.CONFIGMAP_NAME, "-n", cfg.NAMESPACE,
                        f"--from-file={HERE / 'workloads'}", "--dry-run=client", "-o", "yaml"])
    kubectl(["apply", "-f", "-"], input_text=manifest)


def cluster_info():
    nodes = kubectl_json(["get", "nodes"])["items"]
    info = []
    for n in nodes:
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
        info.append({
            "name": n["metadata"]["name"],
            "ready": ready,
            "roles": [k.split("/")[-1] for k in n["metadata"].get("labels", {})
                      if k.startswith("node-role.kubernetes.io/")],
            "allocatable_cpu": n["status"]["allocatable"].get("cpu"),
            "allocatable_memory": n["status"]["allocatable"].get("memory"),
        })
    return info


# ---------------------------------------------------------------- building jobs

def plan_levels(mode, level, jobs, seed):
    """Which level each job gets, in submission order."""
    if mode == "unified":
        return [level] * jobs
    if mode == "shift":
        # DEC7 (E4): first half memory heavy (SM), second half CPU heavy (SC), in that order.
        return ["SM"] * (jobs // 2) + ["SC"] * (jobs - jobs // 2)
    if mode == "conflict":
        # DEC1: half CPU heavy (LC), half memory heavy (LM), shuffled with a
        # fixed seed, so every scheduler gets the exact same order.
        plan = ["LC"] * (jobs // 2) + ["LM"] * (jobs - jobs // 2)
        random.Random(seed).shuffle(plan)
        return plan
    # Hybrid: every level shows up at least 2 times per 10 jobs, the rest are
    # random. A fixed seed means TOPSIS and default get the exact same mix.
    levels = list(cfg.LEVELS)
    min_each = 2 * jobs // 10
    if min_each * len(levels) > jobs:
        raise ValueError("too few jobs for every level to appear twice per 10")
    rng = random.Random(seed)
    plan = [lv for lv in levels for _ in range(min_each)]
    plan += [rng.choice(levels) for _ in range(jobs - len(plan))]
    rng.shuffle(plan)
    return plan


def build_job(name, run_id, scheduler, level, exp_name, index, submit_ms=None):
    lv = cfg.JOB_TYPES[level]
    labels = {
        "reasonpod/managed": "true",
        "reasonpod/run-id": run_id,
        "reasonpod/scheduler": scheduler,
        "reasonpod/level": level,
    }
    pod_spec = {
        "restartPolicy": "Never",
        "containers": [{
            "name": "workload",
            "image": cfg.IMAGE,
            "imagePullPolicy": "IfNotPresent",
            "workingDir": "/scripts",
            "command": ["python", "-u", "measure.py", lv["workload"]],
            "env": [
                {"name": "POD_NAME", "valueFrom": {"fieldRef": {"fieldPath": "metadata.name"}}},
                {"name": "NODE_NAME", "valueFrom": {"fieldRef": {"fieldPath": "spec.nodeName"}}},
                {"name": "SCHEDULER", "value": scheduler},
                {"name": "EXPERIMENT", "value": exp_name},
                {"name": "JOB_INDEX", "value": str(index)},
            ],
            "resources": {
                "requests": {"cpu": lv["cpu_request"], "memory": lv["mem_request"]},
                "limits": {"cpu": lv["cpu_limit"], "memory": lv["mem_limit"]},
            },
            "volumeMounts": [{"name": "scripts", "mountPath": "/scripts"}],
        }],
        "volumes": [{"name": "scripts", "configMap": {"name": cfg.CONFIGMAP_NAME}}],
    }
    # The ONLY difference between schedulers. Default jobs leave it out, so
    # Kubernetes' built-in scheduler handles them.
    if scheduler in cfg.CUSTOM_SCHEDULERS:
        pod_spec["schedulerName"] = cfg.CUSTOM_SCHEDULERS[scheduler]

    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": name, "namespace": cfg.NAMESPACE, "labels": labels},
        "spec": {
            "completions": 1,
            "backoffLimit": 0,
            "template": {
                "metadata": {
                    "labels": labels,
                    # Same GreenCube hints for both schedulers (default ignores them)
                    "annotations": {
                        "task.type": "compute_intensive",
                        "task.size": lv["task_size"],
                        "task.loc": lv["task_loc"],
                        # NOV24: when this laptop submitted the job (epoch ms), for the queue wait
                        "reasonpod/submitted-ms": str(submit_ms if submit_ms is not None else -1),
                    },
                },
                "spec": pod_spec,
            },
        },
    }


# ---------------------------------------------------------------- sampling while running

def parse_cpu_m(text):
    return float(text[:-1]) if text.endswith("m") else float(text) * 1000


def parse_mem_mi(text):
    units = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024}
    for u, f in units.items():
        if text.endswith(u):
            return float(text[:-2]) * f
    return float(text) / (1024 * 1024)


def sample_usage():
    """One snapshot of node usage and scheduler pod usage (metrics server)."""
    snap = {"time": round(time.time(), 2), "nodes": {}, "scheduler_pods": {}}
    out = kubectl(["top", "nodes", "--no-headers"], check=False, timeout=30)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1] != "<unknown>":
            snap["nodes"][parts[0]] = {
                "cpu_m": parse_cpu_m(parts[1]), "cpu_pct": float(parts[2].rstrip("%")),
                "mem_mi": parse_mem_mi(parts[3]), "mem_pct": float(parts[4].rstrip("%")),
            }
    out = kubectl(["top", "pods", "-n", "kube-system", "--no-headers"], check=False, timeout=30)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].startswith(("topsis-scheduler", "kube-scheduler",
                                                    "simple-scheduler")):
            snap["scheduler_pods"][parts[0]] = {
                "cpu_m": parse_cpu_m(parts[1]), "mem_mi": parse_mem_mi(parts[2])}
    return snap


# ---------------------------------------------------------------- collecting results

def read_result_line(pod_name):
    out = kubectl(["logs", "-n", cfg.NAMESPACE, pod_name], check=False, timeout=60)
    for line in reversed(out.splitlines()):
        if line.startswith("RESULT_JSON "):
            try:
                return json.loads(line[len("RESULT_JSON "):])
            except json.JSONDecodeError:
                return None
    return None


def pod_record(pod, level_by_job, logs_by_pod):
    md, st, spec = pod["metadata"], pod.get("status", {}), pod.get("spec", {})
    job_name = md.get("labels", {}).get("job-name") or md.get("labels", {}).get("batch.kubernetes.io/job-name")
    created = parse_ts(md.get("creationTimestamp"))
    scheduled = next((parse_ts(c.get("lastTransitionTime")) for c in st.get("conditions", [])
                      if c["type"] == "PodScheduled" and c["status"] == "True"), None)
    started = finished = None
    exit_code = None
    # Why a pod failed, e.g. "OutOfmemory" (kubelet rejected it) or "OOMKilled"
    fail_reason = st.get("reason")
    fail_message = st.get("message")
    for cs in st.get("containerStatuses", []):
        term = cs.get("state", {}).get("terminated")
        if term:
            started, finished = parse_ts(term.get("startedAt")), parse_ts(term.get("finishedAt"))
            exit_code = term.get("exitCode")
            if term.get("reason") not in (None, "Completed"):
                fail_reason = fail_reason or term.get("reason")
    ann = md.get("annotations", {})
    r = logs_by_pod.get(md["name"]) or {}

    def diff(a, b):
        return round(b - a, 3) if a is not None and b is not None else None

    rec = {
        "job_name": job_name,
        "job_index": r.get("job_index"),
        "pod_name": md["name"],
        "level": level_by_job.get(job_name),
        "node": spec.get("nodeName"),
        "phase": st.get("phase"),
        "exit_code": exit_code,
        "fail_reason": fail_reason,
        "fail_message": fail_message,
        "created": iso(created),
        "scheduled": iso(scheduled),
        "container_started": iso(started),
        "container_finished": iso(finished),
        # Kubernetes timestamps have 1 second resolution
        "scheduling_latency_s": diff(created, scheduled),
        "waiting_time_s": diff(created, started),
        "completion_time_s": diff(created, finished),
        # From measure.py inside the job (high precision)
        "execution_time_s": r.get("execution_time_s"),
        "cpu_time_s": r.get("cpu_time_s"),
        "cpu_utilization_cores": r.get("cpu_utilization_cores"),
        "peak_memory_mb": r.get("peak_memory_mb"),
        "script_start_epoch": r.get("script_start_epoch"),
        "script_end_epoch": r.get("script_end_epoch"),
        "workload_status": r.get("status"),
        # Written onto the pod by the TOPSIS scheduler itself (topsis runs only)
        "topsis_total_ms": _num(ann.get("scheduler.metrics.totalTimeMs")),
        "topsis_calc_ms": _num(ann.get("scheduler.metrics.topsisTimeMs")),
        "topsis_binding_ms": _num(ann.get("scheduler.metrics.bindingTimeMs")),
        "topsis_energy_kj": _num(ann.get("scheduler.metrics.energyKJ")),
        "topsis_closeness": _num(ann.get("reasonpod/closeness")),
        # NOV24: weights used for this job and the full node ranking (weights-2.1 only)
        "weights": ann.get("reasonpod/weights"),
        "weights_source": ann.get("reasonpod/weights-source"),
        "weights_version": ann.get("reasonpod/weights-version"),
        "ranking": ann.get("reasonpod/ranking"),
        "_created_epoch": created, "_finished_epoch": finished,
    }
    return rec


# NOV24: the scheduler prints one TIMING line per pod (weights-2.1)
TIMING_KEYS_INT = ["submitted_ms", "created_ms", "first_seen_ms", "decision_start_ms", "bound_ms", "attempts"]
TIMING_KEYS_FLOAT = ["cluster_read_ms", "nodes_read_ms", "weights_read_ms", "filter_ms", "topsis_ms",
                     "bind_ms", "event_ms", "annotate_ms"]


def parse_timing_lines(raw_log):
    """{pod_name: {key: value}} from 'TIMING pod=... key=value ...' lines."""
    out = {}
    for line in raw_log.splitlines():
        i = line.find("TIMING pod=")
        if i < 0:
            continue
        fields = dict(p.split("=", 1) for p in line[i + len("TIMING "):].split() if "=" in p)
        rec = {}
        for k in TIMING_KEYS_INT:
            try:
                rec[k] = int(fields[k])
            except (KeyError, ValueError):
                rec[k] = None
        for k in TIMING_KEYS_FLOAT:
            try:
                rec[k] = float(fields[k])
            except (KeyError, ValueError):
                rec[k] = None
        rec["weights_log"] = fields.get("weights")
        out[fields.get("pod")] = rec
    return out


def parse_ranking_lines(raw_log):
    """{pod_name: {weights, weights_source, weights_version, ranking}} from RANKING lines."""
    out = {}
    for line in raw_log.splitlines():
        i = line.find("RANKING pod=")
        if i < 0:
            continue
        f = dict(p.split("=", 1) for p in line[i + len("RANKING "):].split() if "=" in p)
        out[f.get("pod")] = {"weights": f.get("weights"), "weights_source": f.get("source"),
                             "weights_version": f.get("version"), "ranking": f.get("ranking")}
    return out


def add_timing_breakdown(rec, t, clock_offset_ms):
    """Splits the scheduling delay into parts, all in milliseconds.

    submitted_ms is my laptop's clock; the other timestamps are the scheduler's
    clock. clock_offset_ms (scheduler minus laptop) lines them up.
    """
    def sub(a, b):
        return round(a - b, 3) if a is not None and b is not None and a >= 0 and b >= 0 else None
    submitted = t.get("submitted_ms")
    if submitted is not None and submitted >= 0 and clock_offset_ms is not None:
        submitted = submitted + clock_offset_ms
    else:
        submitted = None
    rec.update({
        "t_submitted_ms": submitted,
        "t_first_seen_ms": t.get("first_seen_ms"),
        "t_decision_start_ms": t.get("decision_start_ms"),
        "t_bound_ms": t.get("bound_ms"),
        "attempts": t.get("attempts"),
        # 1. job submitted -> scheduler sees the pod (includes Job controller + waiting for the next check)
        "queue_wait_ms": sub(t.get("first_seen_ms"), submitted),
        # same, but from the Kubernetes creation time (only whole seconds), as a cross check
        "queue_wait_from_created_ms": sub(t.get("first_seen_ms"), t.get("created_ms")),
        # 2. seen -> decision starts (waiting behind other pods in the same cycle, and later retries)
        "in_cycle_wait_ms": sub(t.get("decision_start_ms"), t.get("first_seen_ms")),
        # 3. reading the cluster state (shared by every pod in the cycle)
        "state_read_ms": round(sum(t.get(k) or 0 for k in ("cluster_read_ms", "nodes_read_ms", "weights_read_ms")), 3),
        # 4. decision: room check + TOPSIS math
        "filter_ms": t.get("filter_ms"),
        "topsis_math_ms": t.get("topsis_ms"),
        "decision_ms": round((t.get("filter_ms") or 0) + (t.get("topsis_ms") or 0), 3),
        # 5. binding (until Kubernetes accepts it) and the Scheduled event
        "bind_ms": t.get("bind_ms"),
        "event_ms": t.get("event_ms"),
        "annotate_ms": t.get("annotate_ms"),
        # whole thing: submitted -> bound
        "end_to_end_ms": sub(t.get("bound_ms"), submitted),
    })


def measure_clock_offset():
    """Scheduler clock minus laptop clock, in ms (best of 3 tries).

    Needed because the job submit time comes from this laptop, but the scheduler
    timestamps come from the cluster. Returns (offset_ms, uncertainty_ms) or (None, None).
    """
    best = None
    for _ in range(3):
        t0 = time.time() * 1000
        out = kubectl(["exec", "-n", "kube-system", "deploy/topsis-scheduler", "--", "date", "+%s%3N"],
                      check=False, timeout=30).strip()
        t1 = time.time() * 1000
        try:
            remote = int(out.splitlines()[-1])
        except (ValueError, IndexError):
            continue
        rtt = t1 - t0
        offset = remote - (t0 + t1) / 2
        if best is None or rtt < best[1]:
            best = (round(offset, 1), round(rtt / 2, 1))
    return best if best else (None, None)


def read_topsis_log_metrics(since_epoch):
    """Backup source for TOPSIS timing: the scheduler prints it in its logs.

    Used when the scheduler couldn't write the numbers onto the pods
    (for example, its RBAC role doesn't allow patching pods).
    Returns {pod_name: {topsis_total_ms, topsis_calc_ms, topsis_binding_ms,
    topsis_energy_kj, topsis_closeness}} plus the raw log lines.
    """
    import re
    since = datetime.fromtimestamp(since_epoch - 5, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = kubectl(["logs", "-n", "kube-system", "deploy/topsis-scheduler",
                   f"--since-time={since}"], check=False, timeout=120)
    metrics, current, last_closeness = {}, None, None
    patterns = {
        # NOV24: weights-2.1 prints 3 decimals, older versions whole numbers
        "topsis_total_ms": re.compile(r"Total scheduling time:\s*([\d.]+)\s*ms"),
        "topsis_calc_ms": re.compile(r"TOPSIS calculation time:\s*([\d.]+)\s*ms"),
        "topsis_binding_ms": re.compile(r"Binding time:\s*([\d.]+)\s*ms"),
        "topsis_energy_kj": re.compile(r"Energy consumption:\s*([\d.]+)\s*kJ"),
    }
    start_re = re.compile(r"Pod (\S+) scheduling metrics:")
    close_re = re.compile(r"Selected node (\S+) with relative closeness ([\d.Ee+-]+)")
    for line in out.splitlines():
        m = close_re.search(line)
        if m:
            last_closeness = float(m.group(2))
        m = start_re.search(line)
        if m:
            current = metrics.setdefault(m.group(1), {})
            if last_closeness is not None:
                current["topsis_closeness"] = last_closeness
            continue
        if current is not None:
            for key, rx in patterns.items():
                m = rx.search(line)
                if m:
                    current[key] = float(m.group(1))
    return metrics, out


def _num(v):
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


def stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    s = sorted(vals)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
    return {
        "count": len(vals),
        "mean": round(statistics.fmean(vals), 4),
        "std": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
        "min": round(s[0], 4),
        "median": round(statistics.median(vals), 4),
        "p95": round(p95, 4),
        "max": round(s[-1], 4),
    }


def summarize(records, total_jobs):
    ok = [r for r in records if r["phase"] == "Succeeded" and r["workload_status"] == "succeeded"]
    failed = [r for r in records if r["phase"] == "Failed" or r["workload_status"] == "failed"]
    never_scheduled = [r for r in records if r["node"] is None]
    created = [r["_created_epoch"] for r in records if r["_created_epoch"]]
    finished = [r["_finished_epoch"] for r in ok if r["_finished_epoch"]]
    makespan = (max(finished) - min(created)) if created and finished else None

    nodes = {}
    for r in records:
        if r["node"]:
            nodes[r["node"]] = nodes.get(r["node"], 0) + 1

    summary = {
        "jobs_submitted": total_jobs,
        "jobs_succeeded": len(ok),
        "jobs_failed": len(failed),
        "jobs_never_scheduled": len(never_scheduled),
        "jobs_missing": total_jobs - len(records),
        "failure_rate": round(1 - len(ok) / total_jobs, 4) if total_jobs else None,
        "makespan_s": round(makespan, 2) if makespan else None,
        "throughput_jobs_per_min": round(len(ok) / makespan * 60, 3) if makespan else None,
        "node_distribution": nodes,
        "fail_reasons": {},
    }
    for r in records:
        if r.get("fail_reason"):
            summary["fail_reasons"][r["fail_reason"]] = summary["fail_reasons"].get(r["fail_reason"], 0) + 1
    for key in ["scheduling_latency_s", "waiting_time_s", "completion_time_s",
                "execution_time_s", "cpu_time_s", "cpu_utilization_cores", "peak_memory_mb",
                "topsis_total_ms", "topsis_calc_ms", "topsis_binding_ms", "topsis_energy_kj",
                "topsis_closeness",
                # NOV24: timing breakdown in ms (weights-2.1 only)
                "queue_wait_ms", "queue_wait_from_created_ms", "in_cycle_wait_ms", "state_read_ms",
                "filter_ms", "topsis_math_ms", "decision_ms", "bind_ms", "event_ms", "annotate_ms", "end_to_end_ms",
                "attempts"]:
        summary[key] = stats(r.get(key) for r in records)
    # NOV24: which weights were used (normally one set per run)
    summary["weights_used"] = {}
    for r in records:
        if r.get("weights"):
            k = f"{r['weights']} ({r.get('weights_source')}, {r.get('weights_version')})"
            summary["weights_used"][k] = summary["weights_used"].get(k, 0) + 1
    # Per level, useful for hybrid runs
    summary["by_level"] = {
        lv: {k: stats(r[k] for r in records if r["level"] == lv)
             for k in ["completion_time_s", "execution_time_s", "scheduling_latency_s"]}
        for lv in sorted({r["level"] for r in records if r["level"]})
    }
    return summary


def summarize_samples(samples):
    out = {"node_cpu_pct": {}, "node_mem_pct": {}, "scheduler_cpu_m": {}, "scheduler_mem_mi": {}}
    for s in samples:
        for n, v in s["nodes"].items():
            out["node_cpu_pct"].setdefault(n, []).append(v["cpu_pct"])
            out["node_mem_pct"].setdefault(n, []).append(v["mem_pct"])
        for p, v in s["scheduler_pods"].items():
            out["scheduler_cpu_m"].setdefault(p, []).append(v["cpu_m"])
            out["scheduler_mem_mi"].setdefault(p, []).append(v["mem_mi"])
    return {k: {name: {"mean": round(statistics.fmean(v), 2), "max": max(v)}
                for name, v in d.items()} for k, d in out.items()}


# ---------------------------------------------------------------- main flow

def run(args):
    if args.mode == "unified" and args.level not in cfg.LEVELS:
        sys.exit(f"--level must be one of {list(cfg.LEVELS)} for unified runs")
    if args.jobs < 1:
        sys.exit("--jobs must be at least 1")
    if args.jobs not in cfg.JOB_COUNTS:
        log(f"Note: {args.jobs} jobs is not one of the main counts {cfg.JOB_COUNTS}, "
            f"so this is saved as a 'test' file.")

    exp_num = cfg.experiment_number(args.mode, args.level, args.jobs)
    name = cfg.result_file_name(args.mode, args.level, args.jobs, args.run)
    out_dir = HERE / "results" / args.scheduler
    # NOV24: --batch saves straight into a named folder, no moving files afterwards
    if getattr(args, "batch", None):
        out_dir = out_dir / args.batch
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / f"{name}.json"
    if out_json.exists() and not args.overwrite:
        log(f"{out_json} already exists, skipping (use --overwrite to redo)")
        return out_json

    seed = args.seed if args.seed is not None else 1000 * (exp_num or 0) + args.run
    exp_tag = f"e{exp_num:02d}" if exp_num is not None else f"t{args.jobs}"
    run_id = f"{args.scheduler}-{exp_tag}-r{args.run}"
    log(f"=== {name} on {args.scheduler} ===")

    # 1-2. clean and prepare
    log("Cleaning up old jobs...")
    cleanup()
    warn_about_leftover_pods()
    sync_workload_code()
    nodes = cluster_info()
    if not all(n["ready"] for n in nodes):
        sys.exit("Not every node is Ready, stopping so results stay fair.")
    if args.cooldown:
        log(f"Cooling down {args.cooldown}s so the cluster is idle...")
        time.sleep(args.cooldown)
    baseline = sample_usage()

    # 3. submit all jobs at once
    levels = plan_levels(args.mode, args.level, args.jobs, seed)
    job_names = [f"rp-{run_id}-{i:03d}" for i in range(1, args.jobs + 1)]
    level_by_job = dict(zip(job_names, levels))
    # NOV24: line up my laptop's clock with the scheduler's clock (topsis runs only)
    clock_offset_ms, clock_uncertainty_ms = (None, None)
    if args.scheduler == "topsis":
        clock_offset_ms, clock_uncertainty_ms = measure_clock_offset()
        log(f"Clock offset scheduler-laptop: {clock_offset_ms} ms (+/- {clock_uncertainty_ms} ms)")
    # DEC7 (E4): in shift mode only the first half goes now, the rest after --shift-after s
    shift_after = getattr(args, "shift_after", 90) if args.mode == "shift" else None
    first_n = args.jobs // 2 if shift_after is not None else args.jobs
    submit_ms = int(time.time() * 1000)
    manifest = {"apiVersion": "v1", "kind": "List",
                "items": [build_job(jn, run_id, args.scheduler, lv, name, i, submit_ms)
                          for i, (jn, lv) in enumerate(zip(job_names, levels), start=1) if i <= first_n]}
    submit_time = time.time()
    kubectl(["apply", "-f", "-"], input_text=json.dumps(manifest))
    log(f"Submitted {first_n} jobs ({args.mode}, levels: "
        f"{ {lv: levels[:first_n].count(lv) for lv in sorted(set(levels[:first_n]))} })")
    second_sent = shift_after is None
    shift_time = None

    # 4. wait and sample
    samples = []
    deadline = submit_time + args.timeout
    selector = f"reasonpod/run-id={run_id}"
    while True:
        if not second_sent and time.time() >= submit_time + shift_after:  # DEC7 (E4)
            ms2 = int(time.time() * 1000)
            items2 = [build_job(jn, run_id, args.scheduler, lv, name, i, ms2)
                      for i, (jn, lv) in enumerate(zip(job_names, levels), start=1) if i > first_n]
            shift_time = time.time()
            kubectl(["apply", "-f", "-"], input_text=json.dumps({"apiVersion": "v1", "kind": "List", "items": items2}))
            log(f"SHIFT: submitted {len(items2)} more jobs after {shift_time - submit_time:.0f} s "
                f"({ {lv: levels[first_n:].count(lv) for lv in sorted(set(levels[first_n:]))} })")
            second_sent = True
        samples.append(sample_usage())
        pods = kubectl_json(["get", "pods", "-n", cfg.NAMESPACE, "-l", selector])["items"]
        phases = [p["status"].get("phase") for p in pods]
        done = sum(ph in ("Succeeded", "Failed") for ph in phases)
        pending = phases.count("Pending")
        log(f"  {done}/{args.jobs} done, {phases.count('Running')} running, {pending} pending")
        if second_sent and len(pods) >= args.jobs and done >= args.jobs:
            break
        if time.time() > deadline:
            log("TIMEOUT reached, collecting whatever finished.")
            break
        # DEC7 FIX: before the shift, do not sleep past the shift time (old E4 runs sent phase 2 at 60 to 79 s)
        wait = args.sample_every
        if not second_sent:
            wait = max(0.5, min(wait, submit_time + shift_after - time.time()))
        time.sleep(wait)
    end_time = time.time()

    # 5. collect
    log("Collecting results from pods...")
    pods = kubectl_json(["get", "pods", "-n", cfg.NAMESPACE, "-l", selector])["items"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        names = [p["metadata"]["name"] for p in pods]
        logs_by_pod = dict(zip(names, pool.map(read_result_line, names)))
    records = sorted((pod_record(p, level_by_job, logs_by_pod) for p in pods),
                     key=lambda r: r["job_name"] or "")

    # TOPSIS timing: use pod annotations if present, otherwise the scheduler logs
    # NOV24: always save the scheduler log for topsis runs, and read the TIMING lines
    if args.scheduler == "topsis":
        log_metrics, raw_log = read_topsis_log_metrics(submit_time)
        (out_dir / "scheduler_logs").mkdir(exist_ok=True)
        (out_dir / "scheduler_logs" / f"{name}.log").write_text(raw_log, encoding="utf-8")
        filled = 0
        for r in records:
            m = log_metrics.get(r["pod_name"])
            if m:
                for k, v in m.items():
                    if r.get(k) is None:
                        r[k] = v
                filled += 1
        log(f"TOPSIS timing read from scheduler logs for {filled}/{len(records)} pods")
        timing = parse_timing_lines(raw_log)
        for r in records:
            if r["pod_name"] in timing:
                add_timing_breakdown(r, timing[r["pod_name"]], clock_offset_ms)
        # NOV24: weights and ranking from the RANKING lines, if the pod annotations were not saved
        ranking = parse_ranking_lines(raw_log)
        for r in records:
            rk = ranking.get(r["pod_name"])
            if rk:
                for k in ("weights", "weights_source", "weights_version", "ranking"):
                    if not r.get(k):
                        r[k] = rk[k]
        log(f"TIMING lines found for {sum(r['pod_name'] in timing for r in records)}/{len(records)} pods"
            + ("" if timing else " (old scheduler version? weights-2.1 prints them)"))
    summary = summarize(records, args.jobs)

    result = {
        "experiment": {
            "name": name, "experiment_number": exp_num, "mode": args.mode,
            "level": args.level if args.mode == "unified" else {"conflict": "LCLM", "shift": "SMSC"}.get(args.mode, "mixed"),
            "shift_after_s": shift_after, "shift_submitted_at": iso(shift_time) if shift_time else None,  # DEC7
            "jobs": args.jobs, "run": args.run, "scheduler": args.scheduler,
            "seed": seed, "submitted_at": iso(submit_time), "ended_at": iso(end_time),
            "clock_offset_ms": clock_offset_ms, "clock_uncertainty_ms": clock_uncertainty_ms,
            "timed_out": end_time > deadline,
            "level_definitions": {lv: cfg.JOB_TYPES[lv] for lv in sorted(set(levels))},
            "level_mix": {lv: levels.count(lv) for lv in sorted(set(levels))},
        },
        "cluster": {"nodes": nodes, "idle_usage_before_run": baseline},
        "summary": summary,
        "usage_summary": summarize_samples(samples),
        "jobs": [{k: v for k, v in r.items() if not k.startswith("_")} for r in records],
        "usage_samples": samples,
    }
    out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")

    rows = result["jobs"]
    with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            writer.writeheader()
            writer.writerows(rows)

    log(f"Saved {out_json.relative_to(HERE)}")
    log(f"  succeeded {summary['jobs_succeeded']}/{args.jobs}, nodes {summary['node_distribution']}, "
        f"throughput {summary['throughput_jobs_per_min']} jobs/min")

    def avg(key):
        s = summary.get(key)
        return f"{s['mean']}s" if s else "n/a"
    log(f"  total run {summary['makespan_s']}s | avg per job: scheduling {avg('scheduling_latency_s')}, "
        f"waiting {avg('waiting_time_s')}, execution {avg('execution_time_s')}, "
        f"completion {avg('completion_time_s')}")

    # NOV24: timing breakdown (weights-2.1 only), median per job in ms
    def med(key):
        s = summary.get(key)
        return f"{s['median']}" if s else "n/a"
    if summary.get("decision_ms"):
        log(f"  timing (median ms): queue wait {med('queue_wait_ms')}, in-cycle wait {med('in_cycle_wait_ms')}, "
            f"decision {med('decision_ms')} (filter {med('filter_ms')} + TOPSIS {med('topsis_math_ms')}), "
            f"bind {med('bind_ms')}, end-to-end {med('end_to_end_ms')}")
    if summary.get("weights_used"):
        log(f"  weights used: {summary['weights_used']}")

    # 6. clean up so the next run starts fresh
    if not args.keep:
        cleanup(wait=False)
    return out_json


def main():
    p = argparse.ArgumentParser(description="Run one ReasonPod experiment")
    p.add_argument("--mode", choices=["unified", "hybrid", "conflict", "shift"], required=True)
    p.add_argument("--shift-after", type=int, default=90, help="DEC7 shift mode: seconds before the second half")
    p.add_argument("--level", help="L1, L2, L3 (unified only)")
    p.add_argument("--jobs", type=int, required=True)
    p.add_argument("--scheduler", choices=cfg.ALL_SCHEDULERS, required=True)
    p.add_argument("--run", type=int, default=1)
    p.add_argument("--seed", type=int, help="hybrid mix seed (default: based on experiment and run)")
    p.add_argument("--timeout", type=int, default=3600, help="seconds before giving up")
    p.add_argument("--sample-every", type=int, default=15, help="seconds between usage samples")
    p.add_argument("--cooldown", type=int, default=20, help="idle seconds before submitting")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--keep", action="store_true", help="don't delete jobs afterwards")
    p.add_argument("--batch", help="save into results/<scheduler>/<batch>/ (folder name)")
    run(p.parse_args())


if __name__ == "__main__":
    main()

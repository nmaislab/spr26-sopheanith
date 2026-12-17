"""Offline TOPSIS test: runs the TOPSIS math by itself, with no scheduler.

This copies the decision steps from TopsisScheduler.java (GreenCube) line by
line into Python, so we can see:
  1. How long TOPSIS takes to pick a node, with no Kubernetes involved
  2. Which node it picks and why (every number in the decision is printed)
  3. How the time grows with more nodes (Big O check)

Usage:
    python offline_topsis.py              uses your real cluster numbers (needs kubectl)
    python offline_topsis.py --snapshot   uses saved example numbers, no cluster needed

Results are also saved to troubleshooting/offline_topsis.txt
"""
import argparse
import json
import math
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "troubleshooting"

# Same values as TopsisScheduler.java
WEIGHTS = [0.2, 0.2, 0.2, 0.2, 0.2]
CRITERIA = ["Exec time (min)", "Energy (min)", "Free CPU (max)", "Free memory (max)", "Balance (min)"]
JAVA_DOUBLE_MIN = 4.9e-324          # Double.MIN_VALUE in Java: smallest POSITIVE number
JAVA_DOUBLE_MAX = 1.7976931348623157e308
IDLE_POWER_RATIO = 0.3

# The same job settings used in the experiments
LEVEL_JOBS = {
    "L1": {"cpu": 0.1, "mem": 64 * 2**20, "size": "small", "loc": 110},
    "L2": {"cpu": 0.25, "mem": 256 * 2**20, "size": "scalable", "loc": 185},
    "L3": {"cpu": 0.5, "mem": 512 * 2**20, "size": "distributed", "loc": 435},
}

# Used with --snapshot, or if kubectl is not available. Rough numbers from a
# clean 3 node Minikube cluster (12 CPU, about 7.7 GB per node as Kubernetes sees it).
SNAPSHOT = [
    {"name": "minikube", "alloc_cpu": 12.0, "alloc_mem": 8047804 * 1024,
     "req_cpu_all": 0.95, "req_mem_all": 370 * 2**20, "req_cpu_active": 0.95, "req_mem_active": 370 * 2**20,
     "labels": {}},
    {"name": "minikube-m02", "alloc_cpu": 12.0, "alloc_mem": 8047804 * 1024,
     "req_cpu_all": 0.1, "req_mem_all": 50 * 2**20, "req_cpu_active": 0.1, "req_mem_active": 50 * 2**20,
     "labels": {}},
    {"name": "minikube-m03", "alloc_cpu": 12.0, "alloc_mem": 8047804 * 1024,
     "req_cpu_all": 0.1, "req_mem_all": 50 * 2**20, "req_cpu_active": 0.1, "req_mem_active": 50 * 2**20,
     "labels": {}},
]


# ---------------------------------------------------------------- reading the cluster

def parse_cpu(q):
    if q is None:
        return 0.0
    q = str(q)
    return float(q[:-1]) / 1000 if q.endswith("m") else float(q)


def parse_mem(q):
    if q is None:
        return 0.0
    q = str(q)
    units = {"Ki": 1024, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
    for u in ("Ki", "Mi", "Gi", "Ti", "K", "M", "G", "T"):
        if q.endswith(u):
            return float(q[:-len(u)]) * units[u]
    return float(q)


def kubectl_json(args):
    out = subprocess.run(["kubectl"] + args + ["-o", "json"], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip())
    return json.loads(out.stdout)


def read_cluster():
    """Reads nodes and pod requests the same way TopsisScheduler.java does."""
    nodes = kubectl_json(["get", "nodes"])["items"]
    pods = kubectl_json(["get", "pods", "-A"])["items"]
    result = []
    for n in nodes:
        name = n["metadata"]["name"]
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
        if not ready:
            continue
        alloc = n["status"]["allocatable"]
        on_node = [p for p in pods if p["spec"].get("nodeName") == name]

        def requests(pod_list, key, parse):
            total = 0.0
            for p in pod_list:
                for c in p["spec"].get("containers", []):
                    total += parse((c.get("resources", {}).get("requests") or {}).get(key))
            return total
        active = [p for p in on_node if p.get("status", {}).get("phase") in ("Running", "Pending")]
        result.append({
            "name": name,
            "alloc_cpu": parse_cpu(alloc.get("cpu")),
            "alloc_mem": parse_mem(alloc.get("memory")),
            # NodeMetrics counts EVERY pod on the node, even finished ones
            "req_cpu_all": requests(on_node, "cpu", parse_cpu),
            "req_mem_all": requests(on_node, "memory", parse_mem),
            # getEligibleNodes only counts Running and Pending pods
            "req_cpu_active": requests(active, "cpu", parse_cpu),
            "req_mem_active": requests(active, "memory", parse_mem),
            "pods_total": len(on_node),
            "pods_finished": len(on_node) - len(active),
            "labels": n["metadata"].get("labels", {}),
        })
    return result


# ---------------------------------------------------------------- TOPSIS, same as the Java code

def efficiency(labels):
    m = 1.0
    if "feature.node.kubernetes.io/cpu-hardware_multithreading" in labels:
        m *= 1.2
    if "feature.node.kubernetes.io/cpu-cpuid.AVX" in labels:
        m *= 1.1
    if "feature.node.kubernetes.io/cpu-cpuid.AVX2" in labels:
        m *= 1.15
    if "feature.node.kubernetes.io/cpu-cpuid.FMA3" in labels:
        m *= 1.1
    return m


def instructions(job):
    base = 15  # task.type = compute_intensive
    scale = {"small": 1.0, "scalable": 1.5, "distributed": 2.5}[job["size"]]
    return job["loc"] * base * scale


def topsis(nodes, job, java_bug=True, detail=False):
    """Returns (picked node name, details). java_bug=True copies the Java code
    exactly, including Double.MIN_VALUE as the starting point."""
    # Step 0: eligible nodes (only Running/Pending pods count here)
    eligible = [n for n in nodes
                if n["alloc_cpu"] - n["req_cpu_active"] >= job["cpu"]
                and n["alloc_mem"] - n["req_mem_active"] >= job["mem"]]
    if not eligible:
        return None, {"reason": "no eligible nodes"}

    # Step 1: decision matrix (NodeMetrics counts ALL pods, even finished ones)
    matrix, raw = [], []
    for n in eligible:
        total_c, total_m = n["alloc_cpu"] or 1.0, n["alloc_mem"] or 1024.0
        avail_c = max(0.0, total_c - n["req_cpu_all"])
        avail_m = max(0.0, total_m - n["req_mem_all"])
        eff = efficiency(n["labels"])
        mips, tdp = total_c * 2000 * eff, total_c * 25 * eff
        ratio = min(job["cpu"] / total_c, 1.0)
        exec_t = instructions(job) / (mips * ratio) if mips * ratio > 0 else JAVA_DOUBLE_MAX
        cr = job["cpu"] / total_c
        energy = tdp * cr * exec_t + tdp * IDLE_POWER_RATIO * (1 - cr) * exec_t
        balance = abs(avail_c / total_c - avail_m / total_m)
        raw.append([exec_t, energy, avail_c, avail_m / 2**20, balance])
        matrix.append([-exec_t, -energy, avail_c, avail_m, -balance])

    # Step 2: normalize and apply weights
    cols = len(WEIGHTS)
    norms = []
    for j in range(cols):
        s = math.sqrt(sum(row[j] ** 2 for row in matrix)) or 1.0
        norms.append(s)
    weighted = [[row[j] / norms[j] * WEIGHTS[j] for j in range(cols)] for row in matrix]

    # Step 3: ideal and negative ideal
    start_best = JAVA_DOUBLE_MIN if java_bug else -math.inf
    ideal = [start_best] * cols
    neg_ideal = [JAVA_DOUBLE_MAX if java_bug else math.inf] * cols
    for row in weighted:
        for j in range(cols):
            ideal[j] = max(ideal[j], row[j])
            neg_ideal[j] = min(neg_ideal[j], row[j])

    # Step 4: distances
    s_plus = [math.sqrt(sum((row[j] - ideal[j]) ** 2 for j in range(cols))) for row in weighted]
    s_minus = [math.sqrt(sum((row[j] - neg_ideal[j]) ** 2 for j in range(cols))) for row in weighted]

    # Step 5: closeness, pick the highest (Java also starts at Double.MIN_VALUE here)
    best_score = JAVA_DOUBLE_MIN if java_bug else -math.inf
    best = 0
    scores = []
    for i in range(len(eligible)):
        total = s_plus[i] + s_minus[i]
        c = s_minus[i] / total if total else 0.0
        scores.append(c)
        if c > best_score:
            best_score, best = c, i

    info = None
    if detail:
        info = {"eligible": [n["name"] for n in eligible], "raw": raw, "weighted": weighted,
                "ideal": ideal, "neg_ideal": neg_ideal, "s_plus": s_plus, "s_minus": s_minus,
                "scores": scores, "best": best}
    return eligible[best]["name"], info


# ---------------------------------------------------------------- timing helpers

def time_topsis(nodes, job, repeats):
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        topsis(nodes, job)
        times.append((time.perf_counter() - t) * 1000)
    return statistics.fmean(times), statistics.median(times), max(times)


def fake_nodes(count, seed=1):
    rng = random.Random(seed)
    nodes = []
    for i in range(count):
        cpu = rng.choice([4, 8, 12, 16])
        mem = cpu * 2**30
        used_c = rng.uniform(0, cpu * 0.6)
        used_m = rng.uniform(0, mem * 0.6)
        nodes.append({"name": f"node-{i}", "alloc_cpu": cpu, "alloc_mem": mem,
                      "req_cpu_all": used_c, "req_mem_all": used_m,
                      "req_cpu_active": used_c, "req_mem_active": used_m, "labels": {}})
    return nodes


# ---------------------------------------------------------------- main

class Tee:
    def __init__(self):
        self.lines = []

    def __call__(self, text=""):
        print(text, flush=True)
        self.lines.append(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", action="store_true", help="use saved example numbers instead of the cluster")
    ap.add_argument("--repeats", type=int, default=10000)
    args = ap.parse_args()
    out = Tee()

    source = "saved snapshot"
    nodes = SNAPSHOT
    if not args.snapshot:
        try:
            nodes = read_cluster()
            source = "live cluster (kubectl)"
        except Exception as e:  # kubectl missing or cluster off
            out(f"Could not read the cluster ({e}). Using the saved snapshot instead.")

    out("=" * 72)
    out("OFFLINE TOPSIS TEST (same math as TopsisScheduler.java, no Kubernetes)")
    out("=" * 72)
    out(f"Node data from: {source}")
    out()
    out(f"{'Node':<15}{'CPU':>6}{'CPU requested':>15}{'Memory (GB)':>13}{'Mem requested (MB)':>20}{'Finished pods':>15}")
    for n in nodes:
        out(f"{n['name']:<15}{n['alloc_cpu']:>6.1f}{n['req_cpu_all']:>15.2f}{n['alloc_mem'] / 2**30:>13.2f}"
            f"{n['req_mem_all'] / 2**20:>20.0f}{n.get('pods_finished', 0):>15}")

    # 1. Decision details for each level
    for level, job in LEVEL_JOBS.items():
        picked, d = topsis(nodes, job, java_bug=True, detail=True)
        fixed, d2 = topsis(nodes, job, java_bug=False, detail=True)
        out()
        out(f"--- {level} job (CPU {job['cpu']}, memory {job['mem'] // 2**20} MB) ---")
        if picked is None:
            out("  No eligible nodes.")
            continue
        out(f"  {'Node':<15}" + "".join(f"{c:>18}" for c in CRITERIA))
        for name, row in zip(d["eligible"], d["raw"]):
            out(f"  {name:<15}" + "".join(f"{v:>18.4f}" for v in row))
        out(f"  Ideal (as coded):     " + ", ".join(f"{v:.3e}" for v in d["ideal"]))
        out(f"  Ideal (fixed):        " + ", ".join(f"{v:.3e}" for v in d2["ideal"]))
        for name, s, s2 in zip(d["eligible"], d["scores"], d2["scores"]):
            out(f"  Closeness {name:<15} as coded {s:.6f}   fixed {s2:.6f}")
        out(f"  Picked (as coded): {picked}")
        out(f"  Picked (fixed):    {fixed}")

    # 2. Speed on your cluster
    out()
    out("=" * 72)
    out(f"SPEED: time for TOPSIS to pick a node, averaged over {args.repeats:,} tries")
    out("=" * 72)
    for level, job in LEVEL_JOBS.items():
        mean, med, worst = time_topsis(nodes, job, args.repeats)
        out(f"  {level}: average {mean:.4f} ms, median {med:.4f} ms, slowest {worst:.4f} ms")

    # 3. Big O check: how time grows with more nodes
    out()
    out("=" * 72)
    out("BIG O CHECK: TOPSIS time as the number of nodes grows (L3 job)")
    out("=" * 72)
    prev = None
    for count in (3, 10, 100, 1000, 10000):
        fn = fake_nodes(count)
        reps = max(10, args.repeats // max(1, count))
        mean, _, _ = time_topsis(fn, LEVEL_JOBS["L3"], reps)
        growth = f"  ({mean / prev:.1f}x the time for {count // prev_count}x the nodes)" if prev else ""
        out(f"  {count:>6} nodes: {mean:9.4f} ms{growth}")
        prev, prev_count = mean, count

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "offline_topsis.txt").write_text("\n".join(out.lines), encoding="utf-8")
    print(f"\nSaved to {(OUT_DIR / 'offline_topsis.txt').relative_to(HERE)}")


if __name__ == "__main__":
    main()
